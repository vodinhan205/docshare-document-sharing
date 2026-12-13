from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .models import Notification


def _safe_notification_redirect(request, fallback_name: str = 'notifications:list'):
    next_url = request.POST.get('next', '').strip()
    if next_url and url_has_allowed_host_and_scheme(
        url=next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(next_url)
    return redirect(fallback_name)


@login_required
def notification_list_view(request):
    """
    Trung tâm thông báo cá nhân của người dùng hiện tại.
    - Chỉ hiển thị thông báo của request.user (không bao giờ lộ thông báo người khác).
    - Phân trang 20 thông báo mỗi trang, tối ưu select_related.
    - Yêu cầu GET chỉ đọc, tuyệt đối không tự đánh dấu đã đọc.
    """
    filter_param = request.GET.get('filter', 'all').strip().lower()
    if filter_param not in ('all', 'unread'):
        filter_param = 'all'

    qs = Notification.objects.filter(recipient=request.user).select_related(
        'actor',
        'related_document',
        'related_report',
    )
    if filter_param == 'unread':
        qs = qs.filter(is_read=False)

    paginator = Paginator(qs, 20)
    page_obj = paginator.get_page(request.GET.get('page'))
    unread_count = Notification.objects.filter(recipient=request.user, is_read=False).count()

    return render(request, 'notifications/notification_list.html', {
        'page_obj': page_obj,
        'notifications': page_obj.object_list,
        'filter_param': filter_param,
        'unread_count': unread_count,
    })


@login_required
@require_POST
def notification_mark_read_view(request, pk):
    """
    Đánh dấu 1 thông báo thuộc request.user là đã đọc (POST + CSRF, idempotent).
    """
    notification = get_object_or_404(Notification, pk=pk, recipient=request.user)
    Notification.objects.filter(
        pk=notification.pk,
        recipient=request.user,
        is_read=False,
    ).update(is_read=True, read_at=timezone.now())
    return _safe_notification_redirect(request)


@login_required
@require_POST
def notification_mark_all_read_view(request):
    """
    Đánh dấu toàn bộ thông báo chưa đọc của request.user là đã đọc (POST + CSRF, idempotent).
    """
    updated = Notification.objects.filter(
        recipient=request.user,
        is_read=False,
    ).update(is_read=True, read_at=timezone.now())

    if updated > 0:
        messages.success(request, f'Đã đánh dấu {updated} thông báo là đã đọc.')
    else:
        messages.info(request, 'Tất cả thông báo của bạn đều đã được đọc trước đó.')
    return redirect('notifications:list')


@login_required
@require_POST
def notification_delete_view(request, pk):
    """
    Xóa 1 thông báo thuộc request.user (POST + CSRF).
    """
    notification = get_object_or_404(Notification, pk=pk, recipient=request.user)
    Notification.objects.filter(pk=notification.pk, recipient=request.user).delete()
    messages.info(request, 'Đã xóa thông báo.')
    return redirect('notifications:list')
