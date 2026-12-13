import os
import re
import unicodedata
import uuid
from django.core.exceptions import ValidationError
from django.utils import timezone

ALLOWED_DOCUMENT_EXTENSIONS = frozenset({
    '.pdf',
    '.doc',
    '.docx',
    '.xls',
    '.xlsx',
    '.ppt',
    '.pptx',
    '.txt',
    '.zip',
    '.rar',
})


def vietnamese_slugify_text(value: str) -> str:
    """Chuyển đổi chuỗi tiếng Việt thành dạng không dấu phục vụ tạo slug."""
    value = value.replace('đ', 'd').replace('Đ', 'D')
    value = unicodedata.normalize('NFKD', value).encode('ascii', 'ignore').decode('ascii')
    from django.utils.text import slugify
    return slugify(value)


def normalize_extension(filename: str) -> str:
    """Trích xuất và chuẩn hóa phần mở rộng tệp về chữ thường."""
    if not filename:
        return ''
    _, ext = os.path.splitext(filename.strip())
    return ext.lower()


def sanitize_original_filename(filename: str, max_length: int = 255) -> str:
    """
    Làm sạch tên tệp gốc từ người dùng để lưu làm metadata hiển thị / Content-Disposition.
    - Loại bỏ toàn bộ thành phần thư mục (Unix '/' và Windows '\\').
    - Loại bỏ ký tự điều khiển (CR, LF, null byte, ASCII control chars) chống header injection.
    - Ngăn chặn path traversal ('..').
    - Giới hạn độ dài tối đa, giữ nguyên phần mở rộng hợp lệ.
    """
    if not filename:
        return 'document'

    # Tách lấy basename bất kể dấu phân cách '/' hay '\'
    clean_name = filename.replace('\\', '/').split('/')[-1]

    # Loại bỏ các ký tự điều khiển ASCII (0x00-0x1F, 0x7F) bao gồm \r, \n, \0
    clean_name = re.sub(r'[\x00-\x1f\x7f]', '', clean_name).strip()

    # Loại bỏ chuỗi path traversal và ký tự nguy hiểm trên hệ thống tệp
    clean_name = clean_name.replace('..', '')
    clean_name = re.sub(r'[<>:"/|?*]', '_', clean_name)

    # Tránh tên tệp chỉ gồm dấu chấm hoặc khoảng trắng
    clean_name = clean_name.strip('. ')
    if not clean_name:
        return 'document'

    if len(clean_name) > max_length:
        base, ext = os.path.splitext(clean_name)
        allowed_base_len = max(1, max_length - len(ext))
        clean_name = f'{base[:allowed_base_len]}{ext}'

    return clean_name


def document_file_path(instance, filename: str) -> str:
    """
    Sinh đường dẫn lưu trữ vật lý an toàn trong PRIVATE_MEDIA_ROOT:
    documents/YYYY/MM/<UUID4_HEX>.<extension>
    Tuyệt đối không dùng tên tệp do người dùng cung cấp làm đường dẫn vật lý.
    """
    ext = normalize_extension(filename)
    if ext not in ALLOWED_DOCUMENT_EXTENSIONS:
        raise ValidationError(
            f'Phần mở rộng tệp "{ext or "(trống)"}" không được hệ thống hỗ trợ.'
        )

    now = timezone.now()
    unique_name = f'{uuid.uuid4().hex}{ext}'
    return f'documents/{now:%Y}/{now:%m}/{unique_name}'
