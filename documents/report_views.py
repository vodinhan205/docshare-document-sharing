from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from comments.models import Comment
from notifications.services import notify_report_status_changed
from .forms import ReportForm, ReportModerationForm
from .models import Document, Report
from .permissions import can_manage_reports

ALLOWED_REPORT_STATUS_FILTERS = {
    'pending': Report.Status.PENDING,
    'reviewing': Report.Status.REVIEWING,
    'resolved': Report.Status.RESOLVED,
    'dismissed': Report.Status.DISMISSED,
    'all': None,
}


def _require_report_manager(user):
    if not can_manage_reports(user):
        raise PermissionDenied('Bạn không có quyền quản lý báo cáo vi phạm.')


@login_required
def report_document_view(request, slug):
    """
    Gửi báo cáo vi phạm cho một tài liệu Public + Approved.
    - Chặn báo cáo tài liệu bị giới hạn hoặc tài liệu của chính mình.
    - Chặn báo cáo trùng lặp từ cùng người dùng cho cùng tài liệu.
    """
    doc = get_object_or_404(Document, slug=slug)
    if not (doc.status == Document.Status.APPROVED and doc.visibility == Document.Visibility.PUBLIC):
        raise PermissionDenied('Chỉ có thể báo cáo tài liệu công khai đã được phê duyệt.')

    if doc.uploader_id == request.user.id:
        raise PermissionDenied('Bạn không thể tự báo cáo tài liệu do chính mình tải lên.')

    if Report.objects.filter(reporter=request.user, document=doc).exists():
        messages.warning(request, 'Bạn đã gửi báo cáo cho tài liệu này trước đó.')
        return redirect('documents:detail', slug=doc.slug)

    if request.method == 'POST':
        report_instance = Report(reporter=request.user, document=doc, comment=None)
        form = ReportForm(request.POST, instance=report_instance)
        if form.is_valid():
            report = form.save(commit=False)
            report.reporter = request.user
            report.document = doc
            report.comment = None
            report.status = Report.Status.PENDING
            report.reviewed_by = None
            report.reviewed_at = None
            report.resolution_note = ''
            try:
                with transaction.atomic():
                    report.save()
                messages.success(request, 'Đã gửi báo cáo vi phạm thành công. Cảm ơn bạn đã đóng góp cho cộng đồng.')
                return redirect('documents:detail', slug=doc.slug)
            except IntegrityError:
                messages.warning(request, 'Bạn đã gửi báo cáo cho tài liệu này trước đó.')
                return redirect('documents:detail', slug=doc.slug)
        messages.error(request, 'Không thể gửi báo cáo. Vui lòng kiểm tra lại thông tin.')
    else:
        form = ReportForm()

    return render(request, 'documents/report_form.html', {
        'form': form,
        'target_type': 'document',
        'document': doc,
    })


@login_required
def report_comment_view(request, pk):
    """
    Gửi báo cáo vi phạm cho một bình luận đang hiển thị thuộc tài liệu Public + Approved.
    - Chặn báo cáo bình luận bị ẩn, bình luận thuộc tài liệu bị giới hạn hoặc bình luận của chính mình.
    - Chặn báo cáo trùng lặp.
    """
    comment = get_object_or_404(Comment.objects.select_related('document', 'user'), pk=pk)
    doc = comment.document
    if not (
        comment.is_visible
        and doc.status == Document.Status.APPROVED
        and doc.visibility == Document.Visibility.PUBLIC
    ):
        raise PermissionDenied('Không thể báo cáo bình luận không khả dụng công khai.')

    if comment.user_id == request.user.id:
        raise PermissionDenied('Bạn không thể tự báo cáo bình luận của chính mình.')

    if Report.objects.filter(reporter=request.user, comment=comment).exists():
        messages.warning(request, 'Bạn đã gửi báo cáo cho bình luận này trước đó.')
        return redirect('documents:detail', slug=doc.slug)

    if request.method == 'POST':
        report_instance = Report(reporter=request.user, document=None, comment=comment)
        form = ReportForm(request.POST, instance=report_instance)
        if form.is_valid():
            report = form.save(commit=False)
            report.reporter = request.user
            report.document = None
            report.comment = comment
            report.status = Report.Status.PENDING
            report.reviewed_by = None
            report.reviewed_at = None
            report.resolution_note = ''
            try:
                with transaction.atomic():
                    report.save()
                messages.success(request, 'Đã gửi báo cáo bình luận thành công.')
                return redirect('documents:detail', slug=doc.slug)
            except IntegrityError:
                messages.warning(request, 'Bạn đã gửi báo cáo cho bình luận này trước đó.')
                return redirect('documents:detail', slug=doc.slug)
        messages.error(request, 'Không thể gửi báo cáo. Vui lòng kiểm tra lại thông tin.')
    else:
        form = ReportForm()

    return render(request, 'documents/report_form.html', {
        'form': form,
        'target_type': 'comment',
        'comment': comment,
        'document': doc,
    })


@login_required
def report_moderation_list_view(request):
    """
    Hàng đợi quản lý báo cáo vi phạm dành cho Moderator / Administrator có quyền can_manage_report.
    """
    _require_report_manager(request.user)

    status_param = request.GET.get('status', 'pending').strip().lower()
    if status_param not in ALLOWED_REPORT_STATUS_FILTERS:
        status_param = 'pending'

    qs = (
        Report.objects.select_related('reporter', 'document', 'comment', 'comment__document', 'reviewed_by')
        .order_by('-created_at')
    )
    target_status = ALLOWED_REPORT_STATUS_FILTERS[status_param]
    if target_status is not None:
        qs = qs.filter(status=target_status)

    paginator = Paginator(qs, 15)
    page_obj = paginator.get_page(request.GET.get('page'))

    return render(request, 'reports/report_list.html', {
        'page_obj': page_obj,
        'reports': page_obj.object_list,
        'status_filter': status_param,
        'pending_count': Report.objects.filter(status=Report.Status.PENDING).count(),
    })


@login_required
def report_moderation_detail_view(request, pk):
    """
    Xem chi tiết một báo cáo vi phạm và form cập nhật trạng thái xử lý.
    """
    _require_report_manager(request.user)
    report = get_object_or_404(
        Report.objects.select_related('reporter', 'document', 'comment', 'comment__document', 'comment__user', 'reviewed_by'),
        pk=pk
    )
    is_self_report = (report.reporter_id == request.user.id)
    form = ReportModerationForm(instance=report) if (not is_self_report and not report.is_terminal) else None
    return render(request, 'reports/report_detail.html', {
        'report': report,
        'form': form,
        'is_self_report': is_self_report,
    })


@login_required
@require_POST
def report_moderation_update_view(request, pk):
    """
    Cập nhật trạng thái xử lý báo cáo (Pending -> Reviewing/Resolved/Dismissed; Reviewing -> Resolved/Dismissed).
    - Chặn xung đột lợi ích: người gửi báo cáo (reporter) không được tự xử lý báo cáo của chính mình.
    - Chặn xử lý lại các báo cáo đã kết thúc (Resolved / Dismissed).
    - Bắt buộc ghi chú xử lý khi chuyển sang Resolved hoặc Dismissed.
    - Ghi nhận reviewed_by và reviewed_at phía server; không tự động sửa/xóa nội dung bị báo cáo.
    """
    _require_report_manager(request.user)
    report = get_object_or_404(
        Report.objects.select_related('document', 'comment', 'comment__document'),
        pk=pk,
    )

    if report.reporter_id == request.user.id:
        raise PermissionDenied('Bạn không được phép tự xử lý báo cáo vi phạm do chính mình gửi.')

    if report.is_terminal:
        return HttpResponseBadRequest('Báo cáo này đã ở trạng thái kết thúc và không thể chuyển trạng thái lại.')

    old_status = report.status
    form = ReportModerationForm(request.POST, instance=report)
    if not form.is_valid():
        return HttpResponseBadRequest('Yêu cầu cập nhật trạng thái báo cáo không hợp lệ.')

    with transaction.atomic():
        updated = form.save(commit=False)
        updated.reviewed_by = request.user
        updated.reviewed_at = timezone.now()
        updated.save(update_fields=['status', 'resolution_note', 'reviewed_by', 'reviewed_at', 'updated_at'])
        notify_report_status_changed(
            report=updated,
            actor=request.user,
            old_status=old_status,
            new_status=updated.status,
        )
    messages.success(request, f'Đã cập nhật trạng thái báo cáo #{report.pk} thành "{updated.get_status_display()}".')

    return redirect('reports:detail', pk=report.pk)
