from django.db import models


class DashboardAccess(models.Model):
    """
    Model không quản lý bảng CSDL (unmanaged) dùng để khai báo các permission tường minh
    của ứng dụng `dashboard`:
    - dashboard.view_admin_dashboard
    - dashboard.view_moderator_dashboard
    """

    class Meta:
        managed = False
        default_permissions = ()
        verbose_name = 'Quyền truy cập Dashboard'
        verbose_name_plural = 'Quyền truy cập Dashboard'
        permissions = [
            ('view_admin_dashboard', 'Có thể truy cập Admin Dashboard thống kê hệ thống'),
            ('view_moderator_dashboard', 'Có thể truy cập Moderator Dashboard kiểm duyệt'),
        ]
