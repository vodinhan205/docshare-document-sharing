import shutil
import tempfile
from datetime import datetime, timedelta, timezone as dt_timezone

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import connection, transaction
from django.test import Client, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from categories.models import Category
from comments.models import Comment
from documents.models import Document, Download, Favorite, Rating, Report
from notifications.models import Notification
from notifications.services import notify_document_approved

User = get_user_model()
DASHBOARD_PRIVATE_ROOT = tempfile.mkdtemp()


@override_settings(PRIVATE_MEDIA_ROOT=DASHBOARD_PRIVATE_ROOT)
class DashboardAuthorizationTest(TestCase):
    """Kiểm thử phân quyền truy cập Admin Dashboard và Moderator Dashboard theo permission."""

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(DASHBOARD_PRIVATE_ROOT, ignore_errors=True)

    def setUp(self):
        self.client = Client()
        call_command('setup_roles')
        self.admin_group = Group.objects.get(name='Administrators')
        self.mod_group = Group.objects.get(name='Moderators')

        self.ordinary_user = User.objects.create_user(
            username='dash_user', email='dash_user@example.com', password='UserPass2026@!'
        )
        self.staff_no_perm = User.objects.create_user(
            username='dash_staff_empty',
            email='dash_staff_empty@example.com',
            password='StaffEmptyPass2026@!',
            is_staff=True,
        )
        self.moderator = User.objects.create_user(
            username='dash_mod',
            email='dash_mod@example.com',
            password='ModPass2026@!',
            is_staff=True,
        )
        self.moderator.groups.add(self.mod_group)

        self.administrator = User.objects.create_user(
            username='dash_admin',
            email='dash_admin@example.com',
            password='AdminPass2026@!',
            is_staff=True,
        )
        self.administrator.groups.add(self.admin_group)

        self.superuser = User.objects.create_superuser(
            username='dash_root', email='dash_root@example.com', password='RootPass2026@!'
        )

        self.admin_url = reverse('dashboard:admin')
        self.mod_url = reverse('dashboard:moderator')

    def test_guest_redirected_to_login(self):
        for url in (self.admin_url, self.mod_url):
            res = self.client.get(url)
            self.assertRedirects(res, f"{reverse('accounts:login')}?next={url}")

    def test_ordinary_user_forbidden_on_both_dashboards(self):
        self.client.force_login(self.ordinary_user)
        self.assertEqual(self.client.get(self.admin_url).status_code, 403)
        self.assertEqual(self.client.get(self.mod_url).status_code, 403)

        home_res = self.client.get(reverse('home'))
        self.assertNotContains(home_res, self.admin_url)
        self.assertNotContains(home_res, self.mod_url)

    def test_staff_without_permission_forbidden(self):
        self.client.force_login(self.staff_no_perm)
        self.assertEqual(self.client.get(self.admin_url).status_code, 403)
        self.assertEqual(self.client.get(self.mod_url).status_code, 403)

    def test_moderator_can_access_moderator_dashboard_only(self):
        self.client.force_login(self.moderator)
        self.assertEqual(self.client.get(self.mod_url).status_code, 200)
        self.assertEqual(self.client.get(self.admin_url).status_code, 403)

        home_res = self.client.get(reverse('home'))
        self.assertContains(home_res, self.mod_url)
        self.assertNotContains(home_res, self.admin_url)

    def test_administrator_and_superuser_can_access_both_dashboards(self):
        for privileged in (self.administrator, self.superuser):
            self.client.force_login(privileged)
            self.assertEqual(self.client.get(self.admin_url).status_code, 200)
            self.assertEqual(self.client.get(self.mod_url).status_code, 200)
            home_res = self.client.get(reverse('home'))
            self.assertContains(home_res, self.admin_url)
            self.assertContains(home_res, self.mod_url)


@override_settings(PRIVATE_MEDIA_ROOT=DASHBOARD_PRIVATE_ROOT)
class AdminDashboardDataTest(TestCase):
    """Kiểm thử số liệu KPI ORM, xử lý bảng rỗng và biểu đồ 30 ngày múi giờ Asia/Ho_Chi_Minh."""

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(DASHBOARD_PRIVATE_ROOT, ignore_errors=True)

    def setUp(self):
        self.client = Client()
        call_command('setup_roles')
        self.admin_group = Group.objects.get(name='Administrators')
        self.admin_user = User.objects.create_user(
            username='kpi_admin',
            email='kpi_admin@example.com',
            password='AdminPass2026@!',
            is_staff=True,
        )
        self.admin_user.groups.add(self.admin_group)
        self.admin_url = reverse('dashboard:admin')

    def _make_doc(self, title, category, uploader, *, status, visibility, slug):
        return Document.objects.create(
            title=title,
            slug=slug,
            category=category,
            uploader=uploader,
            file=SimpleUploadedFile(f'{slug}.pdf', b'%PDF-1.4\n%test\n%%EOF', content_type='application/pdf'),
            original_filename=f'{slug}.pdf',
            file_size=22,
            file_extension='.pdf',
            mime_type='application/pdf',
            status=status,
            visibility=visibility,
        )

    def test_empty_database_handled_safely(self):
        self.client.force_login(self.admin_user)
        res = self.client.get(self.admin_url)
        self.assertEqual(res.status_code, 200)
        kpi = res.context['kpi']
        self.assertEqual(kpi['total_users'], 1)
        self.assertEqual(kpi['active_users'], 1)
        self.assertEqual(kpi['inactive_users'], 0)
        self.assertEqual(kpi['total_documents'], 0)
        self.assertEqual(kpi['total_downloads'], 0)
        self.assertEqual(kpi['total_favorites'], 0)
        self.assertEqual(kpi['total_comments'], 0)
        self.assertEqual(kpi['total_ratings'], 0)
        self.assertIsNone(kpi['avg_public_rating'])
        self.assertContains(res, 'Chưa có đánh giá')

    def test_kpi_counts_category_empty_and_timezone_daily_aggregation(self):
        active_u = User.objects.create_user(username='kpi_u1', email='kpi_u1@example.com', password='Pass2026@!')
        inactive_u = User.objects.create_user(
            username='kpi_u2', email='kpi_u2@example.com', password='Pass2026@!', is_active=False
        )
        cat_with_docs = Category.objects.create(name='Toán rời rạc', slug='toan-roi-rac')
        cat_empty = Category.objects.create(name='Danh mục trống', slug='danh-muc-trong')

        doc_pub = self._make_doc(
            'Doc Public Approved', cat_with_docs, active_u,
            status=Document.Status.APPROVED, visibility=Document.Visibility.PUBLIC, slug='kpi-pub'
        )
        doc_priv = self._make_doc(
            'Doc Private Approved', cat_with_docs, active_u,
            status=Document.Status.APPROVED, visibility=Document.Visibility.PRIVATE, slug='kpi-priv'
        )
        doc_pend = self._make_doc(
            'Doc Pending', cat_with_docs, active_u,
            status=Document.Status.PENDING, visibility=Document.Visibility.PUBLIC, slug='kpi-pend'
        )
        doc_rej = self._make_doc(
            'Doc Rejected', cat_with_docs, active_u,
            status=Document.Status.REJECTED, visibility=Document.Visibility.PUBLIC, slug='kpi-rej'
        )

        # Kiểm tra tổng hợp theo ngày với mốc giờ 18:30 UTC == 01:30+07:00 ngày hôm sau (Asia/Ho_Chi_Minh)
        tz = timezone.get_current_timezone()
        today_local = timezone.localdate()
        target_local_date = today_local - timedelta(days=1)
        prev_utc_date = target_local_date - timedelta(days=1)
        utc_1830 = datetime(prev_utc_date.year, prev_utc_date.month, prev_utc_date.day, 18, 30, tzinfo=dt_timezone.utc)
        self.assertEqual(utc_1830.astimezone(tz).date(), target_local_date)

        old_dt = timezone.now() - timedelta(days=45)
        Document.objects.filter(pk=doc_pub.pk).update(created_at=utc_1830)
        Document.objects.filter(pk=doc_rej.pk).update(created_at=old_dt)

        dl1 = Download.objects.create(document=doc_pub, user=active_u)
        dl2 = Download.objects.create(document=doc_pub, user=None)
        Download.objects.filter(pk=dl1.pk).update(downloaded_at=utc_1830)
        Download.objects.filter(pk=dl2.pk).update(downloaded_at=old_dt)

        Favorite.objects.create(user=active_u, document=doc_pub)
        cmt = Comment.objects.create(user=inactive_u, document=doc_pub, content='Bình luận KPI')

        # Rating trên Private không được tính vào avg_public_rating
        Rating.objects.create(user=self.admin_user, document=doc_pub, score=5)
        Rating.objects.create(user=inactive_u, document=doc_pub, score=3)
        Rating.objects.create(user=inactive_u, document=doc_priv, score=1)

        Report.objects.create(reporter=active_u, document=doc_pub, reason=Report.Reason.SPAM, status=Report.Status.PENDING)
        Report.objects.create(reporter=inactive_u, document=doc_pub, reason=Report.Reason.OTHER, status=Report.Status.REVIEWING)
        Report.objects.create(reporter=active_u, comment=cmt, reason=Report.Reason.SPAM, status=Report.Status.RESOLVED, resolution_note='Đã xử lý.')
        Report.objects.create(reporter=self.admin_user, comment=cmt, reason=Report.Reason.OTHER, status=Report.Status.DISMISSED, resolution_note='Bỏ qua.')

        self.client.force_login(self.admin_user)
        res = self.client.get(self.admin_url)
        self.assertEqual(res.status_code, 200)

        kpi = res.context['kpi']
        self.assertEqual(kpi['total_users'], 3)
        self.assertEqual(kpi['active_users'], 2)
        self.assertEqual(kpi['inactive_users'], 1)
        self.assertEqual(kpi['total_documents'], 4)
        self.assertEqual(kpi['pending_documents'], 1)
        self.assertEqual(kpi['approved_documents'], 2)
        self.assertEqual(kpi['rejected_documents'], 1)
        self.assertEqual(kpi['total_downloads'], 2)
        self.assertEqual(kpi['total_favorites'], 1)
        self.assertEqual(kpi['total_comments'], 1)
        self.assertEqual(kpi['total_ratings'], 3)
        self.assertEqual(kpi['avg_public_rating'], 4.0)
        self.assertEqual(kpi['pending_reports'], 1)
        self.assertEqual(kpi['reviewing_reports'], 1)
        self.assertEqual(kpi['resolved_reports'], 1)
        self.assertEqual(kpi['dismissed_reports'], 1)

        # Kiểm tra category 0 tài liệu vẫn hiển thị với doc_count=0
        cat_map = {c['slug']: c['doc_count'] for c in res.context['category_stats']}
        self.assertEqual(cat_map[cat_with_docs.slug], 4)
        self.assertEqual(cat_map[cat_empty.slug], 0)

        # Kiểm tra 30-day chart map đúng múi giờ +07:00 và loại bản ghi > 30 ngày
        self.assertEqual(res.context['upload_daily_map'].get(target_local_date.isoformat()), 1)
        self.assertEqual(res.context['uploads_30d_total'], 3)  # loại doc_rej 45 ngày trước
        self.assertEqual(res.context['download_daily_map'].get(target_local_date.isoformat()), 1)
        self.assertEqual(res.context['downloads_30d_total'], 1)  # loại dl2 45 ngày trước


@override_settings(PRIVATE_MEDIA_ROOT=DASHBOARD_PRIVATE_ROOT)
class ModeratorDashboardDataTest(TestCase):
    """Kiểm thử dữ liệu hàng đợi kiểm duyệt, phân trang và cách ly dữ liệu Admin trên Moderator Dashboard."""

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(DASHBOARD_PRIVATE_ROOT, ignore_errors=True)

    def setUp(self):
        self.client = Client()
        call_command('setup_roles')
        mod_group = Group.objects.get(name='Moderators')
        self.mod = User.objects.create_user(
            username='mod_queue', email='mod_queue@example.com', password='ModPass2026@!', is_staff=True
        )
        self.mod.groups.add(mod_group)
        self.user_a = User.objects.create_user(
            username='mod_user_a', email='mod_user_a@example.com', password='UserPass2026@!'
        )
        self.user_b = User.objects.create_user(
            username='mod_user_b', email='mod_user_b@example.com', password='UserPass2026@!'
        )
        self.category = Category.objects.create(name='An toàn thông tin', slug='an-toan-thong-tin')
        self.mod_url = reverse('dashboard:moderator')

    def _create_doc(self, idx, *, status):
        reviewed_at = timezone.now() if status != Document.Status.PENDING else None
        reviewed_by = self.mod if reviewed_at else None
        return Document.objects.create(
            title=f'Tài liệu kiểm duyệt #{idx}',
            slug=f'tl-kiem-duyet-{idx}',
            category=self.category,
            uploader=self.user_a,
            file=SimpleUploadedFile(f'tl_{idx}.pdf', b'%PDF-1.4\n%%EOF', content_type='application/pdf'),
            original_filename=f'tl_{idx}.pdf',
            file_size=14,
            file_extension='.pdf',
            mime_type='application/pdf',
            status=status,
            reviewed_by=reviewed_by,
            reviewed_at=reviewed_at,
        )

    def test_moderator_dashboard_queues_pagination_and_no_admin_user_leak(self):
        # Tạo 12 tài liệu Pending để kiểm tra phân trang 10/trang
        for i in range(1, 13):
            self._create_doc(i, status=Document.Status.PENDING)
        approved_doc = self._create_doc(99, status=Document.Status.APPROVED)

        visible_cmt = Comment.objects.create(user=self.user_a, document=approved_doc, content='Bình luận hiển thị', is_visible=True)
        hidden_cmt = Comment.objects.create(user=self.user_b, document=approved_doc, content='Bình luận cần xem xét ẩn', is_visible=False)

        Report.objects.create(reporter=self.user_a, document=approved_doc, reason=Report.Reason.SPAM, status=Report.Status.PENDING)
        Report.objects.create(reporter=self.user_b, document=approved_doc, reason=Report.Reason.OTHER, status=Report.Status.REVIEWING, reviewed_by=self.mod)
        Report.objects.create(
            reporter=self.user_a,
            comment=visible_cmt,
            reason=Report.Reason.SPAM,
            status=Report.Status.RESOLVED,
            reviewed_by=self.mod,
            reviewed_at=timezone.now(),
            resolution_note='Đã xử lý xong.',
        )

        self.client.force_login(self.mod)
        res = self.client.get(self.mod_url)
        self.assertEqual(res.status_code, 200)

        summary = res.context['summary']
        self.assertEqual(summary['pending_documents_count'], 12)
        self.assertEqual(summary['pending_reports_count'], 1)
        self.assertEqual(summary['reviewing_reports_count'], 1)
        self.assertEqual(summary['hidden_comments_count'], 1)

        # Phân trang: trang 1 có 10, trang 2 có 2
        self.assertEqual(len(res.context['pending_documents_page'].object_list), 10)
        res_p2 = self.client.get(f'{self.mod_url}?doc_page=2')
        self.assertEqual(len(res_p2.context['pending_documents_page'].object_list), 2)

        # Chỉ comment bị ẩn mới nằm trong hidden_comments_page
        hidden_ids = [c.pk for c in res.context['hidden_comments_page'].object_list]
        self.assertEqual(hidden_ids, [hidden_cmt.pk])

        # Hàng đợi đã xử lý gần đây
        self.assertEqual(len(res.context['recent_moderated_documents']), 1)
        self.assertEqual(len(res.context['recent_resolved_reports']), 1)

        # Không rò rỉ dữ liệu Admin Dashboard (KPI user) sang Moderator Dashboard
        self.assertNotIn('kpi', res.context)
        self.assertNotContains(res, 'Admin Dashboard — Thống kê hệ thống')
        self.assertNotContains(res, 'Tổng người dùng')


@override_settings(PRIVATE_MEDIA_ROOT=DASHBOARD_PRIVATE_ROOT)
class EndToEndWorkflowTest(TestCase):
    """Kiểm thử toàn trình các luồng nghiệp vụ A–I của hệ thống DocShare bằng Django Test Client."""

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(DASHBOARD_PRIVATE_ROOT, ignore_errors=True)

    def setUp(self):
        self.client = Client()
        call_command('setup_roles')
        self.admin_group = Group.objects.get(name='Administrators')
        self.mod_group = Group.objects.get(name='Moderators')

        self.moderator = User.objects.create_user(
            username='e2e_mod', email='e2e_mod@example.com', password='ModPass2026@!', is_staff=True
        )
        self.moderator.groups.add(self.mod_group)

        self.admin_user = User.objects.create_user(
            username='e2e_admin', email='e2e_admin@example.com', password='AdminPass2026@!', is_staff=True
        )
        self.admin_user.groups.add(self.admin_group)

        self.member_b = User.objects.create_user(
            username='e2e_member_b', email='e2e_member_b@example.com', password='UserPass2026@!'
        )
        self.category = Category.objects.create(name='Công nghệ Web E2E', slug='cong-nghe-web-e2e')

    def _pdf_upload(self, filename='sample.pdf'):
        content = (
            b'%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n'
            b'%%EOF\n'
        )
        return SimpleUploadedFile(filename, content, content_type='application/pdf')

    def test_workflows_a_through_i_end_to_end(self):
        # WORKFLOW A — New User: Register -> Login -> View profile -> Edit profile -> Change password -> Logout
        reg_res = self.client.post(reverse('accounts:register'), data={
            'full_name': 'Nguyễn Minh E2E',
            'email': 'e2e_new@example.com',
            'username': 'e2e_user_a',
            'password1': 'StrongPass2026@!',
            'password2': 'StrongPass2026@!',
        })
        self.assertRedirects(reg_res, reverse('accounts:login'))
        user_a = User.objects.get(username='e2e_user_a')

        login_res = self.client.post(reverse('accounts:login'), data={
            'username': 'e2e_user_a',
            'password': 'StrongPass2026@!',
        })
        self.assertRedirects(login_res, reverse('home'))

        prof_res = self.client.get(reverse('accounts:profile'))
        self.assertEqual(prof_res.status_code, 200)
        self.assertContains(prof_res, 'Nguyễn Minh E2E')

        edit_prof_res = self.client.post(reverse('accounts:profile_edit'), data={
            'full_name': 'Nguyễn Minh Đã Sửa',
            'email': 'e2e_new@example.com',
            'bio': 'Sinh viên CNTT',
        })
        self.assertRedirects(edit_prof_res, reverse('accounts:profile'))
        user_a.refresh_from_db()
        self.assertEqual(user_a.full_name, 'Nguyễn Minh Đã Sửa')

        pwd_res = self.client.post(reverse('accounts:password_change'), data={
            'old_password': 'StrongPass2026@!',
            'new_password1': 'NewStrongPass2026@!',
            'new_password2': 'NewStrongPass2026@!',
        })
        self.assertRedirects(pwd_res, reverse('accounts:profile'))
        user_a.refresh_from_db()

        logout_res = self.client.post(reverse('accounts:logout'))
        self.assertRedirects(logout_res, reverse('home'))
        self.assertEqual(
            self.client.post(reverse('accounts:login'), data={
                'username': 'e2e_user_a',
                'password': 'NewStrongPass2026@!',
            }).status_code,
            302,
        )

        # WORKFLOW B — Upload and Moderation
        up_res = self.client.post(reverse('documents:upload'), data={
            'title': 'Giáo trình Django E2E',
            'description': 'Tài liệu thực hành Django',
            'category': self.category.pk,
            'visibility': Document.Visibility.PUBLIC,
            'file': self._pdf_upload('django_e2e.pdf'),
        })
        self.assertRedirects(up_res, reverse('documents:my_list'))
        pub_doc = Document.objects.get(title='Giáo trình Django E2E')
        self.assertEqual(pub_doc.status, Document.Status.PENDING)

        self.client.force_login(self.moderator)
        queue_res = self.client.get(reverse('moderation:list'))
        self.assertContains(queue_res, pub_doc.title)
        with self.captureOnCommitCallbacks(execute=True):
            app_res = self.client.post(reverse('moderation:approve', args=[pub_doc.slug]))
            self.assertRedirects(app_res, reverse('moderation:list'))
        pub_doc.refresh_from_db()
        self.assertEqual(pub_doc.status, Document.Status.APPROVED)
        self.assertTrue(
            Notification.objects.filter(
                recipient=user_a,
                notification_type=Notification.NotificationType.DOCUMENT_APPROVED,
                related_document=pub_doc,
            ).exists()
        )

        # WORKFLOW C — Document Discovery (Guest)
        self.client.logout()
        home_res = self.client.get(reverse('home'))
        self.assertEqual(home_res.status_code, 200)
        self.assertContains(home_res, f'action="{reverse("documents:search")}"')

        search_res = self.client.get(reverse('documents:search'), data={'q': 'Django E2E', 'category': self.category.slug})
        self.assertEqual(search_res.status_code, 200)
        self.assertContains(search_res, pub_doc.title)

        det_res = self.client.get(reverse('documents:detail', args=[pub_doc.slug]))
        self.assertEqual(det_res.status_code, 200)

        dl_res = self.client.get(reverse('documents:download', args=[pub_doc.slug]))
        try:
            self.assertEqual(dl_res.status_code, 200)
            self.assertEqual(dl_res['X-Content-Type-Options'], 'nosniff')
        finally:
            for closer in getattr(dl_res, '_resource_closers', []):
                closer()
        self.assertEqual(Download.objects.filter(document=pub_doc).count(), 1)

        # WORKFLOW D — Private Documents
        self.client.force_login(user_a)
        self.client.post(reverse('documents:upload'), data={
            'title': 'Tài liệu Riêng tư E2E',
            'description': 'Nội bộ cá nhân',
            'category': self.category.pk,
            'visibility': Document.Visibility.PRIVATE,
            'file': self._pdf_upload('private_e2e.pdf'),
        })
        priv_doc = Document.objects.get(title='Tài liệu Riêng tư E2E')
        self.client.force_login(self.moderator)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse('moderation:approve', args=[priv_doc.slug]))

        self.client.force_login(self.member_b)
        self.assertEqual(self.client.get(reverse('documents:detail', args=[priv_doc.slug])).status_code, 403)
        self.assertEqual(self.client.get(reverse('documents:download', args=[priv_doc.slug])).status_code, 403)

        self.client.force_login(user_a)
        self.assertEqual(self.client.get(reverse('documents:detail', args=[priv_doc.slug])).status_code, 200)
        priv_dl = self.client.get(reverse('documents:download', args=[priv_doc.slug]))
        try:
            self.assertEqual(priv_dl.status_code, 200)
        finally:
            for closer in getattr(priv_dl, '_resource_closers', []):
                closer()

        # WORKFLOW E — Editing Approved Document
        self.client.post(reverse('documents:edit', args=[pub_doc.slug]), data={
            'title': 'Giáo trình Django E2E v2',
            'description': 'Cập nhật nội dung mới',
            'category': self.category.pk,
            'visibility': Document.Visibility.PUBLIC,
        })
        pub_doc.refresh_from_db()
        self.assertEqual(pub_doc.status, Document.Status.PENDING)
        # Kiểm tra dưới góc nhìn Khách/Công khai: tài liệu đã biến mất khỏi danh sách công khai
        self.client.logout()
        public_after_edit = self.client.get(reverse('documents:public_list'))
        self.assertNotIn(pub_doc, public_after_edit.context['documents'])
        self.assertNotContains(public_after_edit, pub_doc.title)

        self.client.force_login(self.moderator)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse('moderation:approve', args=[pub_doc.slug]))
        pub_doc.refresh_from_db()
        self.assertEqual(pub_doc.status, Document.Status.APPROVED)

        # WORKFLOW F & G — Community & Reports
        self.client.force_login(self.member_b)
        self.client.post(reverse('documents:favorite_add', args=[pub_doc.slug]))
        self.assertTrue(Favorite.objects.filter(user=self.member_b, document=pub_doc).exists())
        self.client.post(reverse('documents:favorite_remove', args=[pub_doc.slug]))
        self.assertFalse(Favorite.objects.filter(user=self.member_b, document=pub_doc).exists())

        self.client.post(reverse('comments:create', args=[pub_doc.slug]), data={'content': 'Bình luận hay'})
        cmt = Comment.objects.get(user=self.member_b, document=pub_doc)
        self.client.post(reverse('comments:edit', args=[cmt.pk]), data={'content': 'Bình luận rất hữu ích'})
        cmt.refresh_from_db()
        self.assertEqual(cmt.content, 'Bình luận rất hữu ích')
        self.client.post(reverse('comments:delete', args=[cmt.pk]))
        self.assertFalse(Comment.objects.filter(pk=cmt.pk).exists())

        self.client.post(reverse('documents:rating_add', args=[pub_doc.slug]), data={'score': 5})
        self.assertEqual(Rating.objects.get(user=self.member_b, document=pub_doc).score, 5)

        self.client.post(reverse('reports:report_document', args=[pub_doc.slug]), data={
            'reason': Report.Reason.SPAM,
            'description': 'Kiểm tra luồng báo cáo E2E',
        })
        rep = Report.objects.get(reporter=self.member_b, document=pub_doc)
        self.assertEqual(
            self.client.post(reverse('reports:update', args=[rep.pk]), data={
                'status': Report.Status.RESOLVED,
                'resolution_note': 'Tự xử lý',
            }).status_code,
            403,
        )

        self.client.force_login(self.moderator)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse('reports:update', args=[rep.pk]), data={
                'status': Report.Status.REVIEWING,
                'resolution_note': '',
            })
            self.client.post(reverse('reports:update', args=[rep.pk]), data={
                'status': Report.Status.RESOLVED,
                'resolution_note': 'Đã kiểm tra báo cáo.',
            })

        # WORKFLOW H — Notifications
        self.client.force_login(self.member_b)
        notif_res = self.client.get(reverse('notifications:list'))
        self.assertContains(notif_res, f'Báo cáo #{rep.pk}')
        self.assertNotContains(notif_res, 'Tài liệu của bạn đã được phê duyệt')
        first_notif = Notification.objects.filter(recipient=self.member_b, is_read=False).first()
        self.client.post(reverse('notifications:mark_read', args=[first_notif.pk]))
        first_notif.refresh_from_db()
        self.assertTrue(first_notif.is_read)
        self.client.post(reverse('notifications:mark_all_read'))
        self.assertEqual(Notification.objects.filter(recipient=self.member_b, is_read=False).count(), 0)

        before_count = Notification.objects.count()
        with self.captureOnCommitCallbacks(execute=True):
            with self.assertRaises(RuntimeError):
                with transaction.atomic():
                    notify_document_approved(document=pub_doc, actor=self.moderator)
                    raise RuntimeError('Rollback E2E')
        self.assertEqual(Notification.objects.count(), before_count)

        # WORKFLOW I — Dashboards & Idempotent seed_demo_data
        self.client.force_login(self.member_b)
        self.assertEqual(self.client.get(reverse('dashboard:admin')).status_code, 403)
        self.assertEqual(self.client.get(reverse('dashboard:moderator')).status_code, 403)

        self.client.force_login(self.moderator)
        self.assertEqual(self.client.get(reverse('dashboard:moderator')).status_code, 200)
        self.assertEqual(self.client.get(reverse('dashboard:admin')).status_code, 403)

        self.client.force_login(self.admin_user)
        admin_res = self.client.get(reverse('dashboard:admin'))
        self.assertEqual(admin_res.status_code, 200)
        self.assertEqual(admin_res.context['kpi']['total_documents'], 2)
        self.assertEqual(admin_res.context['kpi']['approved_documents'], 2)
        self.assertEqual(admin_res.context['kpi']['resolved_reports'], 1)
        self.assertContains(admin_res, 'typeof Chart === \'undefined\'')

        # Kiểm tra lệnh seed_demo_data idempotent và không tạo tài khoản đặc quyền
        users_before = User.objects.count()
        call_command('seed_demo_data', uploader='e2e_user_a')
        call_command('seed_demo_data', uploader='e2e_user_a')
        self.assertEqual(User.objects.count(), users_before)
        self.assertEqual(Document.objects.filter(slug='demo-tai-lieu-django-co-ban').count(), 1)


@override_settings(PRIVATE_MEDIA_ROOT=DASHBOARD_PRIVATE_ROOT)
class PersonalDocumentAnalyticsTest(TestCase):
    """Kiểm thử toàn diện tính năng 'Thống kê tài liệu của tôi' (/dashboard/my-statistics/)."""

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(DASHBOARD_PRIVATE_ROOT, ignore_errors=True)

    def setUp(self):
        self.client = Client()
        call_command('setup_roles')
        self.admin_group = Group.objects.get(name='Administrators')
        self.mod_group = Group.objects.get(name='Moderators')

        self.user_a = User.objects.create_user(
            username='my_stat_a', email='my_stat_a@example.com', password='UserPass2026@!'
        )
        self.user_b = User.objects.create_user(
            username='my_stat_b', email='my_stat_b@example.com', password='UserPass2026@!'
        )
        self.user_c = User.objects.create_user(
            username='my_stat_c', email='my_stat_c@example.com', password='UserPass2026@!'
        )
        self.moderator = User.objects.create_user(
            username='my_stat_mod', email='my_stat_mod@example.com', password='ModPass2026@!', is_staff=True
        )
        self.moderator.groups.add(self.mod_group)

        self.admin_user = User.objects.create_user(
            username='my_stat_admin', email='my_stat_admin@example.com', password='AdminPass2026@!', is_staff=True
        )
        self.admin_user.groups.add(self.admin_group)

        self.superuser = User.objects.create_superuser(
            username='my_stat_root', email='my_stat_root@example.com', password='RootPass2026@!'
        )

        self.category = Category.objects.create(name='Khoa học dữ liệu', slug='khoa-hoc-du-lieu')
        self.url = reverse('dashboard:my_statistics')

    def _create_doc(self, uploader, title, slug, *, status=Document.Status.APPROVED, visibility=Document.Visibility.PUBLIC):
        pdf = SimpleUploadedFile(f'{slug}.pdf', b'%PDF-1.4\n%analytics\n%%EOF\n', content_type='application/pdf')
        return Document.objects.create(
            title=title,
            slug=slug,
            description=f'Mô tả {title}',
            category=self.category,
            uploader=uploader,
            file=pdf,
            original_filename=f'{slug}.pdf',
            file_size=pdf.size,
            file_extension='.pdf',
            mime_type='application/pdf',
            status=status,
            visibility=visibility,
        )

    def test_access_control_all_roles_navbar_and_empty_account(self):
        # 1. Guest không truy cập được và không thấy link navbar
        home_guest = self.client.get(reverse('home'))
        self.assertNotContains(home_guest, self.url)
        self.assertNotContains(home_guest, 'Thống kê của tôi')
        res_guest = self.client.get(self.url)
        self.assertRedirects(res_guest, f"{reverse('accounts:login')}?next={self.url}")

        # 2. Mọi vai trò đăng nhập đều truy cập được, thấy link navbar, và POST trả 405
        for account in (self.user_a, self.moderator, self.admin_user, self.superuser):
            self.client.force_login(account)
            res = self.client.get(self.url)
            self.assertEqual(res.status_code, 200)
            self.assertContains(res, self.url)
            self.assertContains(res, 'Thống kê của tôi')
            self.assertEqual(self.client.post(self.url).status_code, 405)
            # Tài khoản rỗng hiển thị 0 toàn bộ và empty state
            kpi = res.context['kpi']
            self.assertEqual(kpi['total_documents'], 0)
            self.assertEqual(kpi['total_views'], 0)
            self.assertEqual(kpi['total_favorites'], 0)
            self.assertEqual(kpi['total_downloads'], 0)
            self.assertEqual(kpi['total_visible_comments'], 0)
            self.assertEqual(kpi['total_ratings'], 0)
            self.assertEqual(kpi['total_interactions'], 0)
            self.assertIsNone(kpi['avg_rating'])
            self.assertContains(res, 'Bạn chưa có tài liệu nào để thống kê')

        # 3. Admin Dashboard và Moderator Dashboard vẫn giữ nguyên kiểm soát quyền
        self.client.force_login(self.user_a)
        self.assertEqual(self.client.get(reverse('dashboard:admin')).status_code, 403)
        self.assertEqual(self.client.get(reverse('dashboard:moderator')).status_code, 403)
        self.client.force_login(self.moderator)
        self.assertEqual(self.client.get(reverse('dashboard:moderator')).status_code, 200)
        self.assertEqual(self.client.get(reverse('dashboard:admin')).status_code, 403)
        self.client.force_login(self.admin_user)
        self.assertEqual(self.client.get(reverse('dashboard:admin')).status_code, 200)

    def test_data_isolation_parameter_tampering_and_exact_metrics_no_join_multiplication(self):
        # User A có đầy đủ 4 loại tài liệu: Public+Approved, Private+Approved, Public+Pending, Public+Rejected
        doc_a_pub = self._create_doc(self.user_a, 'Tài liệu A Công khai', 'stat-a-pub')
        doc_a_priv = self._create_doc(
            self.user_a, 'Tài liệu A Riêng tư', 'stat-a-priv',
            status=Document.Status.APPROVED, visibility=Document.Visibility.PRIVATE
        )
        doc_a_pend = self._create_doc(
            self.user_a, 'Tài liệu A Chờ duyệt', 'stat-a-pend',
            status=Document.Status.PENDING, visibility=Document.Visibility.PUBLIC
        )
        doc_a_rej = self._create_doc(
            self.user_a, 'Tài liệu A Từ chối', 'stat-a-rej',
            status=Document.Status.REJECTED, visibility=Document.Visibility.PUBLIC
        )

        # User B và Moderator cũng có tài liệu riêng
        doc_b = self._create_doc(self.user_b, 'Tài liệu Bí mật của User B', 'stat-b-priv', visibility=Document.Visibility.PRIVATE)
        doc_mod = self._create_doc(self.moderator, 'Tài liệu riêng Moderator', 'stat-mod-pub')

        # Kiểm tra views_count: chỉ tăng khi người khác xem hợp lệ (GET), KHÔNG tăng khi owner tự xem hoặc 403
        self.client.force_login(self.user_a)
        self.client.get(reverse('documents:detail', args=[doc_a_pub.slug]))  # owner tự xem -> không tăng
        self.client.logout()
        self.client.get(reverse('documents:detail', args=[doc_a_pub.slug]))  # Guest xem 1 lần -> +1
        self.assertEqual(self.client.get(reverse('documents:detail', args=[doc_a_priv.slug])).status_code, 403)  # 403 -> không tăng
        self.client.force_login(self.user_b)
        self.client.get(reverse('documents:detail', args=[doc_a_pub.slug]))  # User B xem 1 lần -> +1

        # Downloads thực tế: 1 Guest + 2 User trên doc_a_pub, cộng 1 download trên doc_b (không được tính cho A)
        dl_guest = self.client
        dl_guest.logout()
        for url in (
            reverse('documents:download', args=[doc_a_pub.slug]),
        ):
            r = dl_guest.get(url)
            for closer in getattr(r, '_resource_closers', []):
                closer()
        for downloader in (self.user_b, self.user_c):
            self.client.force_login(downloader)
            r = self.client.get(reverse('documents:download', args=[doc_a_pub.slug]))
            for closer in getattr(r, '_resource_closers', []):
                closer()
        # Tài liệu của B có download nhưng không ảnh hưởng thống kê của A
        self.client.force_login(self.user_b)
        rb = self.client.get(reverse('documents:download', args=[doc_b.slug]))
        for closer in getattr(rb, '_resource_closers', []):
            closer()

        # Tệp bị thiếu không làm tăng Download
        doc_a_priv.file.storage.delete(doc_a_priv.file.name)
        self.client.force_login(self.user_a)
        r_missing = self.client.get(reverse('documents:download', args=[doc_a_priv.slug]))
        self.assertEqual(r_missing.status_code, 404)

        # Favorites: 2 favorites hiện tại trên doc_a_pub; User C thêm rồi xóa -> chỉ còn 2
        Favorite.objects.create(user=self.user_b, document=doc_a_pub)
        Favorite.objects.create(user=self.user_a, document=doc_a_pub)
        self.client.force_login(self.user_c)
        self.client.post(reverse('documents:favorite_add', args=[doc_a_pub.slug]))
        self.client.post(reverse('documents:favorite_remove', args=[doc_a_pub.slug]))
        # Favorite cho doc_b không được tính vào của User A
        Favorite.objects.create(user=self.user_b, document=doc_b)

        # Comments: 3 bình luận hiển thị + 1 bình luận ẩn (bị loại và không lộ nội dung)
        Comment.objects.create(user=self.user_b, document=doc_a_pub, content='NỘI DUNG BÌNH LUẬN BÍ MẬT 1', is_visible=True)
        Comment.objects.create(user=self.user_c, document=doc_a_pub, content='NỘI DUNG BÌNH LUẬN BÍ MẬT 2', is_visible=True)
        Comment.objects.create(user=self.user_a, document=doc_a_pub, content='Bình luận của tác giả', is_visible=True)
        Comment.objects.create(user=self.user_b, document=doc_a_pub, content='BÌNH LUẬN ĐÃ BỊ ẨN', is_visible=False)
        Comment.objects.create(user=self.user_a, document=doc_b, content='Bình luận trên tài liệu B', is_visible=True)

        # Ratings: 2 đánh giá (5 và 3 -> avg 4.0) trên doc_a_pub
        Rating.objects.create(user=self.user_b, document=doc_a_pub, score=5)
        Rating.objects.create(user=self.user_c, document=doc_a_pub, score=3)
        Rating.objects.create(user=self.user_a, document=doc_b, score=1)

        # Reports: 2 báo cáo trên doc_a_pub (KHÔNG được tính vào total_interactions)
        Report.objects.create(reporter=self.user_b, document=doc_a_pub, reason=Report.Reason.SPAM)
        Report.objects.create(reporter=self.user_c, document=doc_a_pub, reason=Report.Reason.OTHER)

        # Kiểm tra User A (kể cả khi truyền giả mạo ?user_id=, ?uploader=, ?owner=)
        self.client.force_login(self.user_a)
        with CaptureQueriesContext(connection) as ctx:
            res_a = self.client.get(self.url, {
                'user_id': self.user_b.pk,
                'uploader': self.moderator.pk,
                'owner': self.superuser.pk,
            })
        self.assertEqual(res_a.status_code, 200)

        # Xác nhận không có query nào chứa IN (SELECT ... LIMIT ...) (chống MySQL Error 1235)
        for q in ctx.captured_queries:
            sql_upper = q['sql'].upper()
            if 'IN (SELECT' in sql_upper:
                self.assertNotIn('LIMIT', sql_upper.split('IN (SELECT', 1)[1])

        kpi_a = res_a.context['kpi']
        self.assertEqual(kpi_a['total_documents'], 4)
        self.assertEqual(kpi_a['total_views'], 2)
        self.assertEqual(kpi_a['total_favorites'], 2)
        self.assertEqual(kpi_a['total_downloads'], 3)
        self.assertEqual(kpi_a['total_visible_comments'], 3)
        self.assertEqual(kpi_a['total_ratings'], 2)
        self.assertEqual(kpi_a['total_interactions'], 7)  # 2 fav + 3 visible_cmt + 2 ratings (0 report)
        self.assertEqual(kpi_a['avg_rating'], 4.0)

        # Xác nhận không nhân bản kết quả từng dòng
        docs_map = {d.pk: d for d in res_a.context['documents']}
        self.assertEqual(set(docs_map.keys()), {doc_a_pub.pk, doc_a_priv.pk, doc_a_pend.pk, doc_a_rej.pk})
        pub_row = docs_map[doc_a_pub.pk]
        self.assertEqual(pub_row.views_count, 2)
        self.assertEqual(pub_row.favorites_count, 2)
        self.assertEqual(pub_row.visible_comments_count, 3)
        self.assertEqual(pub_row.ratings_count, 2)
        self.assertEqual(pub_row.total_interactions, 7)
        self.assertEqual(pub_row.downloads_log_count, 3)

        # Không lộ dữ liệu người khác và không lộ nội dung bình luận
        self.assertNotContains(res_a, doc_b.title)
        self.assertNotContains(res_a, doc_mod.title)
        self.assertNotContains(res_a, 'NỘI DUNG BÌNH LUẬN BÍ MẬT 1')
        self.assertNotContains(res_a, 'BÌNH LUẬN ĐÃ BỊ ẨN')

        # Moderator chỉ thấy tài liệu của chính Moderator, không thấy dữ liệu toàn hệ thống ở trang này
        self.client.force_login(self.moderator)
        res_mod = self.client.get(self.url)
        self.assertEqual(res_mod.context['kpi']['total_documents'], 1)
        self.assertEqual([d.pk for d in res_mod.context['documents']], [doc_mod.pk])
        self.assertNotContains(res_mod, doc_a_pub.title)

        # User B chỉ thấy tài liệu của B
        self.client.force_login(self.user_b)
        res_b = self.client.get(self.url)
        self.assertEqual(res_b.context['kpi']['total_documents'], 1)
        self.assertEqual(res_b.context['kpi']['total_downloads'], 1)
        self.assertEqual(res_b.context['kpi']['total_favorites'], 1)

    def test_sorting_and_pagination_within_user_scope(self):
        # Tạo 12 tài liệu cho user_a và 3 tài liệu nhiễu cho user_b
        docs = []
        for i in range(12):
            doc = self._create_doc(self.user_a, f'Tài liệu Sort #{i:02d}', f'sort-a-{i:02d}')
            Document.objects.filter(pk=doc.pk).update(views_count=(i + 1) * 5)
            # Tạo số lượng favorites / downloads / interactions phân biệt
            if i % 3 == 0:
                Favorite.objects.create(user=self.user_b, document=doc)
            if i % 2 == 0:
                Download.objects.create(document=doc, user=self.user_b)
            if i == 5:
                Comment.objects.create(user=self.user_b, document=doc, content='c1', is_visible=True)
                Comment.objects.create(user=self.user_c, document=doc, content='c2', is_visible=True)
                Rating.objects.create(user=self.user_b, document=doc, score=5)
            docs.append(doc)

        for j in range(3):
            b_doc = self._create_doc(self.user_b, f'Nhiễu User B #{j}', f'sort-b-{j}')
            Document.objects.filter(pk=b_doc.pk).update(views_count=9999)

        self.client.force_login(self.user_a)

        # Kiểm tra phân trang không trùng và không thiếu (10 trang 1 + 2 trang 2 = 12)
        p1 = self.client.get(self.url, {'sort': 'views', 'dir': 'desc', 'page': 1})
        p2 = self.client.get(self.url, {'sort': 'views', 'dir': 'desc', 'page': 2})
        ids_p1 = [d.pk for d in p1.context['documents']]
        ids_p2 = [d.pk for d in p2.context['documents']]
        self.assertEqual(len(ids_p1), 10)
        self.assertEqual(len(ids_p2), 2)
        self.assertEqual(len(set(ids_p1) | set(ids_p2)), 12)
        self.assertEqual(set(ids_p1) & set(ids_p2), set())
        # Tài liệu đầu trang 1 có views cao nhất (60)
        self.assertEqual(p1.context['documents'][0].views_count, 60)

        # Kiểm tra sắp xếp theo các tiêu chí bắt buộc
        for sort_key, attr in (
            ('views', 'views_count'),
            ('favorites', 'favorites_count'),
            ('comments', 'visible_comments_count'),
            ('ratings', 'ratings_count'),
            ('interactions', 'total_interactions'),
            ('downloads', 'downloads_log_count'),
        ):
            r_desc = self.client.get(self.url, {'sort': sort_key, 'dir': 'desc'})
            vals_desc = [getattr(d, attr) for d in r_desc.context['documents']]
            self.assertEqual(vals_desc, sorted(vals_desc, reverse=True))

            r_asc = self.client.get(self.url, {'sort': sort_key, 'dir': 'asc'})
            vals_asc = [getattr(d, attr) for d in r_asc.context['documents']]
            self.assertEqual(vals_asc, sorted(vals_asc))

