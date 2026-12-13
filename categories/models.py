import unicodedata
import uuid
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.text import slugify


def vietnamese_slugify(value: str) -> str:
    """
    Chuyển đổi chuỗi tiếng Việt có dấu thành slug ASCII chuẩn URL.
    Xử lý riêng ký tự 'đ'/'Đ' trước khi chuẩn hóa Unicode NFKD.
    """
    value = value.replace('đ', 'd').replace('Đ', 'D')
    value = unicodedata.normalize('NFKD', value).encode('ascii', 'ignore').decode('ascii')
    return slugify(value)


class Category(models.Model):
    """
    Model quản lý danh mục phân loại tài liệu trong hệ thống DocShare.
    """
    name = models.CharField('Tên danh mục', max_length=100, unique=True)
    slug = models.SlugField('Slug', max_length=120, unique=True)
    description = models.TextField('Mô tả', blank=True)
    icon = models.CharField(
        'Biểu tượng (Bootstrap Icon)',
        max_length=50,
        default='bi-folder',
        blank=True,
        help_text='Tên lớp Bootstrap Icon, ví dụ: bi-folder, bi-book, bi-code-square'
    )
    is_active = models.BooleanField('Đang hoạt động', default=True)
    created_at = models.DateTimeField('Ngày tạo', auto_now_add=True)
    updated_at = models.DateTimeField('Ngày cập nhật', auto_now=True)

    class Meta:
        verbose_name = 'Danh mục'
        verbose_name_plural = 'Danh sách danh mục'
        ordering = ['name']
        indexes = [
            models.Index(fields=['slug', 'is_active'], name='cat_slug_active_idx'),
            models.Index(fields=['is_active', 'name'], name='cat_active_name_idx'),
        ]

    def __str__(self):
        return self.name

    def clean(self):
        super().clean()
        if self.name:
            # Chuẩn hóa khoảng trắng thừa trong tên danh mục
            self.name = ' '.join(self.name.split())

        if not self.name:
            raise ValidationError({'name': 'Tên danh mục không được để trống.'})

        # Kiểm tra trùng tên danh mục không phân biệt hoa/thường
        qs = Category.objects.filter(name__iexact=self.name)
        if self.pk:
            qs = qs.exclude(pk=self.pk)
        if qs.exists():
            raise ValidationError({'name': 'Tên danh mục này đã tồn tại trong hệ thống.'})

    def _generate_unique_slug(self) -> str:
        base_slug = vietnamese_slugify(self.name) or f'category-{uuid.uuid4().hex[:8]}'
        slug = base_slug[:110]
        counter = 1
        while Category.objects.filter(slug=slug).exclude(pk=self.pk).exists():
            suffix = f'-{counter}'
            slug = f'{base_slug[:120 - len(suffix)]}{suffix}'
            counter += 1
        return slug

    def save(self, *args, **kwargs):
        if self.name:
            self.name = ' '.join(self.name.split())
        if not self.slug:
            self.slug = self._generate_unique_slug()
        super().save(*args, **kwargs)
