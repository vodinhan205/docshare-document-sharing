from django.db.models import ProtectedError
from django.db.models.signals import pre_delete
from django.dispatch import receiver

from .models import Comment


@receiver(pre_delete, sender=Comment, dispatch_uid='protect_comment_with_open_reports')
def protect_comment_with_open_reports(sender, instance, **kwargs):
    """
    Chặn xóa Comment (bao gồm instance.delete(), QuerySet.delete(), Admin bulk delete và cascade)
    khi bình luận đang có Report Pending/Reviewing.
    """
    from documents.models import Report

    open_reports = list(
        Report.objects.filter(
            comment=instance,
            status__in=[Report.Status.PENDING, Report.Status.REVIEWING],
        )
    )
    if open_reports:
        raise ProtectedError(
            'Không thể xóa bình luận đang có báo cáo vi phạm chưa được xử lý (Chờ xử lý / Đang xem xét).',
            open_reports,
        )
