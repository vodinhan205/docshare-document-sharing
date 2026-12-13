# TÀI LIỆU KỸ THUẬT HỆ THỐNG DOCSHARE (TECHNICAL DOCUMENTATION)

## 1. Tổng quan kiến trúc & Mô hình MVT
**DocShare** được xây dựng theo kiến trúc **MVT (Model–View–Template)** chuẩn của **Django 5.2 LTS** trên nền tảng **Python 3.12** và **MySQL 8.4 Server**. Toàn bộ trạng thái nghiệp vụ, kiểm tra phân quyền, lọc truy vấn và giao dịch dữ liệu đều được xử lý tập trung ở backend Django; tầng trình bày dùng Django Templates kết hợp Bootstrap 5.3.

---

## 2. Cấu trúc các Django Apps và trách nhiệm

| App | Trách nhiệm chính |
| :--- | :--- |
| `accounts` | Định nghĩa `CustomUser`, đăng ký/đăng nhập/đăng xuất (`POST`), hồ sơ cá nhân & avatar, đổi mật khẩu giữ phiên, khóa đặc quyền `CustomUserAdmin`/`SecureGroupAdmin`, lệnh `setup_roles`. |
| `categories` | Model `Category` (slug tiếng Việt, icon, bật/tắt mềm `is_active`), duyệt công khai và quản trị danh mục cho `Administrators`. |
| `documents` | Lưu trữ riêng tư `PrivateDocumentStorage`, validators chữ ký tệp, `Document`, `Download`, `Favorite`, `Rating`, `Report`, kiểm duyệt tài liệu, tìm kiếm, protected download và `pre_delete` signal bảo vệ báo cáo mở. |
| `comments` | Model `Comment`, bình luận trên tài liệu `Public + Approved`, ẩn/khôi phục mềm `is_visible`, `pre_delete` signal bảo vệ báo cáo mở. |
| `notifications` | Model `Notification`, dịch vụ phát sinh thông báo bất đồng bộ logic qua `transaction.on_commit()`, context processor đếm chưa đọc và trung tâm thông báo cá nhân. |
| `dashboard` | Khai báo permission `DashboardAccess`, Admin Dashboard (KPI + biểu đồ 30 ngày tương thích MySQL 8.4), Moderator Dashboard (hàng đợi kiểm duyệt phân trang) và lệnh `seed_demo_data`. |

---

## 3. Lược đồ dữ liệu & Quan hệ khóa ngoại cốt lõi
Chi tiết đầy đủ bảng, ràng buộc và chỉ mục được trình bày trong [docs/DATABASE_DESIGN.md](file:///d:/GraduationProject/document_sharing/docs/DATABASE_DESIGN.md). Tổng quan các liên kết chính:
- `Document.category` → `Category` (`on_delete=PROTECT`)
- `Document.uploader` → `CustomUser` (`on_delete=PROTECT`)
- `Document.reviewed_by` → `CustomUser` (`on_delete=SET_NULL`, nullable)
- `Download.document` → `Document` (`CASCADE`), `Download.user` → `CustomUser` (`SET_NULL`, nullable cho Guest)
- `Favorite.user` / `Favorite.document` → `CASCADE` + `UniqueConstraint(['user', 'document'])`
- `Rating.user` → `CustomUser` (`PROTECT`), `Rating.document` → `Document` (`CASCADE`) + `CheckConstraint` `score` 1..5
- `Report.reporter` → `CustomUser` (`PROTECT`), `Report.document` / `Report.comment` → `on_delete=cascade_without_nulling` + `CheckConstraint('report_exactly_one_target')`
- `Comment.user` → `CustomUser` (`PROTECT`), `Comment.document` → `Document` (`CASCADE`)
- `Notification.recipient` → `CustomUser` (`CASCADE`), `actor` → `CustomUser` (`SET_NULL`), `related_document` → `Document` (`SET_NULL`), `related_report` → `Report` (`SET_NULL`).

---

## 4. Ma trận phân quyền & Nhóm quyền RBAC

Cấu hình đồng bộ qua `python manage.py setup_roles`:

| Nhóm quyền | Danh sách Permission được cấp |
| :--- | :--- |
| **Moderators** (7 perms) | `accounts.view_customuser`, `documents.can_view_restricted_document`, `documents.can_moderate_document`, `documents.can_download_restricted_document`, `comments.can_moderate_comment`, `documents.can_manage_report`, `dashboard.view_moderator_dashboard` |
| **Administrators** (12 perms) | Toàn bộ 7 quyền của `Moderators` + `accounts.change_customuser`, `categories.view_category`, `categories.add_category`, `categories.change_category`, `dashboard.view_admin_dashboard` |
| **Superuser** | Toàn quyền mặc định của Django (`is_superuser=True`), bao gồm quản lý Groups/Permissions và xóa tài khoản trong Django Admin. |

Mọi view nhạy cảm kiểm tra trực tiếp bằng permission (`user.has_perm(...)` / `user.is_superuser`) hoặc ownership (`obj.uploader_id == request.user.id`), không dựa trên `is_authenticated`, `is_staff` hoặc tên nhóm đơn thuần.

---

## 5. Các luồng nghiệp vụ trọng tâm

### 5.1. Luồng Upload & Private Storage
1. Người dùng đã đăng nhập gửi `DocumentUploadForm` (`POST`, multipart).
2. `validate_document_file` kiểm tra: dung lượng `<= 25 MB`, phần mở rộng hợp lệ, magic bytes chữ ký nhị phân (PDF `%PDF-`, OLE2, ZIP/OOXML kiểm tra cấu trúc nội bộ tránh ZIP bomb/script giả dạng, text UTF-8/UTF-16 không null byte, RAR `Rar!`).
3. `document_file_path` sinh đường dẫn ngẫu nhiên `documents/%Y/%m/<uuid4_hex>.<ext>` và lưu qua `PrivateDocumentStorage(FileSystemStorage)` (`PRIVATE_MEDIA_ROOT`, `base_url=None`, hàm `.url()` ném `ValueError`).
4. Tên tệp gốc đi qua `sanitize_original_filename` loại bỏ path traversal và ký tự điều khiển. Tài liệu mới luôn khởi tạo `status='pending'`.

### 5.2. Luồng Protected Download
1. Request `GET /documents/<slug>/download/` đi qua `can_download_document(request.user, doc)`.
2. Chỉ cho phép: `Public + Approved` (mọi người kể cả Guest), hoặc Uploader, hoặc người dùng có quyền `documents.can_download_restricted_document` / Superuser.
3. Mở stream trực tiếp từ `PrivateDocumentStorage`, tạo bản ghi `Download` và tăng `downloads_count` bằng `F('downloads_count') + 1` trong `transaction.atomic()`.
4. Trả về `FileResponse` với `Content-Disposition: attachment` (tên tệp đã làm sạch), `X-Content-Type-Options: nosniff` và `Cache-Control: private, no-store, max-age=0`.

### 5.3. Luồng Kiểm duyệt Tài liệu & Báo cáo vi phạm
- **Tài liệu**: Kiểm duyệt viên duyệt hoặc từ chối (kèm lý do `>= 5` ký tự) tài liệu đang `pending`. Uploader không được tự duyệt/từ chối tài liệu của mình (`403`). Khi Uploader chỉnh sửa nội dung/metadata quan trọng (`title`, `description`, `category`, `visibility`, `file`), tài liệu tự quay lại `pending`.
- **Báo cáo vi phạm (`Report`)**: Tuân thủ máy trạng thái `Report.ALLOWED_STATUS_TRANSITIONS`: `pending` → `reviewing`/`resolved`/`dismissed`; `reviewing` → `resolved`/`dismissed`; trạng thái kết thúc không thể chuyển tiếp (`400`). Chống xung đột lợi ích: `reporter` bị chặn `403` khi cố xử lý báo cáo của chính mình. Đóng/cập nhật báo cáo không tự động sửa/xóa tài liệu hay bình luận gốc.

### 5.4. Luồng Thông báo & Dashboards
- **Notifications**: Các view kiểm duyệt tài liệu, xử lý báo cáo và ẩn/khôi phục bình luận gọi dịch vụ trong [notifications/services.py](file:///d:/GraduationProject/document_sharing/notifications/services.py) bên trong `transaction.atomic()`. Nhờ `transaction.on_commit()`, thông báo chỉ được ghi vào MySQL sau khi giao dịch chính commit thành công; tự loại trừ trường hợp `actor_id == recipient_id` và trạng thái không thay đổi.
- **Admin Dashboard**: Thực thi truy vấn tổng hợp ORM thuần trên MySQL 8.4; riêng thống kê theo ngày 30 ngày qua sử dụng `DATE(CONVERT_TZ(field, '+00:00', '+07:00'))` để tương thích với MySQL Windows khi chưa nạp bảng tên múi giờ `mysql.time_zone_name`.

---

## 6. Cơ chế bảo mật tổng thể
- Mật khẩu băm PBKDF2 SHA256; chống CSRF trên toàn bộ form `POST`; chống Open Redirect qua `url_has_allowed_host_and_scheme`; chống XSS bằng cơ chế autoescape mặc định của Django (không dùng `|safe` hay `mark_safe` với dữ liệu người dùng); chống IDOR bằng truy vấn gắn chặt `recipient=request.user` / kiểm tra `uploader_id` / `user_id`; bảo vệ báo cáo đang mở khỏi mọi hình thức xóa (`Model.delete()`, `QuerySet.delete()`, cascade, Django Admin bulk delete) nhờ `pre_delete` signals + `transaction.atomic()` savepoint.
