from django.conf import settings
from django.db import models
from django.db.models import ProtectedError

from documents.models import Document


class Comment(models.Model):
    """
    Model quản lý bình luận thảo luận dưới tài liệu.
    - Bình luận chỉ được tạo và hiển thị công khai trên các tài liệu Public + Approved.
    - Hỗ trợ ẩn/khôi phục mềm thông qua `is_visible` (không xóa vật lý khi kiểm duyệt).
    """
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='comments',
        verbose_name='Người bình luận'
    )
    document = models.ForeignKey(
        Document,
        on_delete=models.CASCADE,
        related_name='comments',
        verbose_name='Tài liệu'
    )
    content = models.TextField('Nội dung bình luận', max_length=2000)
    is_visible = models.BooleanField('Hiển thị', default=True)
    created_at = models.DateTimeField('Ngày bình luận', auto_now_add=True)
    updated_at = models.DateTimeField('Ngày cập nhật', auto_now=True)

    class Meta:
        verbose_name = 'Bình luận'
        verbose_name_plural = 'Danh sách bình luận'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['document', '-created_at'], name='cmt_doc_created_idx'),
            models.Index(fields=['user', '-created_at'], name='cmt_user_created_idx'),
            models.Index(fields=['document', 'is_visible', '-created_at'], name='cmt_doc_vis_created_idx'),
        ]
        permissions = [
            ('can_moderate_comment', 'Có thể ẩn/khôi phục bình luận vi phạm'),
        ]

    def __str__(self):
        preview = self.content[:40].replace('\n', ' ')
        return f'{self.user.username}: {preview}'

    def delete(self, *args, **kwargs):
        from documents.models import Report

        open_reports = list(
            Report.objects.filter(
                comment=self,
                status__in=[Report.Status.PENDING, Report.Status.REVIEWING],
            )
        )
        if open_reports:
            raise ProtectedError(
                'Không thể xóa bình luận đang có báo cáo vi phạm chưa được xử lý (Chờ xử lý / Đang xem xét).',
                open_reports,
            )
        return super().delete(*args, **kwargs)
