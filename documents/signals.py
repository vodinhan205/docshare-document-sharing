from django.db.models import ProtectedError, Q
from django.db.models.signals import pre_delete
from django.dispatch import receiver

from .models import Document, Report


@receiver(pre_delete, sender=Document, dispatch_uid='protect_document_with_open_reports')
def protect_document_with_open_reports(sender, instance, **kwargs):
    """
    Chặn xóa Document (bao gồm instance.delete(), QuerySet.delete(), Admin bulk delete và cascade)
    khi tài liệu hoặc bất kỳ bình luận nào thuộc tài liệu đang có Report Pending/Reviewing.
    """
    open_reports = list(
        Report.objects.filter(
            Q(document=instance) | Q(comment__document=instance),
            status__in=[Report.Status.PENDING, Report.Status.REVIEWING],
        )
    )
    if open_reports:
        raise ProtectedError(
            'Không thể xóa tài liệu đang có báo cáo vi phạm chưa được xử lý (Chờ xử lý / Đang xem xét).',
            open_reports,
        )
