from django import forms
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from PIL import Image
import io

User = get_user_model()


class CustomUserCreationForm(forms.ModelForm):
    """
    Form đăng ký tài khoản người dùng mới.
    Bao gồm các trường: username, email, full_name, password1, password2.
    """
    full_name = forms.CharField(
        label='Họ và tên',
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Ví dụ: Nguyễn Văn An',
            'autocomplete': 'name',
        })
    )
    email = forms.EmailField(
        label='Địa chỉ email',
        required=True,
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'Ví dụ: an.nguyen@sinhvien.edu.vn',
            'autocomplete': 'email',
        })
    )
    username = forms.CharField(
        label='Tên đăng nhập',
        max_length=150,
        required=True,
        help_text='Tối đa 150 ký tự. Chỉ gồm chữ cái, chữ số và các ký tự @/./+/-/_',
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Ví dụ: nguyenvana',
            'autocomplete': 'username',
        })
    )
    password1 = forms.CharField(
        label='Mật khẩu',
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': '••••••••',
            'autocomplete': 'new-password',
        }),
        help_text='Mật khẩu tối thiểu 8 ký tự, không được quá phổ biến hoặc thuần số.'
    )
    password2 = forms.CharField(
        label='Xác nhận mật khẩu',
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': '••••••••',
            'autocomplete': 'new-password',
        }),
        help_text='Nhập lại mật khẩu vừa nhập ở trên.'
    )

    class Meta:
        model = User
        fields = ('username', 'email', 'full_name')

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if not email:
            raise ValidationError('Vui lòng nhập địa chỉ email hợp lệ.')
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError('Địa chỉ email này đã được sử dụng. Vui lòng chọn một email khác.')
        return email

    def clean_username(self):
        username = self.cleaned_data.get('username', '').strip()
        if not username:
            raise ValidationError('Vui lòng nhập tên đăng nhập.')
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError('Tên đăng nhập này đã tồn tại. Vui lòng chọn tên đăng nhập khác.')
        return username

    def clean(self):
        cleaned_data = super().clean()
        password1 = cleaned_data.get('password1')
        password2 = cleaned_data.get('password2')

        if password1 and password2:
            if password1 != password2:
                self.add_error('password2', 'Mật khẩu xác nhận không khớp. Vui lòng nhập lại.')
            else:
                # Kiểm tra tính an toàn của mật khẩu bằng password validators của Django
                dummy_user = User(
                    username=cleaned_data.get('username', ''),
                    email=cleaned_data.get('email', ''),
                    full_name=cleaned_data.get('full_name', '')
                )
                try:
                    validate_password(password1, user=dummy_user)
                except ValidationError as error:
                    self.add_error('password1', error)

        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data['password1'])
        # Luôn ép các cờ phân quyền chuẩn cho người dùng đăng ký công khai
        user.is_active = True
        user.is_staff = False
        user.is_superuser = False
        if commit:
            user.save()
            self.save_m2m()
        return user


class CustomAuthenticationForm(AuthenticationForm):
    """
    Form xác thực đăng nhập hỗ trợ cả username hoặc email.
    Cung cấp thông báo lỗi tiếng Việt thân thiện, rõ ràng.
    """
    username = forms.CharField(
        label='Tên đăng nhập hoặc Email',
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Nhập email hoặc tên đăng nhập của bạn',
            'autocomplete': 'username',
            'autofocus': True,
        })
    )
    password = forms.CharField(
        label='Mật khẩu',
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': '••••••••',
            'autocomplete': 'current-password',
        })
    )
    remember_me = forms.BooleanField(
        label='Ghi nhớ đăng nhập',
        required=False,
        initial=False,
        widget=forms.CheckboxInput(attrs={
            'class': 'form-check-input',
        })
    )

    error_messages = {
        'invalid_login': 'Tên đăng nhập / Email hoặc mật khẩu không chính xác. Vui lòng thử lại.',
        'inactive': 'Tài khoản này đã bị tạm khóa hoặc vô hiệu hóa. Vui lòng liên hệ ban quản trị.',
    }

    def clean(self):
        username = self.cleaned_data.get('username')
        password = self.cleaned_data.get('password')

        if username and password:
            clean_username = username.strip()
            # Nếu người dùng nhập định dạng email, tìm username tương ứng
            if '@' in clean_username:
                user_obj = User.objects.filter(email__iexact=clean_username).first()
                if user_obj:
                    clean_username = user_obj.username

            self.user_cache = authenticate(
                self.request,
                username=clean_username,
                password=password
            )
            if self.user_cache is None:
                raise self.get_invalid_login_error()
            else:
                self.confirm_login_allowed(self.user_cache)

        return self.cleaned_data


class CustomUserProfileForm(forms.ModelForm):
    """
    Form chỉnh sửa thông tin hồ sơ người dùng: họ tên, email, bio và ảnh đại diện.
    Kiểm tra bảo mật và dung lượng ảnh đại diện (tối đa 2MB, xác thực bằng Pillow).
    """
    full_name = forms.CharField(
        label='Họ và tên',
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Nhập họ và tên đầy đủ',
        })
    )
    email = forms.EmailField(
        label='Địa chỉ email',
        required=True,
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'email@example.com',
        })
    )
    bio = forms.CharField(
        label='Giới thiệu bản thân',
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 4,
            'placeholder': 'Chia sẻ đôi nét về bản thân, chuyên ngành hoặc sở thích nghiên cứu...',
        })
    )
    avatar = forms.ImageField(
        label='Ảnh đại diện',
        required=False,
        widget=forms.ClearableFileInput(attrs={
            'class': 'form-control',
            'accept': 'image/*',
        }),
        help_text='Hỗ trợ JPEG, PNG, WEBP, GIF. Dung lượng tối đa 2MB.'
    )

    class Meta:
        model = User
        fields = ('full_name', 'email', 'avatar', 'bio')

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if not email:
            raise ValidationError('Vui lòng nhập địa chỉ email hợp lệ.')

        # Kiểm tra trùng lặp email với các tài khoản khác (loại trừ tài khoản hiện tại)
        existing = User.objects.filter(email__iexact=email)
        if self.instance and self.instance.pk:
            existing = existing.exclude(pk=self.instance.pk)

        if existing.exists():
            raise ValidationError('Địa chỉ email này đã được một tài khoản khác sử dụng.')
        return email

    def clean_avatar(self):
        avatar = self.cleaned_data.get('avatar')
        if not avatar:
            return avatar

        # Nếu là file mới được tải lên (có thuộc tính size)
        if hasattr(avatar, 'size'):
            # Giới hạn 2MB = 2 * 1024 * 1024 bytes
            max_size = 2 * 1024 * 1024
            if avatar.size > max_size:
                raise ValidationError('Dung lượng ảnh đại diện không được vượt quá 2MB.')

            # Xác thực tệp ảnh thực tế bằng Pillow
            try:
                # Đọc dữ liệu vào bộ nhớ để kiểm tra
                image_bytes = avatar.read()
                avatar.seek(0)
                img = Image.open(io.BytesIO(image_bytes))
                img.verify()

                # Kiểm tra định dạng ảnh hợp lệ
                valid_formats = {'JPEG', 'JPG', 'PNG', 'WEBP', 'GIF'}
                if img.format.upper() not in valid_formats:
                    raise ValidationError(
                        'Định dạng ảnh không được hỗ trợ. Vui lòng tải lên ảnh JPEG, PNG, WEBP hoặc GIF.'
                    )
            except ValidationError:
                raise
            except Exception:
                raise ValidationError('Tệp tải lên không phải là định dạng hình ảnh hợp lệ.')

        return avatar


class CustomPasswordChangeForm(PasswordChangeForm):
    """
    Form đổi mật khẩu người dùng với nhãn và chú thích tiếng Việt thân thiện.
    """
    old_password = forms.CharField(
        label='Mật khẩu hiện tại',
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': '••••••••',
            'autocomplete': 'current-password',
        })
    )
    new_password1 = forms.CharField(
        label='Mật khẩu mới',
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': '••••••••',
            'autocomplete': 'new-password',
        }),
        help_text='Mật khẩu mới tối thiểu 8 ký tự, không được quá phổ biến.'
    )
    new_password2 = forms.CharField(
        label='Xác nhận mật khẩu mới',
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': '••••••••',
            'autocomplete': 'new-password',
        }),
        help_text='Nhập lại mật khẩu mới để xác nhận.'
    )
