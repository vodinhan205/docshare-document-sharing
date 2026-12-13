from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from documents.models import Document
from notifications.services import notify_comment_visibility_changed
from .forms import CommentForm
from .models import Comment


def can_moderate_comments(user) -> bool:
    """Kiểm tra quyền kiểm duyệt bình luận dựa trên permission comments.can_moderate_comment."""
    return bool(
        user
        and user.is_authenticated
        and (user.is_superuser or user.has_perm('comments.can_moderate_comment'))
    )


def _is_document_commentable(doc: Document) -> bool:
    """Chỉ tài liệu Public + Approved mới cho phép bình luận công khai."""
    return doc.status == Document.Status.APPROVED and doc.visibility == Document.Visibility.PUBLIC


@login_required
@require_POST
def comment_create_view(request, slug):
    """
    Tạo bình luận mới cho tài liệu Public + Approved.
    - Yêu cầu đăng nhập, POST + CSRF.
    - Gán user = request.user, document = doc, is_visible = True phía server.
    """
    doc = get_object_or_404(Document, slug=slug)
    if not _is_document_commentable(doc):
        raise PermissionDenied('Chỉ có thể bình luận trên tài liệu công khai đã được phê duyệt.')

    form = CommentForm(request.POST)
    if form.is_valid():
        comment = form.save(commit=False)
        comment.user = request.user
        comment.document = doc
        comment.is_visible = True
        comment.save()
        messages.success(request, 'Đã gửi bình luận của bạn thành công.')
    else:
        for err in form.errors.get('content', []):
            messages.error(request, err)

    return redirect('documents:detail', slug=doc.slug)


@login_required
def comment_edit_view(request, pk):
    """
    Chỉnh sửa bình luận của chính tác giả.
    - GET: Hiển thị form chỉnh sửa (không thay đổi dữ liệu).
    - POST: Cập nhật nội dung sau khi kiểm tra ownership và tài liệu vẫn Public + Approved.
    """
    comment = get_object_or_404(Comment.objects.select_related('document', 'user'), pk=pk)
    if comment.user_id != request.user.id:
        raise PermissionDenied('Bạn chỉ có quyền chỉnh sửa bình luận của chính mình.')

    if not _is_document_commentable(comment.document):
        raise PermissionDenied('Không thể chỉnh sửa bình luận trên tài liệu không ở trạng thái công khai đã duyệt.')

    if request.method == 'POST':
        form = CommentForm(request.POST, instance=comment)
        if form.is_valid():
            form.save()
            messages.success(request, 'Đã cập nhật bình luận thành công.')
            return redirect('documents:detail', slug=comment.document.slug)
        messages.error(request, 'Không thể cập nhật bình luận. Vui lòng kiểm tra lại nội dung.')
    else:
        form = CommentForm(instance=comment)

    return render(request, 'comments/comment_form.html', {
        'form': form,
        'comment': comment,
        'document': comment.document,
    })


@login_required
def comment_delete_view(request, pk):
    """
    Xóa bình luận của chính tác giả.
    - GET: Hiển thị trang xác nhận xóa.
    - POST: Xóa bản ghi bình luận thuộc request.user.
    """
    comment = get_object_or_404(Comment.objects.select_related('document', 'user'), pk=pk)
    if comment.user_id != request.user.id:
        raise PermissionDenied('Bạn chỉ có quyền xóa bình luận của chính mình.')

    doc_slug = comment.document.slug
    is_public_doc = _is_document_commentable(comment.document)

    if request.method == 'POST':
        try:
            comment.delete()
        except ProtectedError:
            messages.error(
                request,
                'Không thể xóa bình luận vì đang có báo cáo vi phạm chưa được xử lý xong.'
            )
            return render(request, 'comments/comment_confirm_delete.html', {
                'comment': comment,
                'document': comment.document,
            }, status=409)
        messages.success(request, 'Đã xóa bình luận của bạn.')
        if is_public_doc:
            return redirect('documents:detail', slug=doc_slug)
        return redirect('documents:public_list')

    return render(request, 'comments/comment_confirm_delete.html', {
        'comment': comment,
        'document': comment.document,
    })


@login_required
@require_POST
def comment_hide_view(request, pk):
    """
    Ẩn mềm bình luận vi phạm (is_visible=False) dành cho người có quyền can_moderate_comment.
    """
    if not can_moderate_comments(request.user):
        raise PermissionDenied('Bạn không có quyền kiểm duyệt bình luận.')

    comment = get_object_or_404(Comment.objects.select_related('document'), pk=pk)
    old_visible = comment.is_visible
    if old_visible:
        with transaction.atomic():
            comment.is_visible = False
            comment.save(update_fields=['is_visible', 'updated_at'])
            notify_comment_visibility_changed(
                comment=comment,
                actor=request.user,
                old_visible=old_visible,
                new_visible=False,
            )
    messages.info(request, 'Đã ẩn bình luận khỏi chế độ xem công khai.')
    return redirect('documents:detail', slug=comment.document.slug)


@login_required
@require_POST
def comment_restore_view(request, pk):
    """
    Khôi phục hiển thị bình luận (is_visible=True) dành cho người có quyền can_moderate_comment.
    """
    if not can_moderate_comments(request.user):
        raise PermissionDenied('Bạn không có quyền kiểm duyệt bình luận.')

    comment = get_object_or_404(Comment.objects.select_related('document'), pk=pk)
    old_visible = comment.is_visible
    if not old_visible:
        with transaction.atomic():
            comment.is_visible = True
            comment.save(update_fields=['is_visible', 'updated_at'])
            notify_comment_visibility_changed(
                comment=comment,
                actor=request.user,
                old_visible=old_visible,
                new_visible=True,
            )
    messages.success(request, 'Đã khôi phục hiển thị bình luận.')
    return redirect('documents:detail', slug=comment.document.slug)
