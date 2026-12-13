import uuid
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import ProtectedError, Q

from categories.models import Category
from .storage import private_document_storage
from .utils import (
    document_file_path,
    normalize_extension,
    sanitize_original_filename,
    vietnamese_slugify_text,
)
from .validators import get_verified_mime_type, validate_document_file


class Document(models.Model):
    """
    Model quản lý tài liệu học tập được chia sẻ trong hệ thống DocShare.
    Tệp vật lý được lưu trữ trong PrivateDocumentStorage (PRIVATE_MEDIA_ROOT)
    với tên tệp UUID4 32 ký tự hex để đảm bảo an toàn và chống lộ đường dẫn.
    """

    class Status(models.TextChoices):
        PENDING = 'pending', 'Chờ duyệt'
        APPROVED = 'approved', 'Đã duyệt'
        REJECTED = 'rejected', 'Từ chối'

    class Visibility(models.TextChoices):
        PUBLIC = 'public', 'Công khai'
        PRIVATE = 'private', 'Riêng tư'

    title = models.CharField('Tiêu đề', max_length=255)
    slug = models.SlugField('Slug', max_length=255, unique=True)
    description = models.TextField('Mô tả', blank=True)

    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name='documents',
        verbose_name='Danh mục'
    )
    uploader = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='documents',
        verbose_name='Người tải lên'
    )

    file = models.FileField(
        'Tệp tài liệu',
        upload_to=document_file_path,
        storage=private_document_storage,
        validators=[validate_document_file]
    )
    original_filename = models.CharField('Tên tệp gốc', max_length=255)
    file_size = models.BigIntegerField('Dung lượng (bytes)', default=0)
    file_extension = models.CharField('Phần mở rộng', max_length=20)
    mime_type = models.CharField('Loại MIME', max_length=100)

    status = models.CharField(
        'Trạng thái kiểm duyệt',
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING
    )
    rejection_reason = models.TextField('Lý do từ chối', blank=True)
    visibility = models.CharField(
        'Chế độ hiển thị',
        max_length=20,
        choices=Visibility.choices,
        default=Visibility.PUBLIC
    )

    views_count = models.PositiveIntegerField('Lượt xem', default=0)
    downloads_count = models.PositiveIntegerField('Lượt tải', default=0)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviewed_documents',
        verbose_name='Người kiểm duyệt'
    )
    reviewed_at = models.DateTimeField('Thời điểm kiểm duyệt', null=True, blank=True)
    created_at = models.DateTimeField('Ngày tải lên', auto_now_add=True)
    updated_at = models.DateTimeField('Ngày cập nhật', auto_now=True)

    class Meta:
        verbose_name = 'Tài liệu'
        verbose_name_plural = 'Danh sách tài liệu'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', 'visibility', '-created_at'], name='doc_status_vis_created_idx'),
            models.Index(fields=['category', 'status', 'visibility'], name='doc_cat_status_vis_idx'),
            models.Index(fields=['uploader', '-created_at'], name='doc_uploader_created_idx'),
            models.Index(fields=['-created_at'], name='doc_created_at_idx'),
        ]
        constraints = [
            models.UniqueConstraint(fields=['slug'], name='unique_document_slug'),
        ]
        permissions = [
            ('can_view_restricted_document', 'Có thể xem tài liệu bị giới hạn (Private/Pending/Rejected)'),
            ('can_moderate_document', 'Có thể kiểm duyệt tài liệu (Phê duyệt/Từ chối)'),
            ('can_download_restricted_document', 'Có thể tải tài liệu bị giới hạn (Private/Pending/Rejected)'),
        ]

    def __str__(self):
        return self.title

    def clean(self):
        super().clean()
        if self.status not in self.Status.values:
            raise ValidationError({'status': 'Trạng thái kiểm duyệt không hợp lệ.'})
        if self.visibility not in self.Visibility.values:
            raise ValidationError({'visibility': 'Chế độ hiển thị không hợp lệ.'})
        if self.original_filename:
            self.original_filename = sanitize_original_filename(self.original_filename)

    def _generate_unique_slug(self) -> str:
        base_slug = vietnamese_slugify_text(self.title) or f'document-{uuid.uuid4().hex[:8]}'
        slug = base_slug[:240]
        counter = 1
        while Document.objects.filter(slug=slug).exclude(pk=self.pk).exists():
            suffix = f'-{counter}'
            slug = f'{base_slug[:255 - len(suffix)]}{suffix}'
            counter += 1
        return slug

    def save(self, *args, **kwargs):
        if self.title:
            self.title = ' '.join(self.title.split())

        if not self.slug:
            self.slug = self._generate_unique_slug()

        if self.original_filename:
            self.original_filename = sanitize_original_filename(self.original_filename)
        elif self.file:
            self.original_filename = sanitize_original_filename(self.file.name)

        if self.file:
            if not self.file_extension:
                self.file_extension = normalize_extension(self.original_filename or self.file.name)
            if not self.mime_type and self.file_extension:
                self.mime_type = get_verified_mime_type(self.file_extension)
            if not self.file_size:
                try:
                    self.file_size = self.file.size
                except Exception:
                    pass

        super().save(*args, **kwargs)

    def has_open_reports(self) -> bool:
        """Kiểm tra tài liệu (hoặc bình luận thuộc tài liệu) có báo cáo Pending/Reviewing hay không."""
        return Report.objects.filter(
            Q(document=self) | Q(comment__document=self),
            status__in=[Report.Status.PENDING, Report.Status.REVIEWING],
        ).exists()

    def delete(self, *args, **kwargs):
        open_reports = list(
            Report.objects.filter(
                Q(document=self) | Q(comment__document=self),
                status__in=[Report.Status.PENDING, Report.Status.REVIEWING],
            )
        )
        if open_reports:
            raise ProtectedError(
                'Không thể xóa tài liệu đang có báo cáo vi phạm chưa được xử lý (Chờ xử lý / Đang xem xét).',
                open_reports,
            )
        return super().delete(*args, **kwargs)


class Download(models.Model):
    """
    Ghi nhận nhật ký lượt tải tài liệu thành công từ Protected Download View.
    Trường `user` cho phép NULL khi Khách vãng lai (Guest) tải tài liệu Public + Approved.
    Không lưu thông tin cá nhân không cần thiết như địa chỉ IP hay trình duyệt.
    """
    document = models.ForeignKey(
        Document,
        on_delete=models.CASCADE,
        related_name='downloads',
        verbose_name='Tài liệu'
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='document_downloads',
        verbose_name='Người tải'
    )
    downloaded_at = models.DateTimeField('Thời điểm tải', auto_now_add=True)

    class Meta:
        verbose_name = 'Lượt tải xuống'
        verbose_name_plural = 'Lịch sử tải xuống'
        ordering = ['-downloaded_at']
        indexes = [
            models.Index(fields=['document', '-downloaded_at'], name='dl_doc_at_idx'),
            models.Index(fields=['user', '-downloaded_at'], name='dl_user_at_idx'),
            models.Index(fields=['-downloaded_at'], name='dl_downloaded_at_idx'),
        ]

    def __str__(self):
        actor = self.user.username if self.user else 'Guest'
        return f'{actor} -> {self.document.title}'


class Favorite(models.Model):
    """
    Lưu trữ danh sách tài liệu yêu thích của người dùng đã đăng nhập.
    Mỗi người dùng chỉ có thể đánh dấu yêu thích một tài liệu tối đa 1 lần (UniqueConstraint).
    """
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='favorites',
        verbose_name='Người dùng'
    )
    document = models.ForeignKey(
        Document,
        on_delete=models.CASCADE,
        related_name='favorited_by',
        verbose_name='Tài liệu'
    )
    created_at = models.DateTimeField('Thời điểm yêu thích', auto_now_add=True)

    class Meta:
        verbose_name = 'Tài liệu yêu thích'
        verbose_name_plural = 'Danh sách tài liệu yêu thích'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', '-created_at'], name='fav_user_created_idx'),
        ]
        constraints = [
            models.UniqueConstraint(fields=['user', 'document'], name='unique_user_favorite'),
        ]

    def __str__(self):
        return f'{self.user.username} - {self.document.title}'


class Rating(models.Model):
    """
    Đánh giá chất lượng tài liệu theo thang điểm 1-5 sao.
    Mỗi người dùng chỉ có tối đa 1 đánh giá hiện hành cho mỗi tài liệu (UniqueConstraint).
    Lưu ý: Đánh giá phản ánh ý kiến người dùng về tài liệu lưu trữ trong hệ thống,
    không phải là sự thẩm định học thuật hay xác nhận chính thức tính chính xác.
    """
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='ratings',
        verbose_name='Người đánh giá'
    )
    document = models.ForeignKey(
        Document,
        on_delete=models.CASCADE,
        related_name='ratings',
        verbose_name='Tài liệu'
    )
    score = models.PositiveSmallIntegerField(
        'Điểm đánh giá (1-5)',
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    created_at = models.DateTimeField('Ngày đánh giá', auto_now_add=True)
    updated_at = models.DateTimeField('Ngày cập nhật', auto_now=True)

    class Meta:
        verbose_name = 'Đánh giá tài liệu'
        verbose_name_plural = 'Danh sách đánh giá tài liệu'
        ordering = ['-updated_at']
        indexes = [
            models.Index(fields=['document', 'score'], name='rating_doc_score_idx'),
            models.Index(fields=['user', '-created_at'], name='rating_user_created_idx'),
        ]
        constraints = [
            models.UniqueConstraint(fields=['user', 'document'], name='unique_user_document_rating'),
            models.CheckConstraint(condition=Q(score__gte=1, score__lte=5), name='rating_score_range_1_5'),
        ]

    def __str__(self):
        return f'{self.user.username} -> {self.document.title} ({self.score}/5)'


def cascade_without_nulling(collector, field, sub_objs, using):
    """
    Cascade delete cho các FK nullable có CheckConstraint XOR (Report.document / Report.comment).
    Thu thập đối tượng con với nullable=False để Django xóa Report trước khi xóa Document/Comment
    thay vì chạy UPDATE SET fk=NULL tạm thời gây vi phạm CheckConstraint trên MySQL 8.4.
    """
    collector.collect(
        sub_objs,
        source=field.remote_field.model,
        source_attr=field.name,
        nullable=False,
        fail_on_restricted=False,
    )


class Report(models.Model):
    """
    Báo cáo vi phạm đối với Tài liệu (Document) hoặc Bình luận (Comment).
    Ràng buộc toàn vẹn mục tiêu: mỗi báo cáo phải gắn với ĐÚNG MỘT đối tượng (Document hoặc Comment).
    """

    class Reason(models.TextChoices):
        SPAM = 'spam', 'Spam / Quảng cáo'
        INAPPROPRIATE_CONTENT = 'inappropriate_content', 'Nội dung không phù hợp'
        COPYRIGHT_VIOLATION = 'copyright_violation', 'Vi phạm bản quyền'
        SUSPICIOUS_FILE = 'suspicious_file', 'Tệp nghi ngờ lỗi / không an toàn'
        MISINFORMATION = 'misinformation', 'Thông tin sai lệch'
        OTHER = 'other', 'Lý do khác'

    class Status(models.TextChoices):
        PENDING = 'pending', 'Chờ xử lý'
        REVIEWING = 'reviewing', 'Đang xem xét'
        RESOLVED = 'resolved', 'Đã xử lý'
        DISMISSED = 'dismissed', 'Bỏ qua'

    ALLOWED_STATUS_TRANSITIONS = {
        Status.PENDING: frozenset({Status.REVIEWING, Status.RESOLVED, Status.DISMISSED}),
        Status.REVIEWING: frozenset({Status.RESOLVED, Status.DISMISSED}),
        Status.RESOLVED: frozenset(),
        Status.DISMISSED: frozenset(),
    }

    @property
    def is_terminal(self) -> bool:
        return self.status in (self.Status.RESOLVED, self.Status.DISMISSED)

    def can_transition_to(self, new_status: str) -> bool:
        return new_status in self.ALLOWED_STATUS_TRANSITIONS.get(self.status, frozenset())

    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='submitted_reports',
        verbose_name='Người báo cáo'
    )
    document = models.ForeignKey(
        Document,
        on_delete=cascade_without_nulling,
        null=True,
        blank=True,
        related_name='reports',
        verbose_name='Tài liệu bị báo cáo'
    )
    comment = models.ForeignKey(
        'comments.Comment',
        on_delete=cascade_without_nulling,
        null=True,
        blank=True,
        related_name='reports',
        verbose_name='Bình luận bị báo cáo'
    )
    reason = models.CharField('Lý do báo cáo', max_length=50, choices=Reason.choices)
    description = models.TextField('Mô tả chi tiết', blank=True, max_length=1000)
    status = models.CharField(
        'Trạng thái xử lý',
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviewed_reports',
        verbose_name='Người xử lý'
    )
    reviewed_at = models.DateTimeField('Thời điểm xử lý', null=True, blank=True)
    resolution_note = models.TextField('Ghi chú xử lý', blank=True, max_length=1000)
    created_at = models.DateTimeField('Ngày gửi báo cáo', auto_now_add=True)
    updated_at = models.DateTimeField('Ngày cập nhật', auto_now=True)

    class Meta:
        verbose_name = 'Báo cáo vi phạm'
        verbose_name_plural = 'Danh sách báo cáo vi phạm'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', '-created_at'], name='rep_status_created_idx'),
            models.Index(fields=['reporter', '-created_at'], name='rep_reporter_created_idx'),
            models.Index(fields=['document'], name='rep_document_idx'),
            models.Index(fields=['comment'], name='rep_comment_idx'),
        ]
        constraints = [
            models.CheckConstraint(
                condition=(
                    (Q(document__isnull=False) & Q(comment__isnull=True))
                    | (Q(document__isnull=True) & Q(comment__isnull=False))
                ),
                name='report_exactly_one_target',
            ),
            models.UniqueConstraint(fields=['reporter', 'document'], name='unique_reporter_document_report'),
            models.UniqueConstraint(fields=['reporter', 'comment'], name='unique_reporter_comment_report'),
        ]
        permissions = [
            ('can_manage_report', 'Có thể xem và xử lý báo cáo vi phạm'),
        ]

    def clean(self):
        super().clean()
        has_doc = self.document_id is not None
        has_cmt = self.comment_id is not None
        if has_doc == has_cmt:
            raise ValidationError('Báo cáo phải gắn với đúng một đối tượng: Tài liệu hoặc Bình luận.')

    @property
    def target_type(self) -> str:
        return 'document' if self.document_id else 'comment'

    def __str__(self):
        target = self.document.title if self.document_id else f'Bình luận #{self.comment_id}'
        return f'Báo cáo #{self.pk} ({self.get_reason_display()}) - {target}'



