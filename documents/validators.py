import codecs
import zipfile
from django.core.exceptions import ValidationError

from .utils import ALLOWED_DOCUMENT_EXTENSIONS, normalize_extension

# Giới hạn dung lượng tối đa: 25 MB
MAX_DOCUMENT_SIZE = 25 * 1024 * 1024

# Danh sách phần mở rộng thực thi / script bị cấm tuyệt đối
FORBIDDEN_EXECUTABLE_EXTENSIONS = frozenset({
    '.exe', '.bat', '.cmd', '.sh', '.php', '.py', '.js', '.vbs',
    '.msi', '.dll', '.ps1', '.scr', '.jar', '.com', '.pif', '.hta',
})

# Chữ ký nhị phân (Magic Bytes) của các tệp thực thi cần chặn
EXECUTABLE_SIGNATURES = (
    b'MZ',              # Windows PE / DOS executable (.exe, .dll, .scr)
    b'\x7fELF',         # Linux ELF executable
    b'\xfe\xed\xfa\xce',  # Mach-O 32-bit
    b'\xfe\xed\xfa\xcf',  # Mach-O 64-bit
    b'\xca\xfe\xba\xbe',  # Mach-O Universal / Java class
)

# Chữ ký tài liệu chuẩn
PDF_SIGNATURE = b'%PDF-'
OLE2_SIGNATURE = b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'  # .doc, .xls, .ppt
ZIP_SIGNATURE = b'PK\x03\x04'
ZIP_EMPTY_SIGNATURE = b'PK\x05\x06'
RAR_SIGNATURE_PREFIX = b'Rar!\x1a\x07'  # Hỗ trợ cả RAR4 (0x00) và RAR5 (0x01 0x00)

# Ánh xạ phần mở rộng -> thành viên bắt buộc bên trong gói OOXML
OOXML_REQUIRED_MEMBERS = {
    '.docx': ('[Content_Types].xml', 'word/document.xml'),
    '.xlsx': ('[Content_Types].xml', 'xl/workbook.xml'),
    '.pptx': ('[Content_Types].xml', 'ppt/presentation.xml'),
}

# Ánh xạ phần mở rộng đã xác thực -> MIME type chuẩn
VERIFIED_MIME_TYPES = {
    '.pdf': 'application/pdf',
    '.doc': 'application/msword',
    '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    '.xls': 'application/vnd.ms-excel',
    '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    '.ppt': 'application/vnd.ms-powerpoint',
    '.pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
    '.txt': 'text/plain',
    '.zip': 'application/zip',
    '.rar': 'application/vnd.rar',
}


def _read_header_bytes(file_obj, num_bytes: int = 512) -> bytes:
    """Đọc tối đa num_bytes đầu tiên từ stream và đưa con trỏ về vị trí ban đầu."""
    current_pos = file_obj.tell() if hasattr(file_obj, 'tell') else 0
    file_obj.seek(0)
    header = file_obj.read(num_bytes)
    file_obj.seek(current_pos)
    return header


def _has_executable_signature(header: bytes) -> bool:
    """Kiểm tra xem phần đầu tệp có mang chữ ký của tệp thực thi hay không."""
    return any(header.startswith(sig) for sig in EXECUTABLE_SIGNATURES)


def _validate_ooxml_archive(file_obj, ext: str):
    """
    Kiểm tra cấu trúc ZIP và các thành phần nội bộ bắt buộc của DOCX/XLSX/PPTX.
    Không giải nén bất kỳ tệp nào ra đĩa.
    """
    required_members = OOXML_REQUIRED_MEMBERS[ext]
    try:
        file_obj.seek(0)
        with zipfile.ZipFile(file_obj, 'r') as zf:
            members = set(zf.namelist())
            for req in required_members:
                if req not in members:
                    raise ValidationError(
                        f'Cấu trúc tệp {ext.upper()} không hợp lệ hoặc bị giả mạo định dạng.'
                    )
    except zipfile.BadZipFile:
        raise ValidationError(
            f'Tệp {ext.upper()} bị hỏng hoặc không đúng định dạng OpenXML hợp lệ.'
        )
    finally:
        file_obj.seek(0)


def _validate_zip_archive(file_obj):
    """Kiểm tra tính hợp lệ của tệp ZIP mà không giải nén."""
    try:
        file_obj.seek(0)
        with zipfile.ZipFile(file_obj, 'r') as zf:
            # Đọc danh sách thành viên trong central directory để xác nhận cấu trúc ZIP hợp lệ
            zf.namelist()
    except zipfile.BadZipFile:
        raise ValidationError('Tệp nén ZIP bị hỏng hoặc không đúng định dạng ZIP hợp lệ.')
    finally:
        file_obj.seek(0)


def _validate_plain_text(file_obj):
    """
    Kiểm tra tệp TXT là văn bản thuần túy hợp lệ (UTF-8),
    từ chối dữ liệu nhị phân hoặc nội dung mang chữ ký tệp thực thi/binary.
    Sử dụng codecs.getincrementaldecoder để xử lý chính xác ký tự UTF-8 nhiều byte
    nằm vắt qua ranh giới các chunk 64 KB.
    """
    header = _read_header_bytes(file_obj, 64)
    if _has_executable_signature(header) or header.startswith(
        (PDF_SIGNATURE, OLE2_SIGNATURE, ZIP_SIGNATURE, RAR_SIGNATURE_PREFIX)
    ):
        raise ValidationError('Nội dung tệp .txt không hợp lệ (phát hiện dữ liệu nhị phân hoặc tệp giả mạo).')

    decoder = codecs.getincrementaldecoder('utf-8')(errors='strict')
    try:
        file_obj.seek(0)
        chunk_size = 64 * 1024  # 64 KB mỗi chunk
        while True:
            chunk = file_obj.read(chunk_size)
            if not chunk:
                break
            chunk_bytes = chunk.encode('utf-8') if isinstance(chunk, str) else chunk

            # Từ chối null byte và các ký tự điều khiển nhị phân (trừ \t=9, \n=10, \f=12, \r=13)
            if b'\x00' in chunk_bytes:
                raise ValidationError('Tệp .txt chứa dữ liệu nhị phân (null byte) không hợp lệ.')

            for byte_val in chunk_bytes:
                if byte_val < 32 and byte_val not in (9, 10, 12, 13):
                    raise ValidationError('Tệp .txt chứa ký tự điều khiển nhị phân không hợp lệ.')

            try:
                decoder.decode(chunk_bytes, final=False)
            except UnicodeDecodeError:
                raise ValidationError('Tệp .txt phải được mã hóa theo chuẩn văn bản UTF-8 hợp lệ.')

        try:
            decoder.decode(b'', final=True)
        except UnicodeDecodeError:
            raise ValidationError('Tệp .txt chứa chuỗi byte UTF-8 không hoàn chỉnh ở cuối tệp.')
    finally:
        file_obj.seek(0)


def validate_document_file(file_obj):
    """
    Bộ kiểm định tệp tài liệu tải lên theo tiêu chuẩn bảo mật nhiều lớp:
    1. Chuẩn hóa và kiểm tra phần mở rộng thuộc whitelist (từ chối file thực thi).
    2. Kiểm tra dung lượng tối đa 25 MB.
    3. Kiểm tra chữ ký nhị phân (Magic Bytes) và cấu trúc nội bộ thực tế của tệp.
    Không tin cậy Content-Type từ trình duyệt hoặc chỉ dựa vào mimetypes.

    Lưu ý giới hạn kỹ thuật:
    - Kiểm tra chữ ký (signature-based validation) giúp ngăn chặn giả mạo định dạng
      và tệp thực thi đổi tên, nhưng KHÔNG thể chứng minh tuyệt đối tệp hoàn toàn sạch mã độc
      (như macro độc hại hoặc payload ẩn trong cấu trúc hợp lệ).
    """
    if not file_obj:
        raise ValidationError('Vui lòng chọn tệp tài liệu để tải lên.')

    # 1. Chuẩn hóa và kiểm tra phần mở rộng
    ext = normalize_extension(getattr(file_obj, 'name', ''))
    if ext in FORBIDDEN_EXECUTABLE_EXTENSIONS:
        raise ValidationError(
            f'Không được phép tải lên tệp thực thi hoặc mã kịch bản ({ext}).'
        )
    if ext not in ALLOWED_DOCUMENT_EXTENSIONS:
        allowed_str = ', '.join(sorted(ALLOWED_DOCUMENT_EXTENSIONS))
        raise ValidationError(
            f'Định dạng tệp "{ext or "(không có)"}" không được hỗ trợ. '
            f'Các định dạng cho phép: {allowed_str}.'
        )

    # 2. Kiểm tra dung lượng tệp
    file_size = getattr(file_obj, 'size', None)
    if file_size is None:
        file_obj.seek(0, 2)
        file_size = file_obj.tell()
        file_obj.seek(0)

    if file_size <= 0:
        raise ValidationError('Tệp tài liệu không được rỗng (0 bytes).')
    if file_size > MAX_DOCUMENT_SIZE:
        raise ValidationError('Dung lượng tệp tài liệu không được vượt quá 25 MB.')

    # 3. Đọc header và từ chối mọi tệp mang chữ ký thực thi
    header = _read_header_bytes(file_obj, 512)
    if _has_executable_signature(header):
        raise ValidationError(
            'Phát hiện chữ ký tệp thực thi không an toàn. Tệp bị từ chối.'
        )

    # 4. Xác thực chữ ký & cấu trúc theo từng định dạng
    if ext == '.pdf':
        if not header.startswith(PDF_SIGNATURE):
            raise ValidationError('Nội dung tệp không phải là định dạng PDF hợp lệ.')

    elif ext in ('.doc', '.xls', '.ppt'):
        if not header.startswith(OLE2_SIGNATURE):
            raise ValidationError(
                f'Nội dung tệp không khớp với định dạng Microsoft Office {ext.upper()} hợp lệ.'
            )

    elif ext in ('.docx', '.xlsx', '.pptx'):
        if not header.startswith(ZIP_SIGNATURE):
            raise ValidationError(
                f'Nội dung tệp không phải là định dạng {ext.upper()} hợp lệ.'
            )
        _validate_ooxml_archive(file_obj, ext)

    elif ext == '.zip':
        if not (header.startswith(ZIP_SIGNATURE) or header.startswith(ZIP_EMPTY_SIGNATURE)):
            raise ValidationError('Nội dung tệp không phải là định dạng nén ZIP hợp lệ.')
        _validate_zip_archive(file_obj)

    elif ext == '.rar':
        if not header.startswith(RAR_SIGNATURE_PREFIX):
            raise ValidationError('Nội dung tệp không phải là định dạng nén RAR hợp lệ.')

    elif ext == '.txt':
        _validate_plain_text(file_obj)


def get_verified_mime_type(ext: str) -> str:
    """Trả về MIME type chuẩn tương ứng với phần mở rộng đã được xác thực."""
    return VERIFIED_MIME_TYPES.get(ext.lower(), 'application/octet-stream')
