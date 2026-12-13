from .models import Notification


def unread_notifications_count(request):
    """
    Context processor cung cấp số lượng thông báo chưa đọc của người dùng hiện tại.
    Không truy vấn CSDL đối với khách vãng lai (Guest).
    """
    user = getattr(request, 'user', None)
    if not user or not user.is_authenticated:
        return {'unread_notifications_count': 0}
    count = Notification.objects.filter(recipient=user, is_read=False).count()
    return {'unread_notifications_count': count}
