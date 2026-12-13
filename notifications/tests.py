import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import transaction
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from categories.models import Category
from comments.models import Comment
from documents.models import Document, Report
from notifications.models import Notification
from notifications.services import notify_report_status_changed

User = get_user_model()
NOTIF_PRIVATE_ROOT = tempfile.mkdtemp()


@override_settings(PRIVATE_MEDIA_ROOT=NOTIF_PRIVATE_ROOT)
class NotificationModelAndEventsTest(TestCase):
    """Kiểm thử Notification model, các sự kiện kiểm duyệt, atomic on_commit và chống trùng/tự thông báo."""

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(NOTIF_PRIVATE_ROOT, ignore_errors=True)

    def setUp(self):
        self.client = Client()
        call_command('setup_roles')
        mod_group = Group.objects.get(name='Moderators')

        self.moderator = User.objects.create_user(
            username='notif_mod', email='notif_mod@example.com', password='ModPass2026@!', is_staff=True
        )
        self.moderator.groups.add(mod_group)

        self.uploader = User.objects.create_user(
            username='notif_uploader', email='notif_uploader@example.com', password='UserPass2026@!'
        )
        self.reporter = User.objects.create_user(
            username='notif_reporter', email='notif_reporter@example.com', password='UserPass2026@!'
        )
        self.commenter = User.objects.create_user(
            username='notif_commenter', email='notif_commenter@example.com', password='UserPass2026@!'
        )
        self.category = Category.objects.create(name='Lập trình Web', slug='lap-trinh-web')

    def _create_doc(self, title, slug, *, status=Document.Status.PENDING, visibility=Document.Visibility.PUBLIC):
        return Document.objects.create(
            title=title,
            slug=slug,
            category=self.category,
            uploader=self.uploader,
            file=SimpleUploadedFile(f'{slug}.pdf', b'%PDF-1.4\n%%EOF', content_type='application/pdf'),
            original_filename=f'{slug}.pdf',
            file_size=14,
            file_extension='.pdf',
            mime_type='application/pdf',
            status=status,
            visibility=visibility,
        )

    def test_document_approve_and_reject_notifications_and_xss_safety(self):
        doc_approve = self._create_doc('Tài liệu duyệt', 'notif-doc-approve')
        doc_reject = self._create_doc('Tài liệu từ chối', 'notif-doc-reject')

        self.client.force_login(self.moderator)
        with self.captureOnCommitCallbacks(execute=True):
            res_ok = self.client.post(reverse('moderation:approve', args=[doc_approve.slug]))
            self.assertEqual(res_ok.status_code, 302)

            xss_reason = '<script>alert("xss")</script> Thiếu mục lục tài liệu.'
            res_rej = self.client.post(
                reverse('moderation:reject', args=[doc_reject.slug]),
                data={'rejection_reason': xss_reason},
            )
            self.assertEqual(res_rej.status_code, 302)

        notifs = list(Notification.objects.filter(recipient=self.uploader).order_by('id'))
        self.assertEqual(len(notifs), 2)
        self.assertEqual(notifs[0].notification_type, Notification.NotificationType.DOCUMENT_APPROVED)
        self.assertEqual(notifs[0].get_target_url(), reverse('documents:detail', args=[doc_approve.slug]))

        self.assertEqual(notifs[1].notification_type, Notification.NotificationType.DOCUMENT_REJECTED)
        self.assertIn('Thiếu mục lục tài liệu.', notifs[1].message)
        self.assertEqual(notifs[1].get_target_url(), reverse('documents:detail', args=[doc_reject.slug]))

        # Đảm bảo Django autoescape payload XSS trên UI Notification Center
        self.client.force_login(self.uploader)
        list_res = self.client.get(reverse('notifications:list'))
        self.assertEqual(list_res.status_code, 200)
        self.assertNotContains(list_res, '<script>alert("xss")</script>', html=False)
        self.assertContains(list_res, '&lt;script&gt;alert(&quot;xss&quot;)&lt;/script&gt;')

    def test_report_moderation_lifecycle_notifications_and_no_duplicate(self):
        doc = self._create_doc('Tài liệu bị báo cáo', 'notif-reported-doc', status=Document.Status.APPROVED)
        rep1 = Report.objects.create(reporter=self.reporter, document=doc, reason=Report.Reason.SPAM)
        rep2 = Report.objects.create(reporter=self.commenter, document=doc, reason=Report.Reason.OTHER)

        self.client.force_login(self.moderator)
        with self.captureOnCommitCallbacks(execute=True):
            res1 = self.client.post(
                reverse('reports:update', args=[rep1.pk]),
                data={'status': Report.Status.REVIEWING, 'resolution_note': ''},
            )
            self.assertEqual(res1.status_code, 302)

            res2 = self.client.post(
                reverse('reports:update', args=[rep1.pk]),
                data={'status': Report.Status.RESOLVED, 'resolution_note': 'Đã kiểm tra và xác nhận.'},
            )
            self.assertEqual(res2.status_code, 302)

            res3 = self.client.post(
                reverse('reports:update', args=[rep2.pk]),
                data={'status': Report.Status.DISMISSED, 'resolution_note': 'Không đủ căn cứ vi phạm.'},
            )
            self.assertEqual(res3.status_code, 302)

            # Unchanged status không tạo thông báo trùng lặp
            notify_report_status_changed(
                report=rep1,
                actor=self.moderator,
                old_status=Report.Status.RESOLVED,
                new_status=Report.Status.RESOLVED,
            )

        rep1_notifs = list(Notification.objects.filter(recipient=self.reporter).order_by('id'))
        self.assertEqual(len(rep1_notifs), 2)
        self.assertEqual(rep1_notifs[0].notification_type, Notification.NotificationType.REPORT_REVIEWING)
        self.assertEqual(rep1_notifs[1].notification_type, Notification.NotificationType.REPORT_RESOLVED)
        self.assertEqual(rep1_notifs[1].get_target_url(), reverse('accounts:reports'))

        rep2_notifs = list(Notification.objects.filter(recipient=self.commenter))
        self.assertEqual(len(rep2_notifs), 1)
        self.assertEqual(rep2_notifs[0].notification_type, Notification.NotificationType.REPORT_DISMISSED)

    def test_comment_hide_restore_no_self_notify_and_no_duplicate(self):
        doc = self._create_doc('Tài liệu bình luận', 'notif-cmt-doc', status=Document.Status.APPROVED)
        cmt_other = Comment.objects.create(user=self.commenter, document=doc, content='Bình luận thành viên')
        cmt_own = Comment.objects.create(user=self.moderator, document=doc, content='Bình luận của chính moderator')

        self.client.force_login(self.moderator)
        with self.captureOnCommitCallbacks(execute=True):
            # Ẩn bình luận của user khác -> tạo 1 thông báo
            self.client.post(reverse('comments:hide', args=[cmt_other.pk]))
            # Ẩn lại lần 2 khi đã ẩn -> không tạo thông báo trùng
            self.client.post(reverse('comments:hide', args=[cmt_other.pk]))
            # Khôi phục -> tạo 1 thông báo restore
            self.client.post(reverse('comments:restore', args=[cmt_other.pk]))
            # Khôi phục lại lần 2 khi đã hiển thị -> không tạo thông báo trùng
            self.client.post(reverse('comments:restore', args=[cmt_other.pk]))

            # Moderator tự ẩn/khôi phục bình luận của chính mình -> không tự gửi thông báo cho bản thân
            self.client.post(reverse('comments:hide', args=[cmt_own.pk]))
            self.client.post(reverse('comments:restore', args=[cmt_own.pk]))

        commenter_notifs = list(Notification.objects.filter(recipient=self.commenter).order_by('id'))
        self.assertEqual(len(commenter_notifs), 2)
        self.assertEqual(commenter_notifs[0].notification_type, Notification.NotificationType.COMMENT_HIDDEN)
        self.assertEqual(commenter_notifs[1].notification_type, Notification.NotificationType.COMMENT_RESTORED)
        self.assertEqual(Notification.objects.filter(recipient=self.moderator).count(), 0)

    def test_failed_transaction_does_not_create_notification_and_deleted_target_fallback(self):
        doc = self._create_doc('Tài liệu rollback', 'notif-rollback-doc')
        from notifications.services import notify_document_approved

        with self.captureOnCommitCallbacks(execute=True):
            with self.assertRaises(RuntimeError):
                with transaction.atomic():
                    doc.status = Document.Status.APPROVED
                    doc.save(update_fields=['status'])
                    notify_document_approved(document=doc, actor=self.moderator)
                    raise RuntimeError('Simulated DB/business failure')

        self.assertEqual(Notification.objects.filter(recipient=self.uploader).count(), 0)

        # Kiểm tra fallback an toàn khi related_document và related_report (Report đã đóng) bị xóa
        closed_report = Report.objects.create(
            reporter=self.reporter,
            document=doc,
            reason=Report.Reason.SPAM,
            status=Report.Status.RESOLVED,
            resolution_note='Đã đóng.',
        )
        notif_doc = Notification.objects.create(
            recipient=self.uploader,
            actor=self.moderator,
            notification_type=Notification.NotificationType.DOCUMENT_APPROVED,
            title='Thông báo fallback document',
            message='Nội dung',
            related_document=doc,
        )
        notif_rep = Notification.objects.create(
            recipient=self.reporter,
            actor=self.moderator,
            notification_type=Notification.NotificationType.REPORT_RESOLVED,
            title='Thông báo fallback report',
            message='Nội dung',
            related_document=doc,
            related_report=closed_report,
        )
        doc.delete()
        notif_doc.refresh_from_db()
        notif_rep.refresh_from_db()
        self.assertIsNone(notif_doc.related_document)
        self.assertIsNone(notif_doc.get_target_url())
        self.assertIsNone(notif_rep.related_document)
        self.assertIsNone(notif_rep.related_report)
        self.assertIsNone(notif_rep.get_target_url())


class NotificationViewsAndAuthTest(TestCase):
    """Kiểm thử phân quyền, IDOR, phân trang 20/trang, idempotency và badge navbar."""

    def setUp(self):
        self.client = Client()
        self.user_a = User.objects.create_user(
            username='notif_a', email='notif_a@example.com', password='UserPass2026@!'
        )
        self.user_b = User.objects.create_user(
            username='notif_b', email='notif_b@example.com', password='UserPass2026@!'
        )
        self.list_url = reverse('notifications:list')
        self.mark_all_url = reverse('notifications:mark_all_read')

    def test_guest_cannot_access_notification_endpoints(self):
        notif = Notification.objects.create(
            recipient=self.user_a,
            notification_type=Notification.NotificationType.DOCUMENT_APPROVED,
            title='Test',
            message='Msg',
        )
        for url in (
            self.list_url,
            reverse('notifications:mark_read', args=[notif.pk]),
            self.mark_all_url,
            reverse('notifications:delete', args=[notif.pk]),
        ):
            res = self.client.get(url)
            self.assertRedirects(res, f"{reverse('accounts:login')}?next={url}")

    def test_user_sees_only_own_notifications_and_idor_blocked(self):
        notif_a = Notification.objects.create(
            recipient=self.user_a,
            notification_type=Notification.NotificationType.DOCUMENT_APPROVED,
            title='Thông báo của A',
            message='Riêng của A',
        )
        notif_b = Notification.objects.create(
            recipient=self.user_b,
            notification_type=Notification.NotificationType.COMMENT_HIDDEN,
            title='Thông báo của B',
            message='Riêng của B',
        )

        self.client.force_login(self.user_a)
        res = self.client.get(self.list_url)
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'Thông báo của A')
        self.assertNotContains(res, 'Thông báo của B')

        # User A không thể mark read hoặc xóa thông báo của User B
        res_idor_read = self.client.post(reverse('notifications:mark_read', args=[notif_b.pk]))
        self.assertEqual(res_idor_read.status_code, 404)
        res_idor_del = self.client.post(reverse('notifications:delete', args=[notif_b.pk]))
        self.assertEqual(res_idor_del.status_code, 404)

        notif_b.refresh_from_db()
        self.assertFalse(notif_b.is_read)

        # GET không được phép mutating
        self.assertEqual(self.client.get(reverse('notifications:mark_read', args=[notif_a.pk])).status_code, 405)
        self.assertEqual(self.client.get(self.mark_all_url).status_code, 405)
        self.assertEqual(self.client.get(reverse('notifications:delete', args=[notif_a.pk])).status_code, 405)
        notif_a.refresh_from_db()
        self.assertFalse(notif_a.is_read)

    def test_mark_read_mark_all_idempotent_pagination_and_navbar_badge(self):
        created = [
            Notification.objects.create(
                recipient=self.user_a,
                notification_type=Notification.NotificationType.DOCUMENT_APPROVED,
                title=f'TB #{i}',
                message=f'Nội dung #{i}',
            )
            for i in range(1, 26)
        ]
        other_b = Notification.objects.create(
            recipient=self.user_b,
            notification_type=Notification.NotificationType.REPORT_RESOLVED,
            title='TB User B',
            message='Nội dung B',
        )

        self.client.force_login(self.user_a)
        # Phân trang 20/trang và unread_count chính xác
        page1 = self.client.get(self.list_url)
        self.assertEqual(page1.status_code, 200)
        self.assertEqual(len(page1.context['notifications']), 20)
        self.assertEqual(page1.context['unread_notifications_count'], 25)
        self.assertContains(page1, 'badge rounded-pill bg-danger')

        page2 = self.client.get(f'{self.list_url}?page=2')
        self.assertEqual(len(page2.context['notifications']), 5)

        # POST mark_read idempotent (giữ nguyên read_at khi gọi lần 2)
        target = created[0]
        read_url = reverse('notifications:mark_read', args=[target.pk])
        self.assertEqual(self.client.post(read_url).status_code, 302)
        target.refresh_from_db()
        self.assertTrue(target.is_read)
        first_read_at = target.read_at
        self.assertIsNotNone(first_read_at)

        self.assertEqual(self.client.post(read_url).status_code, 302)
        target.refresh_from_db()
        self.assertEqual(target.read_at, first_read_at)

        # POST read-all chỉ ảnh hưởng User A
        self.assertEqual(self.client.post(self.mark_all_url).status_code, 302)
        self.assertEqual(Notification.objects.filter(recipient=self.user_a, is_read=False).count(), 0)
        other_b.refresh_from_db()
        self.assertFalse(other_b.is_read)

        # Khi unread == 0: badge đỏ biến mất trên navbar
        after_res = self.client.get(self.list_url)
        self.assertEqual(after_res.context['unread_notifications_count'], 0)
        self.assertContains(after_res, 'bi-bell fs-5 opacity-75')

        # POST read-all idempotent
        self.assertEqual(self.client.post(self.mark_all_url).status_code, 302)
        self.assertEqual(Notification.objects.filter(recipient=self.user_a, is_read=False).count(), 0)

        # Xóa 1 thông báo thuộc User A
        self.assertEqual(self.client.post(reverse('notifications:delete', args=[target.pk])).status_code, 302)
        self.assertFalse(Notification.objects.filter(pk=target.pk).exists())
