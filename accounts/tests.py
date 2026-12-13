import io
import os
import shutil
import tempfile
from PIL import Image
from django.test import TestCase, Client, override_settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.urls import reverse
from django.db.utils import IntegrityError

from accounts.forms import CustomUserCreationForm

User = get_user_model()


def create_test_image(format='PNG', size=(100, 100), color=(0, 74, 198)):
    """Tạo tệp ảnh nhị phân hợp lệ trong bộ nhớ phục vụ kiểm thử."""
    file_obj = io.BytesIO()
    image = Image.new('RGB', size, color=color)
    image.save(file_obj, format=format)
    file_obj.seek(0)
    return file_obj.getvalue()


class CustomUserModelTest(TestCase):
    """Kiểm thử CustomUser Model và các thuộc tính nghiệp vụ cơ bản."""

    def test_create_user_successful(self):
        """Kiểm tra tạo người dùng thành công với email và password được hash."""
        user = User.objects.create_user(
            username='sinhvien01',
            email='sinhvien01@example.com',
            password='SecurePassword123!',
            full_name='Nguyễn Văn Sinh Viên'
        )
        self.assertEqual(user.username, 'sinhvien01')
        self.assertEqual(user.email, 'sinhvien01@example.com')
        self.assertEqual(user.full_name, 'Nguyễn Văn Sinh Viên')
        self.assertEqual(user.get_display_name(), 'Nguyễn Văn Sinh Viên')
        self.assertTrue(user.is_active)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

        # Mật khẩu phải được hash bằng PBKDF2 SHA256, không lưu plaintext
        self.assertTrue(user.check_password('SecurePassword123!'))
        self.assertNotEqual(user.password, 'SecurePassword123!')
        self.assertTrue(user.password.startswith('pbkdf2_sha256$'))

    def test_email_unique_constraint(self):
        """Kiểm tra ràng buộc duy nhất của trường email."""
        User.objects.create_user(
            username='user1',
            email='duplicate@example.com',
            password='Password123!'
        )
        with self.assertRaises(IntegrityError):
            User.objects.create_user(
                username='user2',
                email='duplicate@example.com',
                password='Password123!'
            )

    def test_soft_deactivation_policy(self):
        """Kiểm tra chính sách vô hiệu hóa tài khoản bằng is_active=False thay vì xóa."""
        user = User.objects.create_user(
            username='user_to_deactivate',
            email='deactivate@example.com',
            password='Password123!'
        )
        user.is_active = False
        user.save()

        refreshed_user = User.objects.get(username='user_to_deactivate')
        self.assertFalse(refreshed_user.is_active)
        self.assertIsNotNone(refreshed_user.pk)


class CustomUserCreationFormTest(TestCase):
    """Kiểm thử ModelForm contract của CustomUserCreationForm (commit=True và commit=False)."""

    def test_form_save_commit_false(self):
        """Kiểm tra save(commit=False) trả về đối tượng chưa lưu DB nhưng mật khẩu đã hash và cờ quyền đúng."""
        form_data = {
            'username': 'sinhvien_commit_false',
            'email': 'commit_false@example.com',
            'full_name': 'Sinh Viên Commit False',
            'password1': 'StrongPassword2026@!',
            'password2': 'StrongPassword2026@!',
        }
        form = CustomUserCreationForm(data=form_data)
        self.assertTrue(form.is_valid(), form.errors)

        user = form.save(commit=False)
        # Đối tượng chưa được lưu vào database
        self.assertIsNone(user.pk)
        self.assertFalse(User.objects.filter(username='sinhvien_commit_false').exists())

        # Cờ phân quyền bắt buộc cho đăng ký công khai
        self.assertTrue(user.is_active)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

        # Mật khẩu đã được hash bằng set_password, không lưu plaintext
        self.assertTrue(user.check_password('StrongPassword2026@!'))
        self.assertTrue(user.password.startswith('pbkdf2_sha256$'))

        # Khi gọi user.save() thủ công, đối tượng được lưu thành công vào DB
        user.save()
        self.assertIsNotNone(user.pk)
        self.assertTrue(User.objects.filter(username='sinhvien_commit_false').exists())

    def test_form_save_commit_true(self):
        """Kiểm tra save(commit=True) lưu trực tiếp vào DB với đầy đủ dữ liệu an toàn."""
        form_data = {
            'username': 'sinhvien_commit_true',
            'email': 'commit_true@example.com',
            'full_name': 'Sinh Viên Commit True',
            'password1': 'StrongPassword2026@!',
            'password2': 'StrongPassword2026@!',
        }
        form = CustomUserCreationForm(data=form_data)
        self.assertTrue(form.is_valid(), form.errors)

        user = form.save(commit=True)
        self.assertIsNotNone(user.pk)
        self.assertTrue(User.objects.filter(username='sinhvien_commit_true').exists())
        self.assertTrue(user.is_active)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertTrue(user.check_password('StrongPassword2026@!'))


class RegistrationViewTest(TestCase):
    """Kiểm thử quy trình đăng ký tài khoản (Section A)."""

    def setUp(self):
        self.client = Client()
        self.register_url = reverse('accounts:register')

    def test_register_page_loads_correctly(self):
        """Kiểm tra trang đăng ký trả về HTTP 200 và render form chuẩn."""
        response = self.client.get(self.register_url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'accounts/register.html')
        self.assertContains(response, 'Đăng ký tài khoản')

    def test_register_successful(self):
        """Đăng ký thành công tạo user với is_active=True, password được hash và redirect về login."""
        payload = {
            'full_name': 'Trần Văn Nam',
            'email': '  TranNam@Example.com  ',  # Kiểm tra tự động strip & lowercase
            'username': 'trannam',
            'password1': 'StrongPass2026@!',
            'password2': 'StrongPass2026@!',
        }
        response = self.client.post(self.register_url, data=payload)
        self.assertRedirects(response, reverse('accounts:login'))

        user = User.objects.get(username='trannam')
        self.assertEqual(user.email, 'trannam@example.com')
        self.assertEqual(user.full_name, 'Trần Văn Nam')
        self.assertTrue(user.is_active)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertTrue(user.check_password('StrongPass2026@!'))

    def test_register_duplicate_username_fails(self):
        """Đăng ký với username đã tồn tại (kể cả khác hoa/thường) phải bị từ chối."""
        User.objects.create_user(
            username='trannam',
            email='existing@example.com',
            password='Password123!'
        )
        payload = {
            'full_name': 'Trần Văn Nam 2',
            'email': 'newmail@example.com',
            'username': 'TranNam',
            'password1': 'StrongPass2026@!',
            'password2': 'StrongPass2026@!',
        }
        response = self.client.post(self.register_url, data=payload)
        self.assertEqual(response.status_code, 200)
        self.assertFormError(response.context['form'], 'username', 'Tên đăng nhập này đã tồn tại. Vui lòng chọn tên đăng nhập khác.')

    def test_register_duplicate_email_fails(self):
        """Đăng ký với email đã tồn tại (kể cả khác hoa/thường) phải bị từ chối."""
        User.objects.create_user(
            username='userfirst',
            email='existing@example.com',
            password='Password123!'
        )
        payload = {
            'full_name': 'Người thứ hai',
            'email': 'EXISTING@example.com',
            'username': 'usersecond',
            'password1': 'StrongPass2026@!',
            'password2': 'StrongPass2026@!',
        }
        response = self.client.post(self.register_url, data=payload)
        self.assertEqual(response.status_code, 200)
        self.assertFormError(response.context['form'], 'email', 'Địa chỉ email này đã được sử dụng. Vui lòng chọn một email khác.')

    def test_register_password_mismatch_fails(self):
        """Mật khẩu xác nhận không khớp phải trả về lỗi form."""
        payload = {
            'full_name': 'Nguyễn Văn A',
            'email': 'nguyenvana@example.com',
            'username': 'nguyenvana',
            'password1': 'StrongPass2026@!',
            'password2': 'DifferentPass2026@!',
        }
        response = self.client.post(self.register_url, data=payload)
        self.assertEqual(response.status_code, 200)
        self.assertFormError(response.context['form'], 'password2', 'Mật khẩu xác nhận không khớp. Vui lòng nhập lại.')

    def test_register_weak_password_fails(self):
        """Mật khẩu quá ngắn (< 8 ký tự) bị từ chối bởi password validator."""
        payload = {
            'full_name': 'Nguyễn Văn B',
            'email': 'nguyenvanb@example.com',
            'username': 'nguyenvanb',
            'password1': '12345',
            'password2': '12345',
        }
        response = self.client.post(self.register_url, data=payload)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['form'].has_error('password1'))

    def test_authenticated_user_redirected_from_register(self):
        """Người dùng đã đăng nhập truy cập trang đăng ký sẽ được chuyển hướng về home."""
        user = User.objects.create_user(username='authuser', email='auth@example.com', password='Password123!')
        self.client.force_login(user)
        response = self.client.get(self.register_url)
        self.assertRedirects(response, reverse('home'))

    def test_register_privilege_escalation_blocked_boolean(self):
        """Tấn công leo thang đặc quyền bằng payload boolean/int bị vô hiệu hóa hoàn toàn."""
        admin_group = Group.objects.create(name='Administrators')
        mod_group = Group.objects.create(name='Moderators')
        perm = Permission.objects.first()

        payload = {
            'full_name': 'Hacker Nam',
            'email': 'hackernam@example.com',
            'username': 'hackernam',
            'password1': 'StrongPass2026@!',
            'password2': 'StrongPass2026@!',
            # Các trường đặc quyền cố ý tiêm nhiễm vào POST payload
            'is_staff': True,
            'is_superuser': True,
            'is_active': False,
            'groups': [admin_group.pk, mod_group.pk],
            'user_permissions': [perm.pk] if perm else [],
        }
        response = self.client.post(self.register_url, data=payload)
        self.assertRedirects(response, reverse('accounts:login'))

        # Truy vấn trực tiếp từ cơ sở dữ liệu để xác minh
        user = User.objects.get(username='hackernam')
        self.assertTrue(user.is_active, "is_active phải là True, không bị ghi đè bởi payload.")
        self.assertFalse(user.is_staff, "is_staff phải là False, ngăn chặn leo thang quyền staff.")
        self.assertFalse(user.is_superuser, "is_superuser phải là False, ngăn chặn leo thang quyền superuser.")
        self.assertEqual(user.groups.count(), 0, "Người dùng mới đăng ký không được tự ý gán nhóm quyền.")
        self.assertEqual(user.user_permissions.count(), 0, "Người dùng mới không được tự ý gán user permissions.")

    def test_register_privilege_escalation_blocked_strings(self):
        """Tấn công leo thang đặc quyền bằng chuỗi ký tự 'true', '1', 'false' bị vô hiệu hóa."""
        admin_group = Group.objects.create(name='Administrators')
        payload = {
            'full_name': 'Hacker String',
            'email': 'hackerstring@example.com',
            'username': 'hackerstring',
            'password1': 'StrongPass2026@!',
            'password2': 'StrongPass2026@!',
            'is_staff': 'true',
            'is_superuser': '1',
            'is_active': 'false',
            'groups': [str(admin_group.pk)],
        }
        response = self.client.post(self.register_url, data=payload)
        self.assertRedirects(response, reverse('accounts:login'))

        user = User.objects.get(username='hackerstring')
        self.assertTrue(user.is_active)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertFalse(user.groups.filter(name='Administrators').exists())


class AuthenticationViewTest(TestCase):
    """Kiểm thử quy trình đăng nhập, đăng xuất và phân quyền truy cập (Section B)."""

    def setUp(self):
        self.client = Client()
        self.login_url = reverse('accounts:login')
        self.logout_url = reverse('accounts:logout')
        self.user = User.objects.create_user(
            username='hocvien10',
            email='hocvien10@example.com',
            password='SecurePassword2026@!',
            full_name='Học Viên Mười'
        )

    def test_login_successful_with_username(self):
        """Đăng nhập thành công bằng username."""
        payload = {
            'username': 'hocvien10',
            'password': 'SecurePassword2026@!',
        }
        response = self.client.post(self.login_url, data=payload)
        self.assertRedirects(response, reverse('home'))
        self.assertEqual(int(self.client.session['_auth_user_id']), self.user.pk)

    def test_login_successful_with_email(self):
        """Đăng nhập thành công bằng email thay cho username."""
        payload = {
            'username': 'hocvien10@example.com',
            'password': 'SecurePassword2026@!',
        }
        response = self.client.post(self.login_url, data=payload)
        self.assertRedirects(response, reverse('home'))
        self.assertEqual(int(self.client.session['_auth_user_id']), self.user.pk)

    def test_login_failed_wrong_password(self):
        """Đăng nhập thất bại khi sai mật khẩu."""
        payload = {
            'username': 'hocvien10',
            'password': 'WrongPassword123!',
        }
        response = self.client.post(self.login_url, data=payload)
        self.assertEqual(response.status_code, 200)
        self.assertFalse('_auth_user_id' in self.client.session)
        self.assertTrue(response.context['form'].has_error('__all__'))

    def test_login_failed_inactive_user(self):
        """Người dùng bị khóa (is_active=False) không thể đăng nhập."""
        self.user.is_active = False
        self.user.save()

        payload = {
            'username': 'hocvien10',
            'password': 'SecurePassword2026@!',
        }
        response = self.client.post(self.login_url, data=payload)
        self.assertEqual(response.status_code, 200)
        self.assertFalse('_auth_user_id' in self.client.session)

    def test_login_safe_next_redirect(self):
        """Chuyển hướng đến safe URL chỉ định trong next."""
        payload = {
            'username': 'hocvien10',
            'password': 'SecurePassword2026@!',
            'next': '/accounts/profile/',
        }
        response = self.client.post(self.login_url, data=payload)
        self.assertRedirects(response, '/accounts/profile/')

    def test_login_open_redirect_protection(self):
        """Chống Open Redirect: URL bên ngoài độc hại bị chặn và chuyển hướng về home."""
        payload = {
            'username': 'hocvien10',
            'password': 'SecurePassword2026@!',
            'next': 'https://malicious-external-site.com/steal-token',
        }
        response = self.client.post(self.login_url, data=payload)
        self.assertRedirects(response, reverse('home'))

    def test_logout_get_method_rejected(self):
        """Phương thức GET đến URL logout phải bị từ chối với HTTP 405 Method Not Allowed."""
        self.client.force_login(self.user)
        response = self.client.get(self.logout_url)
        self.assertEqual(response.status_code, 405)

    def test_logout_post_successful(self):
        """Phương thức POST đến URL logout hủy phiên làm việc và chuyển về home."""
        self.client.force_login(self.user)
        self.assertTrue('_auth_user_id' in self.client.session)

        response = self.client.post(self.logout_url)
        self.assertRedirects(response, reverse('home'))
        self.assertFalse('_auth_user_id' in self.client.session)

    def test_authenticated_user_redirected_from_login(self):
        """Người dùng đã đăng nhập truy cập trang login sẽ được chuyển về home."""
        self.client.force_login(self.user)
        response = self.client.get(self.login_url)
        self.assertRedirects(response, reverse('home'))


MEDIA_ROOT_TEST = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=MEDIA_ROOT_TEST)
class ProfileViewTest(TestCase):
    """Kiểm thử xem và chỉnh sửa thông tin cá nhân, avatar (Section C)."""

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_ROOT_TEST, ignore_errors=True)

    def setUp(self):
        self.client = Client()
        self.profile_url = reverse('accounts:profile')
        self.profile_edit_url = reverse('accounts:profile_edit')
        self.user = User.objects.create_user(
            username='user_profile',
            email='profile@example.com',
            password='Password123!',
            full_name='Nguyễn Hồ Sơ',
            bio='Đây là tiểu sử ban đầu.'
        )

    def test_profile_requires_login(self):
        """Khách chưa đăng nhập truy cập trang profile sẽ bị chuyển hướng đến trang login."""
        response = self.client.get(self.profile_url)
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={self.profile_url}")

    def test_profile_displays_correct_data(self):
        """Người dùng đăng nhập xem được đầy đủ thông tin hồ sơ của chính mình."""
        self.client.force_login(self.user)
        response = self.client.get(self.profile_url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'accounts/profile.html')
        self.assertContains(response, 'Nguyễn Hồ Sơ')
        self.assertContains(response, '@user_profile')
        self.assertContains(response, 'profile@example.com')
        self.assertContains(response, 'Đây là tiểu sử ban đầu.')

    def test_profile_edit_successful(self):
        """Cập nhật thông tin họ tên, email và bio thành công."""
        self.client.force_login(self.user)
        payload = {
            'full_name': 'Nguyễn Hồ Sơ Đã Đổi Tên',
            'email': 'new_profile_email@example.com',
            'bio': 'Tiểu sử mới được cập nhật.',
        }
        response = self.client.post(self.profile_edit_url, data=payload)
        self.assertRedirects(response, self.profile_url)

        self.user.refresh_from_db()
        self.assertEqual(self.user.full_name, 'Nguyễn Hồ Sơ Đã Đổi Tên')
        self.assertEqual(self.user.email, 'new_profile_email@example.com')
        self.assertEqual(self.user.bio, 'Tiểu sử mới được cập nhật.')

    def test_profile_edit_duplicate_email_fails(self):
        """Cập nhật trùng email với người dùng khác phải báo lỗi."""
        User.objects.create_user(username='other_user', email='other@example.com', password='Password123!')
        self.client.force_login(self.user)

        payload = {
            'full_name': 'Nguyễn Hồ Sơ',
            'email': 'other@example.com',
            'bio': 'Bio test',
        }
        response = self.client.post(self.profile_edit_url, data=payload)
        self.assertEqual(response.status_code, 200)
        self.assertFormError(response.context['form'], 'email', 'Địa chỉ email này đã được một tài khoản khác sử dụng.')

    def test_profile_edit_valid_avatar_upload(self):
        """Tải lên avatar hợp lệ (PNG nhỏ) thành công."""
        self.client.force_login(self.user)
        image_content = create_test_image(format='PNG', size=(60, 60))
        avatar_file = SimpleUploadedFile('avatar.png', image_content, content_type='image/png')

        payload = {
            'full_name': 'Nguyễn Hồ Sơ',
            'email': self.user.email,
            'bio': self.user.bio,
            'avatar': avatar_file,
        }
        response = self.client.post(self.profile_edit_url, data=payload)
        self.assertRedirects(response, self.profile_url)

        self.user.refresh_from_db()
        self.assertTrue(bool(self.user.avatar))
        self.assertTrue(self.user.avatar.name.endswith('.png'))

    def test_profile_edit_oversized_avatar_fails(self):
        """Tải lên avatar vượt quá dung lượng tối đa 2MB phải bị từ chối."""
        self.client.force_login(self.user)
        # Tạo ảnh PNG hợp lệ nhưng có dung lượng ~3MB (vượt quá giới hạn 2MB)
        buf = io.BytesIO()
        img = Image.frombytes('RGB', (1000, 1000), os.urandom(3000000))
        img.save(buf, format='PNG')
        oversized_content = buf.getvalue()
        avatar_file = SimpleUploadedFile('large.png', oversized_content, content_type='image/png')

        payload = {
            'full_name': 'Nguyễn Hồ Sơ',
            'email': self.user.email,
            'bio': self.user.bio,
            'avatar': avatar_file,
        }
        response = self.client.post(self.profile_edit_url, data=payload)
        self.assertEqual(response.status_code, 200)
        self.assertFormError(response.context['form'], 'avatar', 'Dung lượng ảnh đại diện không được vượt quá 2MB.')

    def test_profile_edit_unsupported_image_format_fails(self):
        """Tải lên tệp ảnh hợp lệ nhưng có định dạng không được hỗ trợ (BMP) phải bị từ chối."""
        self.client.force_login(self.user)
        bmp_content = create_test_image(format='BMP', size=(50, 50))
        avatar_file = SimpleUploadedFile('avatar.bmp', bmp_content, content_type='image/bmp')

        payload = {
            'full_name': 'Nguyễn Hồ Sơ',
            'email': self.user.email,
            'bio': self.user.bio,
            'avatar': avatar_file,
        }
        response = self.client.post(self.profile_edit_url, data=payload)
        self.assertEqual(response.status_code, 200)
        self.assertFormError(
            response.context['form'],
            'avatar',
            'Định dạng ảnh không được hỗ trợ. Vui lòng tải lên ảnh JPEG, PNG, WEBP hoặc GIF.'
        )

    def test_profile_edit_corrupted_image_file_fails(self):
        """Tải lên tệp không phải hình ảnh (ví dụ tệp text giả đuôi ảnh) phải bị từ chối."""
        self.client.force_login(self.user)
        fake_content = b'This is a fake text content simulating a corrupted file'
        avatar_file = SimpleUploadedFile('fake.png', fake_content, content_type='image/png')

        payload = {
            'full_name': 'Nguyễn Hồ Sơ',
            'email': self.user.email,
            'bio': self.user.bio,
            'avatar': avatar_file,
        }
        response = self.client.post(self.profile_edit_url, data=payload)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['form'].has_error('avatar'))

    def test_profile_edit_cannot_escalate_privileges(self):
        """Chỉnh sửa hồ sơ cá nhân không cho phép leo thang đặc quyền is_staff hoặc is_superuser."""
        admin_group = Group.objects.create(name='Administrators')
        self.client.force_login(self.user)

        payload = {
            'full_name': 'Hacker Profile',
            'email': self.user.email,
            'bio': 'Attempting privilege escalation in profile edit',
            'is_staff': True,
            'is_superuser': True,
            'groups': [admin_group.pk],
        }
        response = self.client.post(self.profile_edit_url, data=payload)
        self.assertRedirects(response, self.profile_url)

        self.user.refresh_from_db()
        self.assertEqual(self.user.full_name, 'Hacker Profile')
        self.assertFalse(self.user.is_staff, "Không được phép thay đổi is_staff qua profile edit.")
        self.assertFalse(self.user.is_superuser, "Không được phép thay đổi is_superuser qua profile edit.")
        self.assertEqual(self.user.groups.count(), 0, "Không được phép gán groups qua profile edit.")


class PasswordChangeViewTest(TestCase):
    """Kiểm thử chức năng đổi mật khẩu (Section D)."""

    def setUp(self):
        self.client = Client()
        self.pwd_change_url = reverse('accounts:password_change')
        self.user = User.objects.create_user(
            username='user_change_pwd',
            email='changepwd@example.com',
            password='CurrentPass2026@!'
        )

    def test_password_change_requires_login(self):
        """Đổi mật khẩu yêu cầu phải đăng nhập."""
        response = self.client.get(self.pwd_change_url)
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={self.pwd_change_url}")

    def test_password_change_wrong_old_password_fails(self):
        """Nhập sai mật khẩu cũ sẽ bị từ chối."""
        self.client.force_login(self.user)
        payload = {
            'old_password': 'IncorrectOldPassword123!',
            'new_password1': 'NewValidPass2026@!',
            'new_password2': 'NewValidPass2026@!',
        }
        response = self.client.post(self.pwd_change_url, data=payload)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['form'].has_error('old_password'))

    def test_password_change_successful_and_keeps_session(self):
        """Đổi mật khẩu thành công, hash mật khẩu mới được lưu và phiên đăng nhập vẫn duy trì."""
        self.client.force_login(self.user)
        payload = {
            'old_password': 'CurrentPass2026@!',
            'new_password1': 'NewSuperPass2026@!',
            'new_password2': 'NewSuperPass2026@!',
        }
        response = self.client.post(self.pwd_change_url, data=payload)
        self.assertRedirects(response, reverse('accounts:profile'))

        # Kiểm tra mật khẩu trong DB đã cập nhật
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('NewSuperPass2026@!'))
        self.assertFalse(self.user.check_password('CurrentPass2026@!'))

        # Kiểm tra session vẫn duy trì nhờ update_session_auth_hash
        self.assertEqual(int(self.client.session['_auth_user_id']), self.user.pk)

        # Kiểm tra user vẫn truy cập được trang bảo vệ mà không bị đá ra login
        profile_response = self.client.get(reverse('accounts:profile'))
        self.assertEqual(profile_response.status_code, 200)


class RoleManagementCommandTest(TestCase):
    """Kiểm thử lệnh quản lý setup_roles (Section E)."""

    def test_setup_roles_command_creates_groups_idempotently(self):
        """Kiểm tra setup_roles tạo đúng các group, cấu hình quyền tối thiểu và chạy nhiều lần an toàn."""
        # Chạy lần 1: các group chưa có
        call_command('setup_roles')
        self.assertTrue(Group.objects.filter(name='Moderators').exists())
        self.assertTrue(Group.objects.filter(name='Administrators').exists())

        # Kiểm tra quyền hạn đã gán cho group tuân thủ Least Privilege
        mod_group = Group.objects.get(name='Moderators')
        admin_group = Group.objects.get(name='Administrators')

        mod_codenames = set(mod_group.permissions.values_list('codename', flat=True))
        # Moderators có view_customuser, quyền kiểm duyệt tài liệu, bình luận, báo cáo và Moderator Dashboard
        self.assertEqual(
            mod_codenames,
            {
                'view_customuser',
                'can_view_restricted_document',
                'can_moderate_document',
                'can_download_restricted_document',
                'can_moderate_comment',
                'can_manage_report',
                'view_moderator_dashboard',
            }
        )
        self.assertNotIn('view_admin_dashboard', mod_codenames)
        self.assertNotIn('add_customuser', mod_codenames)
        self.assertNotIn('change_customuser', mod_codenames)
        self.assertNotIn('delete_customuser', mod_codenames)

        admin_codenames = set(admin_group.permissions.values_list('codename', flat=True))
        # Administrators có view/change user, view/add/change category, quyền tài liệu, bình luận, báo cáo và 2 Dashboard
        self.assertEqual(
            admin_codenames,
            {
                'view_customuser',
                'change_customuser',
                'view_category',
                'add_category',
                'change_category',
                'can_view_restricted_document',
                'can_moderate_document',
                'can_download_restricted_document',
                'can_moderate_comment',
                'can_manage_report',
                'view_admin_dashboard',
                'view_moderator_dashboard',
            }
        )
        self.assertNotIn('delete_customuser', admin_codenames)
        self.assertNotIn('delete_category', admin_codenames)
        self.assertNotEqual(admin_group.permissions.count(), Permission.objects.count())

        # Chạy lần 2: phải hoạt động idempotent (không lỗi trùng lặp)
        call_command('setup_roles')
        self.assertEqual(Group.objects.filter(name='Moderators').count(), 1)
        self.assertEqual(Group.objects.filter(name='Administrators').count(), 1)
        self.assertEqual(
            set(mod_group.permissions.values_list('codename', flat=True)),
            {
                'view_customuser',
                'can_view_restricted_document',
                'can_moderate_document',
                'can_download_restricted_document',
                'can_moderate_comment',
                'can_manage_report',
                'view_moderator_dashboard',
            }
        )


class DjangoAdminPrivilegeControlTest(TestCase):
    """
    Kiểm thử kiểm soát đặc quyền trong Django Admin (Django Admin Privilege Control).
    Xác minh Non-superuser Administrators không thể leo thang đặc quyền, không xem/sửa
    các trường đặc quyền, không truy cập Groups/Permissions, và Superuser giữ toàn quyền.
    """

    def setUp(self):
        self.client = Client()
        # Khởi tạo các nhóm quyền
        call_command('setup_roles')
        self.admin_group = Group.objects.get(name='Administrators')
        self.mod_group = Group.objects.get(name='Moderators')

        # 1. Superuser
        self.superuser = User.objects.create_superuser(
            username='root_admin',
            email='root@example.com',
            password='SuperSecretPassword2026@!'
        )

        # 2. Non-superuser Administrator (is_staff=True, thuộc Administrators group)
        self.staff_admin = User.objects.create_user(
            username='staff_admin',
            email='staff_admin@example.com',
            password='StaffPassword2026@!',
            is_staff=True
        )
        self.staff_admin.groups.add(self.admin_group)

        # 3. Target User thông thường để kiểm thử thao tác
        self.target_user = User.objects.create_user(
            username='target_student',
            email='student@example.com',
            password='StudentPassword2026@!',
            full_name='Sinh Viên Thử Nghiệm',
            bio='Tiểu sử sinh viên',
            is_staff=False,
            is_superuser=False,
            is_active=True
        )

    def test_admin_can_access_user_changelist(self):
        """Non-superuser Administrator có thể xem danh sách người dùng trong Django Admin."""
        self.client.force_login(self.staff_admin)
        url = reverse('admin:accounts_customuser_changelist')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'target_student')

    def test_admin_can_view_user_change_form(self):
        """Non-superuser Administrator có thể xem trang chi tiết người dùng."""
        self.client.force_login(self.staff_admin)
        url = reverse('admin:accounts_customuser_change', args=[self.target_user.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'target_student')

    def test_admin_form_does_not_contain_privileged_fields(self):
        """Form hiển thị cho Non-superuser Administrator không chứa các trường đặc quyền."""
        self.client.force_login(self.staff_admin)
        url = reverse('admin:accounts_customuser_change', args=[self.target_user.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)

        form_fields = response.context['adminform'].form.fields
        # Xác minh các trường đặc quyền hoàn toàn không có trong form
        self.assertNotIn('is_staff', form_fields)
        self.assertNotIn('is_superuser', form_fields)
        self.assertNotIn('groups', form_fields)
        self.assertNotIn('user_permissions', form_fields)
        self.assertNotIn('password', form_fields)

        # Nhưng phải chứa các trường cho phép quản lý
        self.assertIn('is_active', form_fields)
        self.assertIn('full_name', form_fields)
        self.assertIn('email', form_fields)

    def test_admin_can_change_is_active(self):
        """Non-superuser Administrator có thể vô hiệu hóa và kích hoạt lại tài khoản (is_active)."""
        self.client.force_login(self.staff_admin)
        url = reverse('admin:accounts_customuser_change', args=[self.target_user.pk])

        # Vô hiệu hóa tài khoản
        payload = {
            'full_name': 'Sinh Viên Thử Nghiệm',
            'email': self.target_user.email,
            'bio': 'Tiểu sử sinh viên',
            '_save': 'Lưu',
            # is_active không gửi hoặc gửi False để tắt
        }
        response = self.client.post(url, data=payload)
        self.assertEqual(response.status_code, 302)

        self.target_user.refresh_from_db()
        self.assertFalse(self.target_user.is_active, "Administrator phải có thể vô hiệu hóa tài khoản.")

        # Kích hoạt lại tài khoản
        payload['is_active'] = 'on'
        response = self.client.post(url, data=payload)
        self.assertEqual(response.status_code, 302)

        self.target_user.refresh_from_db()
        self.assertTrue(self.target_user.is_active, "Administrator phải có thể kích hoạt lại tài khoản.")

    def test_admin_spoofed_post_is_staff_blocked(self):
        """Non-superuser gửi POST giả mạo is_staff=True bị chặn hoàn toàn trong DB."""
        self.client.force_login(self.staff_admin)
        url = reverse('admin:accounts_customuser_change', args=[self.target_user.pk])

        payload = {
            'full_name': 'Sinh Viên Bị Tấn Công',
            'email': self.target_user.email,
            'is_active': 'on',
            'is_staff': True,  # Cố tình tiêm nhiễm
            'is_staff': 'on',
            '_save': 'Lưu',
        }
        self.client.post(url, data=payload)

        self.target_user.refresh_from_db()
        self.assertFalse(self.target_user.is_staff, "is_staff trong DB không được phép thay đổi thành True.")

    def test_admin_spoofed_post_is_superuser_blocked(self):
        """Non-superuser gửi POST giả mạo is_superuser=True bị chặn hoàn toàn trong DB."""
        self.client.force_login(self.staff_admin)
        url = reverse('admin:accounts_customuser_change', args=[self.target_user.pk])

        payload = {
            'full_name': 'Sinh Viên Bị Tấn Công',
            'email': self.target_user.email,
            'is_active': 'on',
            'is_superuser': True,  # Cố tình tiêm nhiễm
            'is_superuser': 'on',
            '_save': 'Lưu',
        }
        self.client.post(url, data=payload)

        self.target_user.refresh_from_db()
        self.assertFalse(self.target_user.is_superuser, "is_superuser trong DB không được phép thay đổi thành True.")

    def test_admin_spoofed_post_groups_blocked(self):
        """Non-superuser gửi POST giả mạo groups bị chặn hoàn toàn, không thể thêm vào Administrators."""
        self.client.force_login(self.staff_admin)
        url = reverse('admin:accounts_customuser_change', args=[self.target_user.pk])

        payload = {
            'full_name': 'Sinh Viên Bị Tấn Công',
            'email': self.target_user.email,
            'is_active': 'on',
            'groups': [self.admin_group.pk],  # Cố tình gán nhóm Administrators
            '_save': 'Lưu',
        }
        self.client.post(url, data=payload)

        self.target_user.refresh_from_db()
        self.assertEqual(self.target_user.groups.count(), 0, "Không được gán nhóm cho người dùng qua POST giả mạo.")

    def test_admin_spoofed_post_user_permissions_blocked(self):
        """Non-superuser gửi POST giả mạo user_permissions bị chặn hoàn toàn trong DB."""
        self.client.force_login(self.staff_admin)
        url = reverse('admin:accounts_customuser_change', args=[self.target_user.pk])
        perm = Permission.objects.first()

        payload = {
            'full_name': 'Sinh Viên Bị Tấn Công',
            'email': self.target_user.email,
            'is_active': 'on',
            'user_permissions': [perm.pk] if perm else [],
            '_save': 'Lưu',
        }
        self.client.post(url, data=payload)

        self.target_user.refresh_from_db()
        self.assertEqual(self.target_user.user_permissions.count(), 0, "Không được gán user permissions qua POST giả mạo.")

    def test_admin_cannot_access_groups_admin(self):
        """Non-superuser Administrator bị cấm truy cập danh sách và form tạo Group (HTTP 403)."""
        self.client.force_login(self.staff_admin)
        # Trang danh sách groups
        list_url = reverse('admin:auth_group_changelist')
        response = self.client.get(list_url)
        self.assertEqual(response.status_code, 403)

        # Trang tạo group
        add_url = reverse('admin:auth_group_add')
        response = self.client.get(add_url)
        self.assertEqual(response.status_code, 403)

    def test_admin_cannot_delete_user(self):
        """Non-superuser Administrator không có quyền xóa người dùng (HTTP 403)."""
        self.client.force_login(self.staff_admin)
        delete_url = reverse('admin:accounts_customuser_delete', args=[self.target_user.pk])

        # GET trang xác nhận xóa bị 403
        response = self.client.get(delete_url)
        self.assertEqual(response.status_code, 403)

        # POST xóa bị 403
        response = self.client.post(delete_url, data={'post': 'yes'})
        self.assertEqual(response.status_code, 403)

        # Người dùng vẫn tồn tại trong DB
        self.assertTrue(User.objects.filter(pk=self.target_user.pk).exists())

    def test_admin_cannot_add_user(self):
        """Non-superuser Administrator không được tạo người dùng từ Django Admin (HTTP 403)."""
        self.client.force_login(self.staff_admin)
        add_url = reverse('admin:accounts_customuser_add')
        response = self.client.get(add_url)
        self.assertEqual(response.status_code, 403)

    def test_admin_cannot_change_superuser(self):
        """Non-superuser Administrator không được phép mở form chỉnh sửa Superuser (HTTP 403)."""
        self.client.force_login(self.staff_admin)
        change_superuser_url = reverse('admin:accounts_customuser_change', args=[self.superuser.pk])
        response = self.client.get(change_superuser_url)
        self.assertEqual(response.status_code, 403)

    def test_superuser_retains_full_admin_capabilities(self):
        """Superuser giữ toàn quyền quản trị: xem các trường đặc quyền, quản lý Groups, thêm/xóa user."""
        self.client.force_login(self.superuser)

        # Superuser truy cập form sửa user thấy đầy đủ các trường đặc quyền
        url = reverse('admin:accounts_customuser_change', args=[self.target_user.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)

        form_fields = response.context['adminform'].form.fields
        self.assertIn('is_staff', form_fields)
        self.assertIn('is_superuser', form_fields)
        self.assertIn('groups', form_fields)
        self.assertIn('user_permissions', form_fields)

        # Superuser truy cập được trang Groups
        group_url = reverse('admin:auth_group_changelist')
        group_response = self.client.get(group_url)
        self.assertEqual(group_response.status_code, 200)

