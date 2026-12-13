def can_view_admin_dashboard(user) -> bool:
    """
    Kiểm tra quyền truy cập Admin Dashboard phía server.
    Chỉ cấp cho người dùng có permission 'dashboard.view_admin_dashboard' hoặc Superuser.
    """
    return bool(
        user
        and user.is_authenticated
        and (user.is_superuser or user.has_perm('dashboard.view_admin_dashboard'))
    )


def can_view_moderator_dashboard(user) -> bool:
    """
    Kiểm tra quyền truy cập Moderator Dashboard phía server.
    Chỉ cấp cho người dùng có permission 'dashboard.view_moderator_dashboard' hoặc Superuser.
    """
    return bool(
        user
        and user.is_authenticated
        and (user.is_superuser or user.has_perm('dashboard.view_moderator_dashboard'))
    )
