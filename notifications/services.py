from django.db import transaction

from documents.models import Report
from .models import Notification


def schedule_notification(
    *,
    recipient_id: int | None,
    actor_id: int | None,
    notification_type: str,
    title: str,
    message: str,
    related_document_id: int | None = None,
    related_report_id: int | None = None,
) -> None:
    """
    Đăng ký tạo thông báo sau khi transaction nghiệp vụ chính commit thành công (transaction.on_commit).
    - Không tạo thông báo nếu thiếu người nhận hoặc actor tự thực hiện trên đối tượng của chính mình.
    - Tự động giới hạn độ dài title/message để an toàn lưu trữ; Django template tự autoescape khi hiển thị.
    """
    if not recipient_id:
        return
    if actor_id is not None and actor_id == recipient_id:
        return

    safe_title = ' '.join((title or '').split())[:200]
    safe_message = (message or '').strip()[:1000]

    def _create_notification():
        Notification.objects.create(
            recipient_id=recipient_id,
            actor_id=actor_id,
            notification_type=notification_type,
            title=safe_title,
            message=safe_message,
            related_document_id=related_document_id,
            related_report_id=related_report_id,
        )

    transaction.on_commit(_create_notification)


def notify_document_approved(*, document, actor) -> None:
    """Thông báo cho người tải lên khi tài liệu được phê duyệt."""
    actor_id = getattr(actor, 'id', None)
    schedule_notification(
        recipient_id=document.uploader_id,
        actor_id=actor_id,
        notification_type=Notification.NotificationType.DOCUMENT_APPROVED,
        title='Tài liệu của bạn đã được phê duyệt',
        message=f'Tài liệu "{document.title}" đã được kiểm duyệt và phê duyệt thành công.',
        related_document_id=document.pk,
    )


def notify_document_rejected(*, document, actor, reason: str = '') -> None:
    """Thông báo cho người tải lên khi tài liệu bị từ chối kèm lý do an toàn."""
    actor_id = getattr(actor, 'id', None)
    clean_reason = (reason or document.rejection_reason or '').strip()[:500]
    msg = f'Tài liệu "{document.title}" chưa được phê duyệt.'
    if clean_reason:
        msg = f'{msg} Lý do: {clean_reason}'

    schedule_notification(
        recipient_id=document.uploader_id,
        actor_id=actor_id,
        notification_type=Notification.NotificationType.DOCUMENT_REJECTED,
        title='Tài liệu của bạn bị từ chối',
        message=msg,
        related_document_id=document.pk,
    )


def notify_report_status_changed(*, report, actor, old_status: str, new_status: str) -> None:
    """
    Thông báo cho người gửi báo cáo khi trạng thái báo cáo chuyển sang Reviewing/Resolved/Dismissed.
    Không tạo thông báo trùng lặp nếu trạng thái không thay đổi.
    """
    if old_status == new_status:
        return

    status_to_type = {
        Report.Status.REVIEWING: (
            Notification.NotificationType.REPORT_REVIEWING,
            f'Báo cáo #{report.pk} đang được xem xét',
            'đang được kiểm duyệt viên xem xét.',
        ),
        Report.Status.RESOLVED: (
            Notification.NotificationType.REPORT_RESOLVED,
            f'Báo cáo #{report.pk} đã được xử lý',
            'đã được xử lý xong.',
        ),
        Report.Status.DISMISSED: (
            Notification.NotificationType.REPORT_DISMISSED,
            f'Báo cáo #{report.pk} đã được đóng (Bỏ qua)',
            'đã được kiểm duyệt viên xem xét và đóng với kết quả bỏ qua.',
        ),
    }

    mapping = status_to_type.get(new_status)
    if not mapping:
        return

    notif_type, title, status_phrase = mapping
    if report.document_id and report.document:
        target_label = f'tài liệu "{report.document.title}"'
        related_doc_id = report.document_id
    else:
        target_label = 'bình luận bạn đã báo cáo'
        related_doc_id = report.comment.document_id if report.comment_id and report.comment else None

    msg = f'Báo cáo #{report.pk} của bạn đối với {target_label} {status_phrase}'
    note = (report.resolution_note or '').strip()[:400]
    if new_status in (Report.Status.RESOLVED, Report.Status.DISMISSED) and note:
        msg = f'{msg} Ghi chú: {note}'

    actor_id = getattr(actor, 'id', None)
    schedule_notification(
        recipient_id=report.reporter_id,
        actor_id=actor_id,
        notification_type=notif_type,
        title=title,
        message=msg,
        related_document_id=related_doc_id,
        related_report_id=report.pk,
    )


def notify_comment_visibility_changed(*, comment, actor, old_visible: bool, new_visible: bool) -> None:
    """
    Thông báo cho tác giả bình luận khi bình luận bị ẩn hoặc được khôi phục bởi kiểm duyệt viên.
    Không gửi thông báo trùng lặp nếu trạng thái hiển thị không đổi.
    """
    if bool(old_visible) == bool(new_visible):
        return

    doc_title = comment.document.title if comment.document_id and comment.document else 'tài liệu'
    actor_id = getattr(actor, 'id', None)

    if not new_visible:
        schedule_notification(
            recipient_id=comment.user_id,
            actor_id=actor_id,
            notification_type=Notification.NotificationType.COMMENT_HIDDEN,
            title='Bình luận của bạn đã bị ẩn',
            message=f'Một bình luận của bạn trên tài liệu "{doc_title}" đã bị ẩn bởi kiểm duyệt viên.',
            related_document_id=comment.document_id,
        )
    else:
        schedule_notification(
            recipient_id=comment.user_id,
            actor_id=actor_id,
            notification_type=Notification.NotificationType.COMMENT_RESTORED,
            title='Bình luận của bạn đã được khôi phục',
            message=f'Bình luận của bạn trên tài liệu "{doc_title}" đã được khôi phục hiển thị trở lại.',
            related_document_id=comment.document_id,
        )
