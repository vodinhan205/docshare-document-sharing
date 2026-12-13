import os
from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible


@deconstructible
class PrivateDocumentStorage(FileSystemStorage):
    """
    Storage backend riêng tư cho tệp tài liệu người dùng.
    Lưu trữ vật lý tại settings.PRIVATE_MEDIA_ROOT (nằm ngoài MEDIA_ROOT),
    không có base_url công khai và chặn mọi nỗ lực tạo URL công khai trực tiếp.

    Lưu ý bảo mật:
    - Cơ chế này ngăn chặn truy cập trực tiếp qua Web Server / URL công khai.
    - Lưu trữ riêng tư trên đĩa không đồng nghĩa với mã hóa dữ liệu trên đĩa (encryption at rest).
    - Mọi yêu cầu tải xuống tài liệu phải đi qua Django protected download view có kiểm tra quyền server-side.
    """

    def __init__(self, location=None, base_url=None, *args, **kwargs):
        # Luôn ép base_url=None để không bao giờ sinh URL công khai
        super().__init__(location=location, base_url=None, *args, **kwargs)

    @property
    def base_location(self):
        return self._value_or_setting(self._location, settings.PRIVATE_MEDIA_ROOT)

    @property
    def location(self):
        return os.path.abspath(self.base_location)

    def url(self, name):
        """
        Chặn tuyệt đối việc sinh URL công khai từ FileField.file.url.
        """
        raise ValueError(
            'Tài liệu riêng tư không có URL công khai. '
            'Vui lòng truy cập thông qua view tải xuống được bảo vệ.'
        )


private_document_storage = PrivateDocumentStorage()
