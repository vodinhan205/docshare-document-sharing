from django.conf import settings
from django.db import models
from django.urls import reverse

from documents.models import Document


class Notification(models.Model):
    """
    Model lưu trữ thông báo cá nhân của người dùng liên quan đến quy trình kiểm duyệt
    tài liệu, báo cáo vi phạm và bình luận trong hệ thống DocShare.
    """

    class NotificationType(models.TextChoices):
        DOCUMENT_APPROVED = 'document_approved', 'Tài liệu được phê duyệt'
        DOCUMENT_REJECTED = 'document_rejected', 'Tài liệu bị từ chối'
        REPORT_REVIEWING = 'report_reviewing', 'Báo cáo đang được xem xét'
        REPORT_RESOLVED = 'report_resolved', 'Báo cáo đã được xử lý'
        REPORT_DISMISSED = 'report_dismissed', 'Báo cáo đã bị bỏ qua'
        COMMENT_HIDDEN = 'comment_hidden', 'Bình luận đã bị ẩn'
        COMMENT_RESTORED = 'comment_restored', 'Bình luận đã được khôi phục'

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifications',
        verbose_name='Người nhận',
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='triggered_notifications',
        verbose_name='Người thực hiện',
    )
    notification_type = models.CharField(
        'Loại thông báo',
        max_length=40,
        choices=NotificationType.choices,
    )
    title = models.CharField('Tiêu đề', max_length=200)
    message = models.TextField('Nội dung', max_length=1000)
    is_read = models.BooleanField('Đã đọc', default=False)
    created_at = models.DateTimeField('Thời điểm tạo', auto_now_add=True)
    read_at = models.DateTimeField('Thời điểm đọc', null=True, blank=True)
    related_document = models.ForeignKey(
        'documents.Document',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='notifications',
        verbose_name='Tài liệu liên quan',
    )
    related_report = models.ForeignKey(
        'documents.Report',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='notifications',
        verbose_name='Báo cáo liên quan',
    )

    class Meta:
        verbose_name = 'Thông báo'
        verbose_name_plural = 'Danh sách thông báo'
        ordering = ['-created_at', '-id']
        indexes = [
            models.Index(fields=['recipient', 'is_read'], name='notif_recip_read_idx'),
            models.Index(fields=['recipient', '-created_at'], name='notif_recip_created_idx'),
            models.Index(fields=['notification_type'], name='notif_type_idx'),
        ]

    def __str__(self):
        return f'[{self.get_notification_type_display()}] -> {self.recipient.username}: {self.title}'

    def get_target_url(self) -> str | None:
        """
        Tạo URL nội bộ đã được xác thực từ notification_type và đối tượng liên quan.
        Trả về None nếu đối tượng liên quan không còn tồn tại hoặc không khả dụng.
        """
        if self.notification_type in (
            self.NotificationType.DOCUMENT_APPROVED,
            self.NotificationType.DOCUMENT_REJECTED,
        ):
            if self.related_document_id and self.related_document:
                return reverse('documents:detail', kwargs={'slug': self.related_document.slug})
            return None

        if self.notification_type in (
            self.NotificationType.REPORT_REVIEWING,
            self.NotificationType.REPORT_RESOLVED,
            self.NotificationType.REPORT_DISMISSED,
        ):
            if self.related_report_id and self.related_report:
                return reverse('accounts:reports')
            return None

        if self.notification_type in (
            self.NotificationType.COMMENT_HIDDEN,
            self.NotificationType.COMMENT_RESTORED,
        ):
            if (
                self.related_document_id
                and self.related_document
                and self.related_document.status == Document.Status.APPROVED
                and self.related_document.visibility == Document.Visibility.PUBLIC
            ):
                return reverse('documents:detail', kwargs={'slug': self.related_document.slug})
            return None

        return None
