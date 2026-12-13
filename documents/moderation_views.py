from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from notifications.services import notify_document_approved, notify_document_rejected

from .forms import DocumentRejectForm
from .models import Document
from .permissions import can_download_document, can_moderate_documents

ALLOWED_MODERATION_STATUS_FILTERS = {
    'pending': Document.Status.PENDING,
    'approved': Document.Status.APPROVED,
    'rejected': Document.Status.REJECTED,
    'all': None,
}


def _require_moderator(user):
    """Kiểm tra quyền kiểm duyệt tài liệu phía server (permission-based)."""
    if not can_moderate_documents(user):
        raise PermissionDenied('Bạn không có quyền kiểm duyệt tài liệu.')


@login_required
def moderation_list_view(request):
    """
    Hàng đợi kiểm duyệt tài liệu (mặc định hiển thị trạng thái Chờ duyệt - Pending).
    Chỉ người dùng có permission `documents.can_moderate_document` hoặc Superuser mới được truy cập.
    """
    _require_moderator(request.user)

    status_param = request.GET.get('status', 'pending').strip().lower()
    if status_param not in ALLOWED_MODERATION_STATUS_FILTERS:
        status_param = 'pending'

    qs = Document.objects.select_related('category', 'uploader', 'reviewed_by').order_by('-created_at')
    target_status = ALLOWED_MODERATION_STATUS_FILTERS[status_param]
    if target_status is not None:
        qs = qs.filter(status=target_status)

    paginator = Paginator(qs, 15)
    page_obj = paginator.get_page(request.GET.get('page'))

    return render(request, 'moderation/moderation_list.html', {
        'page_obj': page_obj,
        'documents': page_obj.object_list,
        'status_filter': status_param,
        'pending_count': Document.objects.filter(status=Document.Status.PENDING).count(),
    })


@login_required
def moderation_detail_view(request, slug):
    """
    Trang xem chi tiết tài liệu trong quy trình kiểm duyệt.
    """
    _require_moderator(request.user)
    doc = get_object_or_404(
        Document.objects.select_related('category', 'uploader', 'reviewed_by'),
        slug=slug
    )
    is_self_upload = (doc.uploader_id == request.user.id)
    can_download = can_download_document(request.user, doc)

    return render(request, 'moderation/moderation_detail.html', {
        'document': doc,
        'is_self_upload': is_self_upload,
        'can_download': can_download,
    })


@login_required
@require_POST
def moderation_approve_view(request, slug):
    """
    Phê duyệt tài liệu đang ở trạng thái Pending.
    - Yêu cầu POST + CSRF.
    - Chặn người tải lên tự phê duyệt tài liệu của chính mình.
    - Chỉ cho phép duyệt tài liệu đang ở trạng thái Pending.
    - Giữ nguyên visibility hiện tại (không tự đổi Private thành Public).
    """
    _require_moderator(request.user)
    doc = get_object_or_404(Document, slug=slug)

    if doc.uploader_id == request.user.id:
        raise PermissionDenied('Bạn không được phép tự phê duyệt tài liệu do chính mình tải lên.')

    if doc.status != Document.Status.PENDING:
        return HttpResponseBadRequest('Chỉ có thể phê duyệt tài liệu đang ở trạng thái Chờ duyệt.')

    with transaction.atomic():
        doc.status = Document.Status.APPROVED
        doc.rejection_reason = ''
        doc.reviewed_by = request.user
        doc.reviewed_at = timezone.now()
        doc.save(update_fields=['status', 'rejection_reason', 'reviewed_by', 'reviewed_at', 'updated_at'])
        notify_document_approved(document=doc, actor=request.user)

    messages.success(request, f'Đã phê duyệt tài liệu "{doc.title}" thành công.')
    return redirect('moderation:list')


@login_required
def moderation_reject_view(request, slug):
    """
    Từ chối tài liệu đang ở trạng thái Pending kèm lý do bắt buộc.
    - Chặn người tải lên tự từ chối tài liệu của chính mình dưới danh nghĩa kiểm duyệt.
    - Chỉ cho phép từ chối tài liệu đang ở trạng thái Pending.
    - Giữ nguyên bản ghi tài liệu và tệp trong PrivateDocumentStorage.
    """
    _require_moderator(request.user)
    doc = get_object_or_404(Document.objects.select_related('category', 'uploader'), slug=slug)

    if doc.uploader_id == request.user.id:
        raise PermissionDenied('Bạn không được phép tự từ chối tài liệu do chính mình tải lên.')

    if doc.status != Document.Status.PENDING:
        return HttpResponseBadRequest('Chỉ có thể từ chối tài liệu đang ở trạng thái Chờ duyệt.')

    if request.method == 'POST':
        form = DocumentRejectForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                doc.status = Document.Status.REJECTED
                doc.rejection_reason = form.cleaned_data['rejection_reason']
                doc.reviewed_by = request.user
                doc.reviewed_at = timezone.now()
                doc.save(update_fields=['status', 'rejection_reason', 'reviewed_by', 'reviewed_at', 'updated_at'])
                notify_document_rejected(
                    document=doc,
                    actor=request.user,
                    reason=doc.rejection_reason,
                )

            messages.info(request, f'Đã từ chối tài liệu "{doc.title}".')
            return redirect('moderation:list')
        messages.error(request, 'Vui lòng nhập lý do từ chối hợp lệ.')
    else:
        form = DocumentRejectForm()

    return render(request, 'moderation/moderation_reject.html', {
        'document': doc,
        'form': form,
    })
