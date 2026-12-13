from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin, GroupAdmin
from django.contrib.auth.forms import UserChangeForm
from django.contrib.auth.models import Group

from .models import CustomUser


class NonSuperuserUserChangeForm(forms.ModelForm):
    """
    Form quản trị an toàn dành riêng cho Non-superuser Administrators.
    Chỉ cho phép quản lý thông tin nghiệp vụ và trạng thái kích hoạt (is_active).
    Tuyệt đối không chứa hoặc cho phép xử lý: is_staff, is_superuser, groups, user_permissions, password.
    """
    class Meta:
        model = CustomUser
        fields = ('full_name', 'email', 'avatar', 'bio', 'is_active')


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    """
    Cấu hình quản trị CustomUser trong Django Admin với cơ chế kiểm soát đặc quyền nghiêm ngặt.
    Hỗ trợ hai chế độ phân quyền:
    1. Superuser: Toàn quyền quản trị tài khoản, gán quyền và nhóm.
    2. Non-superuser Administrators: Chỉ được xem, chỉnh sửa thông tin nghiệp vụ và
       kích hoạt/vô hiệu hóa (is_active). Tuyệt đối KHÔNG được can thiệp vào các trường
       đặc quyền: is_staff, is_superuser, groups, user_permissions.
    """
    model = CustomUser
    list_display = ['username', 'email', 'full_name', 'is_active', 'is_staff', 'is_superuser', 'date_joined']
    list_filter = ['is_active', 'is_staff', 'is_superuser', 'date_joined']
    search_fields = ['username', 'email', 'full_name']
    ordering = ['-date_joined']

    # Fieldsets mặc định đầy đủ cho Superuser
    superuser_fieldsets = (
        (None, {'fields': ('username', 'password')}),
        ('Thông tin cá nhân', {'fields': ('full_name', 'email', 'avatar', 'bio')}),
        ('Phân quyền hệ thống', {
            'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions'),
        }),
        ('Thời gian quan trọng', {'fields': ('last_login', 'date_joined')}),
    )

    # Fieldsets an toàn cho Non-superuser Administrators
    non_superuser_fieldsets = (
        ('Thông tin tài khoản (Chỉ đọc)', {'fields': ('username', 'last_login', 'date_joined')}),
        ('Thông tin cá nhân', {'fields': ('full_name', 'email', 'avatar', 'bio')}),
        ('Trạng thái hoạt động', {'fields': ('is_active',)}),
    )

    def get_fieldsets(self, request, obj=None):
        if request.user.is_superuser:
            return self.superuser_fieldsets
        return self.non_superuser_fieldsets

    def get_readonly_fields(self, request, obj=None):
        """
        Đối với Non-superuser: username, last_login, date_joined là chỉ đọc
        để ngăn chặn việc mạo danh hoặc chỉnh sửa mốc thời gian.
        """
        if request.user.is_superuser:
            return ['last_login', 'date_joined']
        return ['username', 'last_login', 'date_joined']

    def get_form(self, request, obj=None, **kwargs):
        """
        Sử dụng NonSuperuserUserChangeForm cho Non-superuser để đảm bảo các trường
        đặc quyền không tồn tại trong form fields.
        """
        if not request.user.is_superuser:
            return NonSuperuserUserChangeForm
        return super().get_form(request, obj, **kwargs)

    def has_add_permission(self, request):
        """
        Chỉ Superuser mới có quyền tạo người dùng trực tiếp từ Django Admin.
        Người dùng thông thường đăng ký qua trang công khai với đầy đủ kiểm định nghiệp vụ.
        """
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        """
        Chỉ Superuser mới có quyền xóa vĩnh viễn tài khoản trong Django Admin.
        Non-superuser Administrators quản lý người dùng bằng chính sách vô hiệu hóa (is_active=False).
        """
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        """
        Non-superuser Administrators không được phép xem thông tin tài khoản Superuser.
        """
        if not request.user.is_superuser and obj and obj.is_superuser:
            return False
        return super().has_view_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        """
        Non-superuser Administrators không được phép chỉnh sửa tài khoản Superuser.
        Ngăn chặn việc khóa tài khoản hoặc phá hoại tài khoản quản trị tối cao.
        """
        if not request.user.is_superuser and obj and obj.is_superuser:
            return False
        return super().has_change_permission(request, obj)

    def save_model(self, request, obj, form, change):
        """
        Lớp phòng thủ chiều sâu (Defense in Depth):
        Nếu người gửi không phải Superuser, bảo toàn giá trị ban đầu trong database
        của is_staff và is_superuser.
        """
        if not request.user.is_superuser:
            if change and obj.pk:
                orig = CustomUser.objects.get(pk=obj.pk)
                obj.is_staff = orig.is_staff
                obj.is_superuser = orig.is_superuser
            else:
                obj.is_staff = False
                obj.is_superuser = False
        super().save_model(request, obj, form, change)

    def save_related(self, request, form, formsets, change):
        """
        Bảo vệ quan hệ Many-to-Many (Groups và User Permissions):
        Non-superuser Administrators tuyệt đối không thể thay đổi groups hoặc permissions.
        """
        if not request.user.is_superuser:
            orig = CustomUser.objects.get(pk=form.instance.pk)
            super().save_related(request, form, formsets, change)
            # Khôi phục nguyên trạng groups và permissions
            form.instance.groups.set(orig.groups.all())
            form.instance.user_permissions.set(orig.user_permissions.all())
        else:
            super().save_related(request, form, formsets, change)


# Hủy đăng ký Group mặc định và đăng ký lại với SecureGroupAdmin
admin.site.unregister(Group)


@admin.register(Group)
class SecureGroupAdmin(GroupAdmin):
    """
    Chỉ cho phép Superuser xem, tạo, sửa hoặc xóa các Nhóm quyền (Groups/Permissions).
    Các vai trò nhân viên thông thường (Administrators, Moderators) tuyệt đối không có quyền truy cập.
    """
    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser
