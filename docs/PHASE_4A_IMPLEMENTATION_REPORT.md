# BÁO CÁO TRIỂN KHAI PHASE 4A — DATABASE DESIGN, MODELS VÀ PRIVATE DOCUMENT STORAGE

**Dự án**: DocShare — Website Quản lý và Chia sẻ Tài liệu  
**Môi trường**: Python 3.12 · Django 5.2 LTS · MySQL 8.4 (`document_sharing`)  
**Phạm vi**: Thiết kế và triển khai `Category`, `Document`, `PrivateDocumentStorage`, bộ kiểm định tệp `validators.py`, làm sạch tên tệp `utils.py`, migrations và bộ kiểm thử tự động.

---

## 1. LƯỢC ĐỒ MODEL `Category` (`categories/models.py`)

Bảng dữ liệu: `categories_category`

| Trường | Kiểu dữ liệu Django | Ràng buộc & Thuộc tính | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | `BigAutoField` | Primary Key | Khóa chính |
| `name` | `CharField(max_length=100)` | `unique=True`, chuẩn hóa khoảng trắng | Tên danh mục |
| `slug` | `SlugField(max_length=120)` | `unique=True`, tự động sinh (hỗ trợ tiếng Việt `đ -> d`) | Định danh URL |
| `description` | `TextField` | `blank=True` | Mô tả danh mục |
| `icon` | `CharField(max_length=50)` | `default='bi-folder'`, `blank=True` | Lớp biểu tượng Bootstrap Icon |
| `is_active` | `BooleanField` | `default=True` | Trạng thái hiển thị |
| `created_at` | `DateTimeField` | `auto_now_add=True` | Thời điểm tạo |
| `updated_at` | `DateTimeField` | `auto_now=True` | Thời điểm cập nhật |

- **Ordering**: `['name']`
- **Indexes**: `cat_slug_active_idx` (`['slug', 'is_active']`), `cat_active_name_idx` (`['is_active', 'name']`).
- **Validation**: `clean()` chuẩn hóa khoảng trắng và kiểm tra trùng tên không phân biệt hoa/thường (`name__iexact`).

---

## 2. LƯỢC ĐỒ MODEL `Document` (`documents/models.py`)

Bảng dữ liệu: `documents_document`

| Trường | Kiểu dữ liệu Django | Ràng buộc & Thuộc tính | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | `BigAutoField` | Primary Key | Khóa chính |
| `title` | `CharField(max_length=255)` | Not Null | Tiêu đề tài liệu |
| `slug` | `SlugField(max_length=255)` | `unique=True`, `UniqueConstraint` | Định danh URL duy nhất |
| `description` | `TextField` | `blank=True` | Mô tả tóm tắt tài liệu |
| `category` | `ForeignKey(Category)` | `on_delete=models.PROTECT`, `related_name='documents'` | Danh mục tài liệu |
| `uploader` | `ForeignKey(AUTH_USER_MODEL)` | `on_delete=models.PROTECT`, `related_name='documents'` | Người tải lên (`CustomUser`) |
| `file` | `FileField` | `storage=private_document_storage`, `upload_to=document_file_path`, `validators=[validate_document_file]` | Tệp vật lý lưu tại `PRIVATE_MEDIA_ROOT` |
| `original_filename` | `CharField(max_length=255)` | Sanitized display metadata | Tên tệp gốc an toàn |
| `file_size` | `BigIntegerField` | `default=0` | Dung lượng tệp (bytes) |
| `file_extension` | `CharField(max_length=20)` | Normalized lowercase | Phần mở rộng (`.pdf`, `.docx`, ...) |
| `mime_type` | `CharField(max_length=100)` | Verified MIME type | Loại MIME xác định bởi hệ thống |
| `status` | `CharField(max_length=20)` | `choices=Status.choices`, `default='pending'` | Trạng thái kiểm duyệt |
| `rejection_reason` | `TextField` | `blank=True` | Lý do từ chối |
| `visibility` | `CharField(max_length=20)` | `choices=Visibility.choices`, `default='public'` | Chế độ hiển thị |
| `views_count` | `PositiveIntegerField` | `default=0` | Số lượt xem |
| `downloads_count` | `PositiveIntegerField` | `default=0` | Số lượt tải xuống |
| `created_at` | `DateTimeField` | `auto_now_add=True` | Thời điểm tải lên |
| `updated_at` | `DateTimeField` | `auto_now=True` | Thời điểm cập nhật |

---

## 3. QUAN HỆ FOREIGNKEY, CHOICES, INDEXES & CONSTRAINTS

- **ForeignKey Relationships**:
  - `Document.category -> categories.Category` (`on_delete=models.PROTECT`): Ngăn chặn xóa nhầm danh mục đang chứa tài liệu.
  - `Document.uploader -> accounts.CustomUser` (`on_delete=models.PROTECT`): Bảo toàn toàn vẹn dữ liệu theo chính sách vô hiệu hóa tài khoản (`is_active=False`).
- **Status Choices (`Document.Status`)**: `pending` (Chờ duyệt — mặc định), `approved` (Đã duyệt), `rejected` (Từ chối). Tài liệu mới tải lên không bao giờ tự động `approved`.
- **Visibility Choices (`Document.Visibility`)**: `public` (Công khai — mặc định), `private` (Riêng tư).
- **Indexes trên `Document`**:
  - `doc_status_vis_created_idx`: `['status', 'visibility', '-created_at']`
  - `doc_cat_status_vis_idx`: `['category', 'status', 'visibility']`
  - `doc_uploader_created_idx`: `['uploader', '-created_at']`
  - `doc_created_at_idx`: `['-created_at']`
- **Constraints**:
  - `UniqueConstraint(fields=['slug'], name='unique_document_slug')`

---

## 4. QUY TẮC KIỂM ĐỊNH TỆP (`documents/validators.py` & `documents/utils.py`)

- **Danh sách phần mở rộng cho phép**: `.pdf`, `.doc`, `.docx`, `.xls`, `.xlsx`, `.ppt`, `.pptx`, `.txt`, `.zip`, `.rar`.
- **Giới hạn dung lượng**: Tối đa **25 MB** (`25 * 1024 * 1024` bytes), từ chối tệp rỗng (`0 bytes`).
- **Kiểm tra nội dung thực tế (không tin cậy `Content-Type` từ trình duyệt hoặc `mimetypes`)**:
  - Chặn các tệp thực thi/script bị cấm (`.exe`, `.bat`, `.cmd`, `.sh`, `.php`, `.py`, `.js`, `.vbs`, `.msi`, ...) và chặn chữ ký nhị phân thực thi (`MZ`, `\x7fELF`, Mach-O, Java class) ngay cả khi đổi đuôi mở rộng.
  - `.pdf`: Kiểm tra header `%PDF-`.
  - `.doc`, `.xls`, `.ppt`: Kiểm tra chữ ký OLE2 compound document (`\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1`).
  - `.docx`, `.xlsx`, `.pptx`: Kiểm tra chữ ký ZIP `PK\x03\x04` và xác minh cấu trúc OOXML nội bộ (`[Content_Types].xml` cùng `word/document.xml`, `xl/workbook.xml`, hoặc `ppt/presentation.xml`) mà không giải nén ra đĩa.
  - `.zip`: Kiểm tra chữ ký ZIP và đọc central directory bằng `zipfile.ZipFile` mà không giải nén.
  - `.rar`: Kiểm tra chữ ký RAR4/RAR5 (`Rar!\x1A\x07`).
  - `.txt`: Đọc theo từng chunk 64 KB kiểm tra mã hóa UTF-8 hợp lệ, từ chối null byte và ký tự điều khiển nhị phân.
- **Làm sạch tên tệp gốc (`sanitize_original_filename`)**:
  - Tách bỏ toàn bộ đường dẫn thư mục (`/` và `\`), loại bỏ `..`, loại bỏ ký tự điều khiển (`\r`, `\n`, `\0`) chống CR/LF header injection, giới hạn 255 ký tự.
- **Giới hạn kỹ thuật**: Kiểm định dựa trên chữ ký tệp ngăn chặn giả mạo định dạng và tệp thực thi đổi tên, nhưng không thay thế phần mềm quét virus và không chứng minh tuyệt đối tệp sạch mã độc (như macro độc hại ẩn trong tài liệu hợp lệ).

---

## 5. KIẾN TRÚC PRIVATE STORAGE (`documents/storage.py`)

- `PrivateDocumentStorage` kế thừa `FileSystemStorage`, sử dụng `location=settings.PRIVATE_MEDIA_ROOT` (`BASE_DIR / 'private_media'`) và ép `base_url=None`.
- Đường dẫn lưu trữ vật lý do `document_file_path` tạo ra có dạng: `documents/YYYY/MM/<UUID4_HEX>.<ext>` (32 ký tự hex ngẫu nhiên, độc lập hoàn toàn với `original_filename`).
- Phương thức `PrivateDocumentStorage.url()` chủ động ném `ValueError` để chặn mọi lời gọi vô tình từ template (`document.file.url`).
- `PRIVATE_MEDIA_ROOT` không có route công khai trong `config/urls.py` và không dùng `static()`.
- `MEDIA_ROOT` (`media/avatars/`) tiếp tục phục vụ ảnh đại diện công khai bình thường.

---

## 6. KẾT QUẢ MIGRATION TRÊN MYSQL (`document_sharing`)

- `categories/migrations/0001_initial.py`: Tạo bảng `categories_category` cùng các index.
- `documents/migrations/0001_initial.py`: Tạo bảng `documents_document` cùng ForeignKeys (`PROTECT`), indexes và `UniqueConstraint`.
- Cả 2 migration đã được áp dụng thành công vào MySQL 8.4 (`python manage.py migrate`).
- `python manage.py makemigrations --check`: `No changes detected`.

---

## 7. KẾT QUẢ KIỂM THỬ TỰ ĐỘNG

Thực thi lệnh `python manage.py test accounts categories documents` trên MySQL test database:

- **Tổng số tests**: **73**
- **Passed**: **73** (49 tests `accounts` + 6 tests `categories` + 18 tests `documents`)
- **Failed / Errors**: **0**
- **Django System Check**: `System check identified no issues (0 silenced).`

---

## 8. CÁC GIỚI HẠN CÒN LẠI (CHỜ PHASE 4B/4C & PHASE SAU)

- Giao diện & View upload tài liệu, chi tiết tài liệu, chỉnh sửa/xóa và protected download view (`DocumentDownloadView`) chưa được triển khai trong Phase 4A (thuộc phạm vi Phase 4B/4C).
- Các model phụ trợ (`Download`, `Favorite`, `Report`, `Comment`) và phân quyền chi tiết cho tài liệu ở `setup_roles` sẽ được triển khai ở các phase tiếp theo.
