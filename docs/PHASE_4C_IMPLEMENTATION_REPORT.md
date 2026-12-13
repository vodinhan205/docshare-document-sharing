# BÁO CÁO TRIỂN KHAI PHASE 4C — DOCUMENT MODERATION, SEARCH VÀ PROTECTED DOWNLOAD

**Dự án**: DocShare — Website Quản lý và Chia sẻ Tài liệu  
**Môi trường**: Python 3.12 · Django 5.2 LTS · MySQL 8.4 (`document_sharing`)  
**Phạm vi**: Kiểm duyệt tài liệu (Moderation Queue, Approve, Reject, Audit fields), Danh sách & Tìm kiếm công khai, Protected Download với `FileResponse`, `Download` model và thống kê hồ sơ thực tế.

---

## 1. QUY TRÌNH KIỂM DUYỆT TÀI LIỆU (MODERATION WORKFLOW)

- **Các tuyến URL (`moderation:` namespace tại `config/urls.py`)**:
  - `/moderation/documents/` (`moderation:list`): Hàng đợi kiểm duyệt (mặc định lọc `status='pending'`, hỗ trợ lọc `pending | approved | rejected | all` và phân trang 15 tài liệu/trang).
  - `/moderation/documents/<slug>/` (`moderation:detail`): Trang xem chi tiết tài liệu phục vụ kiểm duyệt, hiển thị thông tin người tải, trạng thái, lý do từ chối (nếu có), lịch sử duyệt (`reviewed_by`, `reviewed_at`) và nút tải tệp kiểm tra (nếu có quyền `can_download_restricted_document`).
  - `/moderation/documents/<slug>/approve/` (`moderation:approve`): Chỉ chấp nhận `POST` + CSRF token.
  - `/moderation/documents/<slug>/reject/` (`moderation:reject`): `GET` hiển thị form nhập lý do; `POST` + CSRF xác thực `DocumentRejectForm` (`rejection_reason` từ 5 đến 1000 ký tự).
- **Quy tắc bảo mật kiểm duyệt**:
  - Yêu cầu `user.is_superuser` hoặc `user.has_perm('documents.can_moderate_document')` (không dựa vào tên Group hay `is_staff` đơn thuần).
  - Chặn tự kiểm duyệt (`doc.uploader_id == request.user.id` -> HTTP `403 Forbidden`), ngay cả khi người tải lên có quyền moderation.
  - Chỉ tài liệu ở trạng thái `pending` mới được Approve hoặc Reject (trạng thái khác trả về HTTP `400 Bad Request`).
  - Approve giữ nguyên `visibility` đã chọn (tài liệu `private` sau khi duyệt vẫn là `private`), xóa `rejection_reason` và ghi nhận `reviewed_by`, `reviewed_at`.
  - Reject giữ nguyên bản ghi và tệp vật lý trong `PRIVATE_MEDIA_ROOT`, ghi nhận `rejection_reason`, `reviewed_by`, `reviewed_at`.
  - Khi người dùng chỉnh sửa nội dung quan trọng (`title`, `description`, `category`, `visibility`, `file`), tài liệu quay về `pending` và xóa sạch `rejection_reason`, `reviewed_by`, `reviewed_at`.

---

## 2. MA TRẬN PHÂN QUYỀN (PERMISSION MATRIX)

Các permission trên `Document.Meta.permissions`:
- `documents.can_view_restricted_document`
- `documents.can_moderate_document`
- `documents.can_download_restricted_document`

Cấu hình chuẩn trong `python manage.py setup_roles` (idempotent):

| Vai trò | Permissions được cấp | Quyền hạn chính |
| :--- | :--- | :--- |
| **Guest** | Không | Xem & tải tài liệu `Public + Approved`; tìm kiếm công khai |
| **Ordinary User** | Không có permission đặc quyền | Upload, xem/sửa/xóa/tải tài liệu của chính mình; xem & tải `Public + Approved` |
| **Moderators** | `view_customuser`, `can_view_restricted_document`, `can_moderate_document`, `can_download_restricted_document` | Xem, tải để kiểm tra và phê duyệt/từ chối tài liệu (trừ tài liệu của chính mình); không CRUD Category, không sửa User |
| **Administrators** | `view_customuser`, `change_customuser`, `view_category`, `add_category`, `change_category`, `can_view_restricted_document`, `can_moderate_document`, `can_download_restricted_document` | Quản trị User (khóa/mở), CRUD Category, kiểm duyệt tài liệu; không xóa User/Category, không quản trị Groups/Permissions |
| **Superuser** | Toàn quyền Django (`is_superuser=True`) | Toàn quyền hệ thống |

---

## 3. TÌM KIẾM VÀ LỌC TÀI LIỆU CÔNG KHAI

- **Tuyến URL**: `/documents/` (`documents:public_list`) và `/documents/search/` (`documents:search`).
- **Phạm vi dữ liệu**: Luôn cố định `status='approved'` **và** `visibility='public'`, dùng `select_related('category', 'uploader')`. Tuyệt đối không dùng `Document.objects.all()` trong view công khai nên không bao giờ làm lộ tài liệu `Private`, `Pending` hoặc `Rejected`.
- **Tìm kiếm & Bộ lọc (GET)**:
  - `q`: Chuẩn hóa khoảng trắng, giới hạn tối đa 100 ký tự, tìm trên `title`, `description`, `original_filename`.
  - `category`: Xác thực `slug` của danh mục đang `is_active=True`.
  - `ext`: Chuẩn hóa phần mở rộng và đối chiếu whitelist `ALLOWED_DOCUMENT_EXTENSIONS`.
  - `sort`: Whitelist gồm `newest` (`-created_at`), `oldest` (`created_at`), `title` (`title`), `downloads` (`-downloads_count`).
- **Phân trang**: 12 tài liệu/trang qua `Paginator`, giữ nguyên tham số `q`, `category`, `ext`, `sort` khi chuyển trang.

---

## 4. PROTECTED DOWNLOAD AUTHORIZATION & `FileResponse`

- **Tuyến URL**: `/documents/<slug>/download/` (`documents:download`).
- **Hàm phân quyền dùng chung (`can_download_document` trong `documents/permissions.py`)**:
  - `Public + Approved`: Guest và mọi User đã đăng nhập được phép tải.
  - `Private + Approved`, `Pending`, `Rejected`: Chỉ `uploader`, người dùng có permission `documents.can_download_restricted_document`, hoặc `Superuser` được tải.
- **Xử lý luồng tệp (`FileResponse`)**:
  - Kiểm tra tồn tại tệp vật lý trong `PrivateDocumentStorage` trước khi mở. Nếu thiếu hoặc lỗi `OSError`, trả về trang lỗi an toàn (`404`/`500`) mà không lộ đường dẫn hệ thống, không tạo bản ghi `Download` và không tăng bộ đếm.
  - Mở luồng đọc nhị phân `storage.open(file_name, 'rb')` để `FileResponse` stream trực tiếp (không nạp toàn bộ tệp vào RAM).
  - Header phản hồi:
    - `Content-Disposition: attachment; filename="<sanitized_original_filename>"`
    - `Content-Type`: MIME đã xác thực lưu trong DB (fallback `application/octet-stream`).
    - `X-Content-Type-Options: nosniff`
    - `Cache-Control: private, no-store, max-age=0`
  - Không bao giờ dùng `document.file.url`, `MEDIA_URL` hoặc lộ đường dẫn tuyệt đối trên đĩa.

---

## 5. SCHEMA MODEL `Download` & NGỮ NGHĨA BỘ ĐẾM

### 5.1. Schema bảng `documents_download`
- `document`: `ForeignKey(Document, on_delete=models.CASCADE, related_name='downloads')`
- `user`: `ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='document_downloads')` (`NULL` khi Guest tải)
- `downloaded_at`: `DateTimeField(auto_now_add=True)`
- Indexes: `dl_doc_at_idx` (`['document', '-downloaded_at']`), `dl_user_at_idx` (`['user', '-downloaded_at']`).
- Không lưu địa chỉ IP, User-Agent hay dữ liệu cá nhân không cần thiết.

### 5.2. Ngữ nghĩa bộ đếm & Thống kê hồ sơ
- Bản ghi `Download` và thao tác tăng `Document.downloads_count = F('downloads_count') + 1` được thực hiện trong `transaction.atomic()` chỉ sau khi kiểm tra quyền và mở luồng tệp thành công.
- **Lưu ý ngữ nghĩa**: Bộ đếm ghi nhận số lần **khởi tạo phản hồi tải xuống thành công từ phía server**, không bảo đảm người dùng đã hoàn tất 100% quá trình tải về trên thiết bị cuối (ví dụ trường hợp ngắt mạng giữa chừng).
- **Thống kê hồ sơ cá nhân (`accounts/views.py`)**:
  - `Tài liệu đã đăng`: `user.documents.count()`
  - `Lượt tải tài liệu của bạn`: `Download.objects.filter(document__uploader=user).count()`
  - `Tài liệu bạn đã tải`: `Download.objects.filter(user=user).count()`

---

## 6. KIỂM THỬ VÀ GIỚI HẠN HIỆN TẠI

- Migrations đã áp dụng: `documents.0003_alter_document_options_document_reviewed_at_and_more` trên MySQL 8.4 (`document_sharing`).
- Kiểm thử tự động bao phủ đầy đủ các kịch bản: phân quyền kiểm duyệt, self-approval/rejection, reset audit fields, tìm kiếm/lọc/phân trang, protected download (`FileResponse`, header bảo mật, thiếu file, bộ đếm, `Download.user=NULL` cho Guest).
- **Giới hạn đã biết**:
  - Chưa triển khai các tính năng tương tác cộng đồng (`Comment`, `Favorite`, `Report`, `Rating`, `Notification`) — thuộc phạm vi các phase tiếp theo.
  - Thư mục `private_media/` sử dụng cơ chế phân quyền ở mức ứng dụng (Django view), không mã hóa dữ liệu trên đĩa (encryption at rest).
