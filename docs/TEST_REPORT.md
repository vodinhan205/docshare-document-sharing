# BÁO CÁO KIỂM THỬ HỆ THỐNG DOCSHARE (TEST REPORT)

## 1. Môi trường & Lệnh kiểm thử

- **Hệ điều hành**: Windows 10/11 64-bit
- **Python**: Python 3.12 (`.venv`)
- **Framework**: Django 5.2 LTS (`django.test.TestCase`, `django.test.Client`)
- **CSDL kiểm thử**: MySQL 8.4 Server (`test_document_sharing`, `utf8mb4`, `STRICT_TRANS_TABLES`)
- **Lệnh kiểm thử chính**:
  ```powershell
  .\.venv\Scripts\python.exe manage.py check
  .\.venv\Scripts\python.exe manage.py makemigrations --check
  .\.venv\Scripts\python.exe manage.py test accounts categories documents comments notifications dashboard
  ```

---

## 2. Kết quả kiểm thử tự động quan sát được

- **Django System Check**: `System check identified no issues (0 silenced).`
- **Migration Check**: `No changes detected`.
- **Tổng số ca kiểm thử (automated tests)**: **139**
- **Đạt (Passed)**: **139**
- **Thất bại (Failed)**: **0**
- **Lỗi (Errors)**: **0**
- **Thời gian thực thi**: **206.975s**

### Phân bổ theo ứng dụng & bộ kiểm thử

| App | Số test | Chi tiết lớp kiểm thử |
| :--- | :---: | :--- |
| `accounts` | 49 | `CustomUserModelTest` (3), `CustomUserCreationFormTest` (2), `RegistrationViewTest` (9), `AuthenticationViewTest` (9), `ProfileViewTest` (9), `PasswordChangeViewTest` (3), `RoleManagementCommandTest` (1), `DjangoAdminPrivilegeControlTest` (13) |
| `categories` | 11 | `CategoryModelTest` (6), `CategoryCRUDAndAuthorizationTest` (5) |
| `documents` | 58 | `DocumentModelAndStorageTest` (6), `DocumentValidatorsAndSanitizationTest` (13), `DocumentUploadAndManagementTest` (8), `DocumentAuthorizationAndIntegrityTest` (5), `ModerationSearchAndDownloadTest` (11), `FavoriteManagementTest` (5), `RatingAndReportManagementTest` (10) |
| `comments` | 5 | `CommentManagementTest` (5) |
| `notifications` | 7 | `NotificationModelAndEventsTest` (4), `NotificationViewsAndAuthTest` (3) |
| `dashboard` | 9 | `DashboardAuthorizationTest` (5), `AdminDashboardDataTest` (2), `ModeratorDashboardDataTest` (1), `EndToEndWorkflowTest` (1) |
| **Tổng** | **139** | **139 / 139 OK** |

---

## 3. Các ca bảo mật & luồng tích hợp trọng điểm đã kiểm chứng

1. **Xác thực, RBAC & Django Admin Hardening**:
   - Chặn leo thang đặc quyền (`is_staff`, `is_superuser`, `groups`, `user_permissions`) trên form đăng ký, chỉnh sửa hồ sơ và Django Admin đối với Non-superuser Administrator; bảo toàn tài khoản Superuser; khóa nhóm quyền `Group`/`Permission` chỉ dành cho Superuser.
2. **Bảo vệ Tệp & Tải xuống (PrivateDocumentStorage)**:
   - Kiểm tra định dạng, giới hạn 25 MB, chữ ký nhị phân (magic bytes), cấu trúc OOXML/ZIP, làm sạch tên tệp gốc, sinh tên vật lý UUID4; `doc.file.url` ném `ValueError`; Guest bị chặn xem/tải tài liệu `Private`/`Pending`/`Rejected`; phản hồi tải về trả `X-Content-Type-Options: nosniff` và `Cache-Control: private, no-store, max-age=0`.
3. **Toàn vẹn kiểm duyệt, Báo cáo & Chống xóa bằng chứng**:
   - Uploader không thể tự duyệt/từ chối tài liệu; chỉnh sửa nội dung tài liệu tự động đưa về `pending`; người báo cáo bị chặn `403` nếu tự xử lý báo cáo của mình; chuyển trạng thái tuân thủ máy trạng thái.
   - Tài liệu hoặc bình luận có báo cáo `pending`/`reviewing` bị chặn xóa qua `Model.delete()`, `QuerySet.delete()`, xóa cascade và Django Admin `delete_selected` (`ProtectedError`, rollback sạch savepoint/LogEntry, không xóa tệp vật lý).
4. **Thông báo & Dashboards**:
   - Thông báo chỉ gửi sau `transaction.on_commit()`, rollback không sinh thông báo, không tự thông báo `actor == recipient`, không trùng lặp khi trạng thái không đổi, XSS payload được autoescape, IDOR bị chặn `404`, đọc/xóa yêu cầu `POST + CSRF` và idempotent.
   - Admin Dashboard / Moderator Dashboard kiểm soát quyền chặt chẽ; tổng hợp ngày theo `Asia/Ho_Chi_Minh` (`18:30 UTC` -> ngày kế tiếp `+07:00`) khớp dữ liệu MySQL.
5. **Kiểm thử toàn trình Workflows A–I**:
   - Bao phủ đầy đủ hành trình Người dùng mới -> Tải lên & Kiểm duyệt -> Tìm kiếm & Tải công khai -> Tài liệu riêng tư -> Sửa tài liệu đã duyệt -> Yêu thích/Bình luận/Đánh giá/Báo cáo -> Xử lý báo cáo & Thông báo -> Admin/Moderator Dashboards -> `seed_demo_data` idempotent.
6. **Smoke Test trực tiếp qua `runserver` (`127.0.0.1:8000`)**:
   - Kiểm tra HTTP thực tế: `/` (`200`), `/accounts/login/` (`200`), `/accounts/register/` (`200`), `/documents/` (`200`), `/documents/search/?q=test` (`200`), `/categories/` (`200`), và 7 route yêu cầu đăng nhập (`/dashboard/admin/`, `/dashboard/moderator/`, `/notifications/`, `/accounts/favorites/`, `/accounts/reports/`, `/moderation/documents/`, `/moderation/reports/`) đều chuyển hướng `302` về `/accounts/login/`.

---

## 4. Giới hạn đã biết

- Kiểm thử giao diện và luồng người dùng xác thực được thực hiện bằng **Django Test Client** + HTTP smoke check qua `runserver`, chưa chạy kiểm thử trình duyệt tự động (Selenium/Playwright).
- Biểu đồ trực quan trên Admin Dashboard sử dụng Chart.js từ CDN khi có kết nối mạng (khi không tải được JS, các thẻ KPI và bảng số liệu vẫn hiển thị bình thường).
- Thông báo cập nhật khi tải lại trang, không có WebSockets thời gian thực.
