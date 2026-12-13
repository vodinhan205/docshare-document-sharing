import shutil
import tempfile
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError
from django.db.models import ProtectedError
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from categories.models import Category
from documents.models import Document

User = get_user_model()
TEMP_PRIVATE_MEDIA = tempfile.mkdtemp()


@override_settings(PRIVATE_MEDIA_ROOT=TEMP_PRIVATE_MEDIA)
class CategoryModelTest(TestCase):
    """Kiểm thử Category Model: tạo mới, slug duy nhất, chuẩn hóa tên, trạng thái và bảo vệ quan hệ."""

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_PRIVATE_MEDIA, ignore_errors=True)

    def test_create_category_and_str_representation(self):
        """Tạo danh mục thành công, tự động sinh slug tiếng Việt và __str__ trả về tên."""
        cat = Category.objects.create(
            name='Công nghệ Thông tin',
            description='Tài liệu lập trình và mạng máy tính',
            icon='bi-laptop'
        )
        self.assertEqual(str(cat), 'Công nghệ Thông tin')
        self.assertEqual(cat.slug, 'cong-nghe-thong-tin')
        self.assertTrue(cat.is_active)
        self.assertIsNotNone(cat.created_at)
        self.assertIsNotNone(cat.updated_at)

    def test_vietnamese_d_transliteration_in_slug(self):
        """Chữ 'Đ'/'đ' trong tiếng Việt phải được chuyển thành 'd' trong slug."""
        cat = Category.objects.create(name='Đồ án Tốt nghiệp')
        self.assertEqual(cat.slug, 'do-an-tot-nghiep')

    def test_unique_slug_enforcement(self):
        """Ràng buộc slug duy nhất ở mức cơ sở dữ liệu."""
        Category.objects.create(name='Toán học', slug='toan-hoc')
        with self.assertRaises(IntegrityError):
            Category.objects.create(name='Toán cao cấp', slug='toan-hoc')

    def test_name_normalization_and_case_insensitive_validation(self):
        """Tên danh mục được chuẩn hóa khoảng trắng và chặn trùng lặp không phân biệt hoa/thường."""
        Category.objects.create(name='Kinh tế học')
        dup = Category(name='  KINH   tế   học  ')
        with self.assertRaises(ValidationError) as ctx:
            dup.full_clean()
        self.assertIn('name', ctx.exception.message_dict)

    def test_active_inactive_behavior(self):
        """Hỗ trợ ẩn/hiện danh mục bằng is_active thay vì xóa."""
        cat = Category.objects.create(name='Ngoại ngữ', is_active=True)
        cat.is_active = False
        cat.save()
        cat.refresh_from_db()
        self.assertFalse(cat.is_active)

    def test_category_delete_protected_when_has_documents(self):
        """Không cho phép xóa danh mục đang chứa tài liệu (on_delete=PROTECT)."""
        cat = Category.objects.create(name='Cơ sở dữ liệu')
        uploader = User.objects.create_user(
            username='uploader_cat',
            email='uploader_cat@example.com',
            password='StrongPassword2026@!'
        )
        pdf_file = SimpleUploadedFile('db.pdf', b'%PDF-1.4\n%test\n', content_type='application/pdf')
        Document.objects.create(
            title='Giáo trình MySQL 8.4',
            category=cat,
            uploader=uploader,
            file=pdf_file,
            original_filename='db.pdf',
            file_size=pdf_file.size,
            file_extension='.pdf',
            mime_type='application/pdf'
        )
        with self.assertRaises(ProtectedError):
            cat.delete()


@override_settings(PRIVATE_MEDIA_ROOT=TEMP_PRIVATE_MEDIA)
class CategoryCRUDAndAuthorizationTest(TestCase):
    """Kiểm thử giao diện công khai, quản trị Category CRUD và phân quyền RBAC."""

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_PRIVATE_MEDIA, ignore_errors=True)

    def setUp(self):
        self.client = Client()
        call_command('setup_roles')
        self.admin_group = Group.objects.get(name='Administrators')
        self.mod_group = Group.objects.get(name='Moderators')

        self.regular_user = User.objects.create_user(
            username='student_cat',
            email='student_cat@example.com',
            password='Password123!'
        )
        self.moderator = User.objects.create_user(
            username='mod_cat',
            email='mod_cat@example.com',
            password='Password123!'
        )
        self.moderator.groups.add(self.mod_group)

        self.admin_user = User.objects.create_user(
            username='admin_cat',
            email='admin_cat@example.com',
            password='Password123!',
            is_staff=True
        )
        self.admin_user.groups.add(self.admin_group)

        self.active_cat = Category.objects.create(name='Lập trình Web', is_active=True)
        self.inactive_cat = Category.objects.create(name='Danh mục ẩn', is_active=False)

    def test_public_list_shows_only_active_categories(self):
        """Danh sách công khai chỉ hiển thị các danh mục đang hoạt động."""
        response = self.client.get(reverse('categories:list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Lập trình Web')
        self.assertNotContains(response, 'Danh mục ẩn')

    def test_inactive_category_detail_returns_404(self):
        """Truy cập chi tiết danh mục đã vô hiệu hóa trả về 404."""
        response = self.client.get(reverse('categories:detail', args=[self.inactive_cat.slug]))
        self.assertEqual(response.status_code, 404)

    def test_category_detail_shows_only_allowed_documents(self):
        """Trang chi tiết danh mục chỉ hiển thị tài liệu Public+Approved hoặc của chính người xem."""
        pdf1 = SimpleUploadedFile('pub.pdf', b'%PDF-1.4\n', content_type='application/pdf')
        pdf2 = SimpleUploadedFile('priv.pdf', b'%PDF-1.4\n', content_type='application/pdf')
        pdf3 = SimpleUploadedFile('pend.pdf', b'%PDF-1.4\n', content_type='application/pdf')

        Document.objects.create(
            title='Tài liệu Công khai Đã duyệt',
            category=self.active_cat,
            uploader=self.regular_user,
            file=pdf1,
            original_filename='pub.pdf',
            file_size=pdf1.size,
            file_extension='.pdf',
            mime_type='application/pdf',
            status=Document.Status.APPROVED,
            visibility=Document.Visibility.PUBLIC,
        )
        Document.objects.create(
            title='Tài liệu Riêng tư Đã duyệt',
            category=self.active_cat,
            uploader=self.regular_user,
            file=pdf2,
            original_filename='priv.pdf',
            file_size=pdf2.size,
            file_extension='.pdf',
            mime_type='application/pdf',
            status=Document.Status.APPROVED,
            visibility=Document.Visibility.PRIVATE,
        )
        Document.objects.create(
            title='Tài liệu Chờ duyệt',
            category=self.active_cat,
            uploader=self.regular_user,
            file=pdf3,
            original_filename='pend.pdf',
            file_size=pdf3.size,
            file_extension='.pdf',
            mime_type='application/pdf',
            status=Document.Status.PENDING,
            visibility=Document.Visibility.PUBLIC,
        )

        # Guest chỉ thấy Public + Approved
        guest_res = self.client.get(reverse('categories:detail', args=[self.active_cat.slug]))
        self.assertEqual(guest_res.status_code, 200)
        self.assertContains(guest_res, 'Tài liệu Công khai Đã duyệt')
        self.assertNotContains(guest_res, 'Tài liệu Riêng tư Đã duyệt')
        self.assertNotContains(guest_res, 'Tài liệu Chờ duyệt')

    def test_regular_user_and_moderator_cannot_manage_categories(self):
        """User thường và Moderator bị từ chối (403) khi truy cập quản trị danh mục."""
        protected_urls = [
            reverse('categories:manage'),
            reverse('categories:create'),
            reverse('categories:edit', args=[self.active_cat.slug]),
        ]
        for account in (self.regular_user, self.moderator):
            self.client.force_login(account)
            for url in protected_urls:
                res = self.client.get(url)
                self.assertEqual(res.status_code, 403)
            deact_res = self.client.post(reverse('categories:deactivate', args=[self.active_cat.slug]))
            self.assertEqual(deact_res.status_code, 403)

    def test_administrator_can_create_edit_deactivate_and_handle_slug_collision(self):
        """Administrator có quyền tạo, sửa, vô hiệu hóa/kích hoạt lại và xử lý trùng slug."""
        self.client.force_login(self.admin_user)

        # Tạo danh mục mới
        res = self.client.post(reverse('categories:create'), data={
            'name': 'Trí tuệ Nhân tạo',
            'description': 'Tài liệu AI & Machine Learning',
            'icon': 'bi-cpu',
            'is_active': 'on',
        })
        self.assertRedirects(res, reverse('categories:manage'))
        ai_cat = Category.objects.get(name='Trí tuệ Nhân tạo')
        self.assertEqual(ai_cat.slug, 'tri-tue-nhan-tao')

        # Tạo danh mục trùng slug (khác ký tự đặc biệt nhưng cùng slug 'ai-robotics') -> tự thêm hậu tố
        res_col1 = self.client.post(reverse('categories:create'), data={
            'name': 'AI - Robotics',
            'description': 'Bản 1',
            'is_active': 'on',
        })
        self.assertRedirects(res_col1, reverse('categories:manage'))

        res2 = self.client.post(reverse('categories:create'), data={
            'name': 'AI & Robotics',
            'description': 'Bản 2',
            'is_active': 'on',
        })
        self.assertRedirects(res2, reverse('categories:manage'))
        cat1 = Category.objects.get(name='AI - Robotics')
        cat2 = Category.objects.get(name='AI & Robotics')
        self.assertEqual(cat1.slug, 'ai-robotics')
        self.assertNotEqual(cat2.slug, cat1.slug)
        self.assertTrue(cat2.slug.startswith('ai-robotics-'))

        # Vô hiệu hóa và kích hoạt lại
        self.client.post(reverse('categories:deactivate', args=[ai_cat.slug]))
        ai_cat.refresh_from_db()
        self.assertFalse(ai_cat.is_active)

        self.client.post(reverse('categories:deactivate', args=[ai_cat.slug]))
        ai_cat.refresh_from_db()
        self.assertTrue(ai_cat.is_active)

