from datetime import timedelta
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db.models import ProtectedError
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from categories.models import Category
from comments.models import Comment
from documents.models import Document

User = get_user_model()
TEMP_PRIVATE_MEDIA = tempfile.mkdtemp()


@override_settings(PRIVATE_MEDIA_ROOT=TEMP_PRIVATE_MEDIA)
class CommentManagementTest(TestCase):
    """Kiểm thử toàn diện Phase 5B: Comment Model, Validation, CRUD, Moderation và Visibility."""

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_PRIVATE_MEDIA, ignore_errors=True)

    def setUp(self):
        self.client = Client()
        call_command('setup_roles')
        self.mod_group = Group.objects.get(name='Moderators')
        self.admin_group = Group.objects.get(name='Administrators')

        self.author = User.objects.create_user(
            username='cmt_author', email='cmt_author@example.com', password='Password123!', full_name='Tác Giả Bình Luận'
        )
        self.other_user = User.objects.create_user(
            username='cmt_other', email='cmt_other@example.com', password='Password123!'
        )
        self.moderator = User.objects.create_user(
            username='cmt_mod', email='cmt_mod@example.com', password='Password123!'
        )
        self.moderator.groups.add(self.mod_group)

        self.unauth_mod_group = Group.objects.create(name='NoCommentModPermGroup')
        self.unauth_mod = User.objects.create_user(
            username='cmt_unauth_mod', email='cmt_unauth@example.com', password='Password123!'
        )
        self.unauth_mod.groups.add(self.unauth_mod_group)

        self.admin_user = User.objects.create_user(
            username='cmt_admin', email='cmt_admin@example.com', password='Password123!', is_staff=True
        )
        self.admin_user.groups.add(self.admin_group)

        self.superuser = User.objects.create_superuser(
            username='cmt_super', email='cmt_super@example.com', password='Password123!'
        )

        self.category = Category.objects.create(name='Lập trình Python', is_active=True)
        self.pub_app = self._make_doc('Tài liệu Công khai Duyệt', Document.Status.APPROVED, Document.Visibility.PUBLIC)
        self.priv_app = self._make_doc('Tài liệu Riêng tư', Document.Status.APPROVED, Document.Visibility.PRIVATE)
        self.pub_pend = self._make_doc('Tài liệu Chờ duyệt', Document.Status.PENDING, Document.Visibility.PUBLIC)
        self.pub_rej = self._make_doc('Tài liệu Từ chối', Document.Status.REJECTED, Document.Visibility.PUBLIC)

    def _make_doc(self, title, status, visibility):
        pdf = SimpleUploadedFile('cmt.pdf', b'%PDF-1.4\n%cmt\n', content_type='application/pdf')
        return Document.objects.create(
            title=title,
            description='Mô tả',
            category=self.category,
            uploader=self.author,
            file=pdf,
            original_filename='cmt.pdf',
            file_size=pdf.size,
            file_extension='.pdf',
            mime_type='application/pdf',
            status=status,
            visibility=visibility,
        )

    def test_comment_model_relationships_ordering_and_indexes(self):
        """Kiểm tra quan hệ, ordering (-created_at), index và ràng buộc xóa user/document."""
        c1 = Comment.objects.create(user=self.author, document=self.pub_app, content='Bình luận thứ nhất')
        Comment.objects.filter(pk=c1.pk).update(created_at=timezone.now() - timedelta(minutes=5))
        c2 = Comment.objects.create(user=self.other_user, document=self.pub_app, content='Bình luận thứ hai')

        self.assertEqual(list(Comment.objects.filter(document=self.pub_app)), [c2, c1])
        index_names = {idx.name for idx in Comment._meta.indexes}
        self.assertIn('cmt_doc_created_idx', index_names)
        self.assertIn('cmt_user_created_idx', index_names)
        self.assertIn('cmt_doc_vis_created_idx', index_names)

        # PROTECT on user delete
        with self.assertRaises(ProtectedError):
            self.other_user.delete()

        # CASCADE on document delete
        self.pub_app.delete()
        self.assertEqual(Comment.objects.count(), 0)

    def test_create_comment_authorization_and_validation(self):
        """Kiểm tra phân quyền tạo bình luận và validate độ dài/khoảng trắng/XSS/mass-assignment."""
        create_url = reverse('comments:create', args=[self.pub_app.slug])

        # Guest bị chuyển hướng đến login
        self.assertRedirects(
            self.client.post(create_url, data={'content': 'Xin chào'}),
            f"{reverse('accounts:login')}?next={create_url}"
        )

        # User (và cả uploader) không thể bình luận trên Private, Pending, Rejected
        for account in (self.author, self.other_user):
            self.client.force_login(account)
            for restricted in (self.priv_app, self.pub_pend, self.pub_rej):
                res = self.client.post(reverse('comments:create', args=[restricted.slug]), data={'content': 'Thử bình luận'})
                self.assertEqual(res.status_code, 403)

        # Kiểm tra validation: rỗng, chỉ khoảng trắng, > 2000 ký tự
        self.client.force_login(self.other_user)
        for bad_content in ('', '   \n\t  ', 'a' * 2001):
            self.client.post(create_url, data={'content': bad_content})
        self.assertEqual(Comment.objects.count(), 0)

        # Ranh giới hợp lệ: 1 ký tự và 2000 ký tự, kèm XSS và giả mạo user/document/is_visible
        self.client.post(create_url, data={'content': 'A'})
        self.client.post(create_url, data={
            'content': 'x' * 2000,
            'user': self.author.pk,
            'document': self.priv_app.pk,
            'is_visible': False,
        })
        self.assertEqual(Comment.objects.count(), 2)
        long_cmt = Comment.objects.get(content='x' * 2000)
        self.assertEqual(long_cmt.user, self.other_user)
        self.assertEqual(long_cmt.document, self.pub_app)
        self.assertTrue(long_cmt.is_visible)

        # Kiểm tra autoescaping XSS trên detail page
        self.client.post(create_url, data={'content': '<script>alert("xss")</script>'})
        detail_res = self.client.get(reverse('documents:detail', args=[self.pub_app.slug]))
        self.assertContains(detail_res, '&lt;script&gt;alert(&quot;xss&quot;)&lt;/script&gt;')
        self.assertNotContains(detail_res, '<script>alert("xss")</script>')

    def test_edit_and_delete_ownership_and_get_safety(self):
        """Tác giả sửa/xóa được bình luận của mình; người khác bị 403; GET không thay đổi dữ liệu."""
        cmt = Comment.objects.create(user=self.author, document=self.pub_app, content='Nội dung gốc')
        edit_url = reverse('comments:edit', args=[cmt.pk])
        del_url = reverse('comments:delete', args=[cmt.pk])

        # User khác bị 403 khi GET hoặc POST edit/delete
        self.client.force_login(self.other_user)
        self.assertEqual(self.client.get(edit_url).status_code, 403)
        self.assertEqual(self.client.post(edit_url, data={'content': 'Sửa lén'}).status_code, 403)
        self.assertEqual(self.client.get(del_url).status_code, 403)
        self.assertEqual(self.client.post(del_url).status_code, 403)
        cmt.refresh_from_db()
        self.assertEqual(cmt.content, 'Nội dung gốc')

        # Tác giả GET edit/delete không làm thay đổi dữ liệu
        self.client.force_login(self.author)
        self.assertEqual(self.client.get(edit_url).status_code, 200)
        self.assertEqual(self.client.get(del_url).status_code, 200)
        cmt.refresh_from_db()
        self.assertEqual(cmt.content, 'Nội dung gốc')

        # Tác giả POST edit thành công
        self.assertRedirects(
            self.client.post(edit_url, data={'content': 'Nội dung đã cập nhật'}),
            reverse('documents:detail', args=[self.pub_app.slug])
        )
        cmt.refresh_from_db()
        self.assertEqual(cmt.content, 'Nội dung đã cập nhật')

        # Tác giả POST delete thành công
        self.assertRedirects(
            self.client.post(del_url),
            reverse('documents:detail', args=[self.pub_app.slug])
        )
        self.assertFalse(Comment.objects.filter(pk=cmt.pk).exists())

    def test_comment_moderation_hide_and_restore(self):
        """Moderator/Admin/Superuser ẩn & khôi phục mềm bình luận; người thiếu permission bị 403; Guest không thấy bình luận ẩn."""
        cmt = Comment.objects.create(user=self.other_user, document=self.pub_app, content='Bình luận cần kiểm tra')
        hide_url = reverse('comments:hide', args=[cmt.pk])
        restore_url = reverse('comments:restore', args=[cmt.pk])
        detail_url = reverse('documents:detail', args=[self.pub_app.slug])

        # Người dùng thường và nhóm thiếu permission bị 403
        for denied in (self.other_user, self.unauth_mod):
            self.client.force_login(denied)
            self.assertEqual(self.client.post(hide_url).status_code, 403)
            self.assertEqual(self.client.post(restore_url).status_code, 403)

        # Moderator ẩn bình luận -> is_visible=False, không xóa vật lý
        self.client.force_login(self.moderator)
        self.assertRedirects(self.client.post(hide_url), detail_url)
        cmt.refresh_from_db()
        self.assertFalse(cmt.is_visible)

        # Guest và User thường không thấy bình luận bị ẩn
        self.client.logout()
        self.assertNotContains(self.client.get(detail_url), 'Bình luận cần kiểm tra')
        self.client.force_login(self.other_user)
        self.assertNotContains(self.client.get(detail_url), 'Bình luận cần kiểm tra')

        # Moderator vẫn thấy bình luận bị ẩn để khôi phục; Admin & Superuser cũng thao tác được
        self.client.force_login(self.moderator)
        self.assertContains(self.client.get(detail_url), 'Bình luận cần kiểm tra')

        for mod_actor in (self.admin_user, self.superuser):
            self.client.force_login(mod_actor)
            self.assertRedirects(self.client.post(restore_url), detail_url)
            cmt.refresh_from_db()
            self.assertTrue(cmt.is_visible)
            self.assertRedirects(self.client.post(hide_url), detail_url)
            cmt.refresh_from_db()
            self.assertFalse(cmt.is_visible)

    def test_restricted_document_hides_comments_and_pagination(self):
        """Khi tài liệu chuyển thành Private/Pending/Rejected, bình luận bị ẩn; phân trang 20 bình luận/trang."""
        for i in range(22):
            Comment.objects.create(user=self.other_user, document=self.pub_app, content=f'Comment số {i:02d}')

        detail_url = reverse('documents:detail', args=[self.pub_app.slug])
        p1 = self.client.get(detail_url)
        self.assertEqual(len(p1.context['comments_page'].object_list), 20)
        p2 = self.client.get(detail_url, {'cpage': 2})
        self.assertEqual(len(p2.context['comments_page'].object_list), 2)

        # Chuyển sang Private, Pending, Rejected -> bình luận không được hiển thị trên detail
        self.client.force_login(self.author)
        for status_val, vis_val in (
            (Document.Status.APPROVED, Document.Visibility.PRIVATE),
            (Document.Status.PENDING, Document.Visibility.PUBLIC),
            (Document.Status.REJECTED, Document.Visibility.PUBLIC),
        ):
            Document.objects.filter(pk=self.pub_app.pk).update(status=status_val, visibility=vis_val)
            res = self.client.get(detail_url)
            self.assertFalse(res.context['can_comment'])
            self.assertNotContains(res, 'Comment số 21')
