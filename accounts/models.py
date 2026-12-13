from django.contrib.auth.models import AbstractUser
from django.db import models


class CustomUser(AbstractUser):
    """
    Custom User Model kế thừa AbstractUser của Django.
    Bổ sung các trường thông tin theo yêu cầu nghiệp vụ:
    - email: Bắt buộc và là duy nhất trong toàn hệ thống.
    - full_name: Họ và tên đầy đủ của người dùng.
    - avatar: Ảnh đại diện người dùng tải lên.
    - bio: Giới thiệu ngắn về bản thân.
    """
    email = models.EmailField('Địa chỉ email', unique=True, blank=False)
    full_name = models.CharField('Họ và tên', max_length=150, blank=True)
    avatar = models.ImageField('Ảnh đại diện', upload_to='avatars/%Y/%m/', null=True, blank=True)
    bio = models.TextField('Tiểu sử / Giới thiệu', blank=True)

    class Meta:
        verbose_name = 'Người dùng'
        verbose_name_plural = 'Danh sách người dùng'
        ordering = ['-date_joined']

    def __str__(self):
        return self.username

    def get_display_name(self):
        """Trả về họ tên đầy đủ nếu có, ngược lại trả về username."""
        return self.full_name.strip() if self.full_name else self.username
