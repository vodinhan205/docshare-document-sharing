from django.core.management.base import BaseCommand
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.contrib.auth import get_user_model
from categories.models import Category
from comments.models import Comment
from dashboard.models import DashboardAccess
from documents.models import Document, Report

User = get_user_model()


class Command(BaseCommand):
    help = (
        'Khởi tạo và cấu hình các nhóm quyền (Roles / Groups) trong hệ thống DocShare.\n'
        'Lệnh này đảm bảo tính Idempotent: có thể chạy nhiều lần an toàn mà không làm mất dữ liệu\n'
        'hoặc tạo bản ghi trùng lặp.'
    )

    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE('=== BẮT ĐẦU CẤU HÌNH CÁC NHÓM QUYỀN HỆ THỐNG (DOCSHARE ROLES) ==='))

        user_ct = ContentType.objects.get_for_model(User)
        category_ct = ContentType.objects.get_for_model(Category)
        document_ct = ContentType.objects.get_for_model(Document)
        report_ct = ContentType.objects.get_for_model(Report)
        comment_ct = ContentType.objects.get_for_model(Comment)
        dashboard_ct = ContentType.objects.get_for_model(DashboardAccess)
        created_count = 0

        # -------------------------------------------------------------
        # 1. Nhóm kiểm duyệt viên (Moderators)
        # Nguyên tắc Least Privilege:
        # - Không cấp add/change/delete CustomUser.
        # - Không cấp quyền quản trị Users, Groups hay toàn bộ Django Admin.
        # - Ở Phase 3, chỉ cấp quyền xem người dùng (view_customuser).
        # - Các quyền kiểm duyệt tài liệu (documents), bình luận (comments),
        #   báo cáo vi phạm (reports) sẽ được bổ sung khi các model đó tồn tại ở Phase sau.
        # -------------------------------------------------------------
        mod_group, mod_created = Group.objects.get_or_create(name='Moderators')
        if mod_created:
            created_count += 1
            self.stdout.write(self.style.SUCCESS("[TẠO MỚI] Nhóm quyền 'Moderators' đã được tạo."))
        else:
            self.stdout.write(self.style.WARNING("[ĐÃ TỒN TẠI] Nhóm quyền 'Moderators' đã có sẵn."))

        mod_user_perms = Permission.objects.filter(
            content_type=user_ct,
            codename__in=['view_customuser']
        )
        mod_doc_perms = Permission.objects.filter(
            content_type=document_ct,
            codename__in=[
                'can_view_restricted_document',
                'can_moderate_document',
                'can_download_restricted_document',
            ]
        )
        mod_comment_perms = Permission.objects.filter(
            content_type=comment_ct,
            codename__in=['can_moderate_comment']
        )
        mod_report_perms = Permission.objects.filter(
            content_type=report_ct,
            codename__in=['can_manage_report']
        )
        mod_dashboard_perms = Permission.objects.filter(
            content_type=dashboard_ct,
            codename__in=['view_moderator_dashboard']
        )
        mod_permissions = (
            mod_user_perms
            | mod_doc_perms
            | mod_comment_perms
            | mod_report_perms
            | mod_dashboard_perms
        )
        mod_group.permissions.set(mod_permissions)
        self.stdout.write(
            f" -> Đã cấu hình {mod_permissions.count()} quyền cho Moderators: "
            f"{', '.join(mod_permissions.values_list('codename', flat=True))}"
        )

        # -------------------------------------------------------------
        # 2. Nhóm quản trị viên nghiệp vụ (Administrators)
        # Nguyên tắc an toàn:
        # - Chỉ cấp permissions quản trị nghiệp vụ thực sự cần thiết.
        # - Tuyệt đối không đặt is_superuser=True hoặc cấp toàn bộ quyền hệ thống.
        # - Ở Phase 3, cấp quyền xem và chỉnh sửa người dùng (view_customuser, change_customuser)
        #   để quản lý kích hoạt/khóa tài khoản vi phạm.
        # - Không cấp delete_customuser (hệ thống sử dụng chính sách soft deactivation).
        # - Không cấp quyền can thiệp Sessions, ContentTypes, hoặc Permissions hệ thống.
        # -------------------------------------------------------------
        admin_group, admin_created = Group.objects.get_or_create(name='Administrators')
        if admin_created:
            created_count += 1
            self.stdout.write(self.style.SUCCESS("[TẠO MỚI] Nhóm quyền 'Administrators' đã được tạo."))
        else:
            self.stdout.write(self.style.WARNING("[ĐÃ TỒN TẠI] Nhóm quyền 'Administrators' đã có sẵn."))

        admin_user_perms = Permission.objects.filter(
            content_type=user_ct,
            codename__in=['view_customuser', 'change_customuser']
        )
        admin_cat_perms = Permission.objects.filter(
            content_type=category_ct,
            codename__in=['view_category', 'add_category', 'change_category']
        )
        admin_doc_perms = Permission.objects.filter(
            content_type=document_ct,
            codename__in=[
                'can_view_restricted_document',
                'can_moderate_document',
                'can_download_restricted_document',
            ]
        )
        admin_comment_perms = Permission.objects.filter(
            content_type=comment_ct,
            codename__in=['can_moderate_comment']
        )
        admin_report_perms = Permission.objects.filter(
            content_type=report_ct,
            codename__in=['can_manage_report']
        )
        admin_dashboard_perms = Permission.objects.filter(
            content_type=dashboard_ct,
            codename__in=['view_admin_dashboard', 'view_moderator_dashboard']
        )
        admin_permissions = (
            admin_user_perms
            | admin_cat_perms
            | admin_doc_perms
            | admin_comment_perms
            | admin_report_perms
            | admin_dashboard_perms
        )
        admin_group.permissions.set(admin_permissions)
        self.stdout.write(
            f" -> Đã cấu hình {admin_permissions.count()} quyền cho Administrators: "
            f"{', '.join(admin_permissions.values_list('codename', flat=True))}"
        )

        # -------------------------------------------------------------
        # Hướng dẫn quản trị phân quyền an toàn
        # -------------------------------------------------------------
        self.stdout.write(self.style.SUCCESS('\n=== CẤU HÌNH NHÓM QUYỀN THÀNH CÔNG ==='))
        self.stdout.write(self.style.NOTICE(
            "\n[HƯỚNG DẪN QUẢN TRỊ AN TOÀN - CẤP VÀ THU HỒI VAI TRÒ]:\n"
            "1. Cấp vai trò (Grant Role):\n"
            "   - Trong Python shell hoặc Django Admin:\n"
            "     >>> from django.contrib.auth.models import Group\n"
            "     >>> from accounts.models import CustomUser\n"
            "     >>> user = CustomUser.objects.get(username='ten_nguoi_dung')\n"
            "     >>> role = Group.objects.get(name='Moderators') # hoặc 'Administrators'\n"
            "     >>> user.groups.add(role)\n"
            "     >>> user.is_staff = True  # Chỉ bật nếu cần đăng nhập giao diện Django Admin\n"
            "     >>> user.save()\n\n"
            "2. Thu hồi vai trò (Revoke Role):\n"
            "     >>> user.groups.remove(role)\n"
            "     >>> if not user.groups.exists() and not user.is_superuser:\n"
            "     >>>     user.is_staff = False  # Thu hồi quyền truy cập Admin\n"
            "     >>> user.save()\n\n"
            "3. Nguyên tắc an toàn:\n"
            "   - Tuyệt đối không cấp is_superuser=True cho tài khoản quản trị nghiệp vụ thông thường.\n"
            "   - Không tự động tạo tài khoản Admin mặc định với mật khẩu tĩnh (hardcoded).\n"
            "   - Tạo Superuser duy nhất bằng lệnh an toàn: python manage.py createsuperuser.\n"
        ))
