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

### 2.1. Tổng hợp kết quả mới nhất (Sau bổ sung Thống kê tài liệu cá nhân)
- **Django System Check**: `System check identified no issues (0 silenced).`
- **Migration Check**: `No changes detected`.
- **Tổng số ca kiểm thử (automated tests)**: **143**
- **Đạt (Passed)**: **143**
- **Thất bại (Failed)**: **0**
- **Lỗi (Errors)**: **0**
- **Thời gian thực thi**: **230.536s**

### Lịch sử tiến độ các mốc kiểm thử chính
- **Phase 7 (Hoàn thiện bàn giao ban đầu)**: `139/139` tests passed (`206.975s`), `0` failures, `0` errors.
- **Khắc phục lỗi MySQL Error 1235 (`/documents/`)**: Bổ sung `test_public_list_and_search_authenticated_mysql_1235_regression` → `140/140` tests passed (`211.806s`).
- **Bổ sung Thống kê tài liệu cá nhân (`/dashboard/my-statistics/`)**: Bổ sung 3 test methods trong `PersonalDocumentAnalyticsTest` → **143/143 tests passed** (`230.536s`).

### Phân bổ theo ứng dụng & bộ kiểm thử hiện tại

| App | Số test | Chi tiết lớp kiểm thử |
| :--- | :---: | :--- |
| `accounts` | 49 | `CustomUserModelTest` (3), `CustomUserCreationFormTest` (2), `RegistrationViewTest` (9), `AuthenticationViewTest` (9), `ProfileViewTest` (9), `PasswordChangeViewTest` (3), `RoleManagementCommandTest` (1), `DjangoAdminPrivilegeControlTest` (13) |
| `categories` | 11 | `CategoryModelTest` (6), `CategoryCRUDAndAuthorizationTest` (5) |
| `documents` | 59 | `DocumentModelAndStorageTest` (6), `DocumentValidatorsAndSanitizationTest` (13), `DocumentUploadAndManagementTest` (8), `DocumentAuthorizationAndIntegrityTest` (5), `ModerationSearchAndDownloadTest` (11), `FavoriteManagementTest` (6), `RatingAndReportManagementTest` (10) |
| `comments` | 5 | `CommentManagementTest` (5) |
| `notifications` | 7 | `NotificationModelAndEventsTest` (4), `NotificationViewsAndAuthTest` (3) |
| `dashboard` | 12 | `DashboardAuthorizationTest` (5), `AdminDashboardDataTest` (2), `ModeratorDashboardDataTest` (1), `EndToEndWorkflowTest` (1), `PersonalDocumentAnalyticsTest` (3) |
| **Tổng** | **143** | **143 / 143 OK** |

---

## 3. Các ca bảo mật & luồng tích hợp trọng điểm đã kiểm chứng

1. **Xác thực, RBAC & Django Admin Hardening**:
   - Chặn leo thang đặc quyền (`is_staff`, `is_superuser`, `groups`, `user_permissions`) trên form đăng ký, chỉnh sửa hồ sơ và Django Admin đối với Non-superuser Administrator; bảo toàn tài khoản Superuser; khóa nhóm quyền `Group`/`Permission` chỉ dành cho Superuser.
2. **Bảo vệ Tệp & Tải xuống (PrivateDocumentStorage)**:
   - Kiểm tra định dạng, giới hạn 25 MB, chữ ký nhị phân (magic bytes), cấu trúc OOXML/ZIP, làm sạch tên tệp gốc, sinh tên vật lý UUID4; `doc.file.url` ném `ValueError`; Guest bị chặn xem/tải tài liệu `Private`/`Pending`/`Rejected`; phản hồi tải về trả `X-Content-Type-Options: nosniff` và `Cache-Control: private, no-store, max-age=0`.
3. **Toàn vẹn kiểm duyệt, Báo cáo & Chống xóa bằng chứng**:
   - Uploader không thể tự duyệt/từ chối tài liệu; chỉnh sửa nội dung tài liệu tự động đưa về `pending`; người báo cáo bị chặn `403` nếu tự xử lý báo cáo của mình; chuyển trạng thái tuân thủ máy trạng thái.
   - Tài liệu hoặc bình luận có báo cáo `pending`/`reviewing` bị chặn xóa qua `Model.delete()`, `QuerySet.delete()`, xóa cascade và Django Admin `delete_selected` (`ProtectedError`, rollback sạch savepoint/LogEntry, không xóa tệp vật lý).
4. **Thông báo & Dashboards (Admin / Moderator)**:
   - Thông báo chỉ gửi sau `transaction.on_commit()`, rollback không sinh thông báo, không tự thông báo `actor == recipient`, không trùng lặp khi trạng thái không đổi, XSS payload được autoescape, IDOR bị chặn `404`, đọc/xóa yêu cầu `POST + CSRF` và idempotent.
   - Admin Dashboard / Moderator Dashboard kiểm soát quyền chặt chẽ; tổng hợp ngày theo `Asia/Ho_Chi_Minh` (`18:30 UTC` -> ngày kế tiếp `+07:00`) khớp dữ liệu MySQL.
5. **Hồi quy MySQL Error 1235 (`/documents/` & `/documents/search/`)**:
   - `FavoriteManagementTest.test_public_list_and_search_authenticated_mysql_1235_regression` xác minh GET khi rỗng (`0` tài liệu), GET đã đăng nhập qua 2 trang (`12 + 3` tài liệu), tìm kiếm theo tiêu đề/tên tệp, lọc danh mục/định dạng, sắp xếp và cách ly `Private`/`Pending`/`Rejected`.
6. **Thống kê Tài liệu Cá nhân (`PersonalDocumentAnalyticsTest` — 3/3 passed, `11.222s`)**:
   - **Kiểm soát truy cập**: Guest chuyển hướng login `302`; User thường, Moderator, Administrator và Superuser đều truy cập `200`; `POST` trả `405`; liên kết `"Thống kê của tôi"` hiển thị cho mọi vai trò đăng nhập và ẩn với Guest; Admin/Moderator Dashboard giữ nguyên phân quyền cũ.
   - **Cô lập dữ liệu & Chống giả mạo tham số**: Truyền giả mạo `?user_id=...&uploader=...&owner=...` vẫn chỉ trả dữ liệu thuộc `request.user`; tài khoản xem đầy đủ tài liệu `Public`, `Private`, `Pending`, `Approved`, `Rejected` của chính mình và không thấy tài liệu người khác.
   - **Độ chính xác chỉ số & Không nhân bản join**: Kiểm tra trên dữ liệu kết hợp nhiều Favorites, Comments (cả ẩn và hiển thị), Ratings, Downloads (gồm cả Guest), Reports (loại khỏi tương tác), lượt xem của chủ sở hữu/403 (loại khỏi `views_count`) và tải lỗi (loại khỏi `Download`); dùng `CaptureQueriesContext` xác nhận không có truy vấn `IN (SELECT ... LIMIT ...)`; nội dung bình luận không lộ trong HTML; tài khoản rỗng trả `0`.
   - **Sắp xếp & Phân trang**: Kiểm tra sắp xếp `desc`/`asc` theo cả 6 chỉ số tương tác/lượt xem/lượt tải và phân trang 10/trang qua 12 tài liệu không trùng lặp, không thiếu bản ghi.
7. **Kiểm thử toàn trình Workflows A–I**:
   - Bao phủ đầy đủ hành trình Người dùng mới -> Tải lên & Kiểm duyệt -> Tìm kiếm & Tải công khai -> Tài liệu riêng tư -> Sửa tài liệu đã duyệt -> Yêu thích/Bình luận/Đánh giá/Báo cáo -> Xử lý báo cáo & Thông báo -> Admin/Moderator Dashboards -> `seed_demo_data` idempotent.
8. **Xác minh HTTP thực tế trên MySQL 8.4**:
   - Qua `runserver` (`127.0.0.1:8000`) với người dùng ẩn danh: `/` (`200`), `/accounts/login/` (`200`), `/accounts/register/` (`200`), `/documents/` (`200`), `/documents/search/?q=Django` (`200`), `/categories/` (`200`); các tuyến yêu cầu đăng nhập gồm `/dashboard/my-statistics/` chuyển hướng `302` về `/accounts/login/?next=...`.
   - Qua `RequestFactory` kết hợp `CaptureQueriesContext` trực tiếp trên 2 tài khoản thực tế trong CSDL MySQL (`vodinhan1` với 0 tài liệu và `vodinhan_moderator` với 3 tài liệu) kèm tham số giả mạo `?user_id=...&uploader=...`: đều trả `HTTP 200` trong `10–13` truy vấn và cô lập chặt chẽ theo `request.user`.

---

## 4. Giới hạn đã biết

- Kiểm thử giao diện và luồng người dùng xác thực được thực hiện bằng **Django Test Client** + HTTP smoke check qua `runserver`, chưa chạy kiểm thử trình duyệt tự động (Selenium/Playwright).
- Biểu đồ trực quan trên Admin Dashboard sử dụng Chart.js từ CDN khi có kết nối mạng (khi không tải được JS, các thẻ KPI và bảng số liệu vẫn hiển thị bình thường).
- Thông báo cập nhật khi tải lại trang, không có WebSockets thời gian thực.
