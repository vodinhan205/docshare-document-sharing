# BÁO CÁO TRIỂN KHAI PHASE 6 — ADMIN DASHBOARD, MODERATOR DASHBOARD VÀ NOTIFICATIONS

**Dự án**: DocShare — Website Quản lý và Chia sẻ Tài liệu  
**Môi trường**: Python 3.12 · Django 5.2 LTS · MySQL 8.4 (`document_sharing`, `TIME_ZONE = 'Asia/Ho_Chi_Minh'`) · Bootstrap 5.3  
**Phạm vi**: Admin Dashboard (`/dashboard/admin/`), Moderator Dashboard (`/dashboard/moderator/`), phân hệ Thông báo cá nhân (`notifications`), kích hoạt sự kiện qua `transaction.on_commit()`, tích hợp Navbar, phân quyền tường minh và bộ kiểm thử tự động trên MySQL.

---

## 1. MA TRẬN PHÂN QUYỀN DASHBOARD (`DashboardAccess`)

Hai permission tường minh được khai báo trên model unmanaged `dashboard.models.DashboardAccess` và gán đồng bộ qua `python manage.py setup_roles`:
- `dashboard.view_admin_dashboard`
- `dashboard.view_moderator_dashboard`

| Đối tượng / Nhóm quyền | Admin Dashboard (`/dashboard/admin/`) | Moderator Dashboard (`/dashboard/moderator/`) | Notification Center (`/notifications/`) |
| :--- | :--- | :--- | :--- |
| **Guest** (Chưa đăng nhập) | Chuyển hướng Login (`302`) | Chuyển hướng Login (`302`) | Chuyển hướng Login (`302`) |
| **Ordinary User** | Từ chối (`403 Forbidden`) | Từ chối (`403 Forbidden`) | Chỉ xem/thao tác thông báo của chính mình |
| **Staff không có permission** | Từ chối (`403 Forbidden`) | Từ chối (`403 Forbidden`) | Chỉ xem/thao tác thông báo của chính mình |
| **Moderators** (7 perms) | Từ chối (`403 Forbidden`) | Cho phép (`200 OK`) | Chỉ xem/thao tác thông báo của chính mình |
| **Administrators** (12 perms) | Cho phép (`200 OK`) | Cho phép (`200 OK`) | Chỉ xem/thao tác thông báo của chính mình |
| **Superuser** | Cho phép (`200 OK`) | Cho phép (`200 OK`) | Chỉ xem/thao tác thông báo của chính mình |

Kiểm tra quyền được thực thi phía server trong [dashboard/permissions.py](file:///d:/GraduationProject/document_sharing/dashboard/permissions.py) bằng `user.has_perm(...)` / `user.is_superuser`; không dựa vào `is_staff`, `is_authenticated` hay tên Group.

---

## 2. ADMIN DASHBOARD (`GET /dashboard/admin/`)

### 2.1. Các chỉ số KPI và nguồn truy vấn ORM
- **Người dùng (`CustomUser.objects.aggregate`)**: Tổng người dùng, Đang hoạt động (`is_active=True`), Vô hiệu hóa (`is_active=False`).
- **Tài liệu (`Document.objects.aggregate`)**: Tổng tài liệu, Chờ duyệt (`pending`), Đã duyệt (`approved`), Từ chối (`rejected`).
- **Tương tác**: Tổng lượt tải (`Download.objects.count()`), Tổng yêu thích (`Favorite.objects.count()`), Tổng bình luận (`Comment.objects.count()`).
- **Đánh giá (`Rating.objects.aggregate`)**: Tổng số đánh giá và điểm trung bình **chỉ tính trên tài liệu công khai đã phê duyệt** (`status='approved'`, `visibility='public'`). Khi bảng trống trả về `0` cho các bộ đếm và `None` (hiển thị `"Chưa có đánh giá"`) cho điểm trung bình.
- **Báo cáo vi phạm (`Report.objects.aggregate`)**: Đếm theo từng trạng thái `pending`, `reviewing`, `resolved`, `dismissed`.

### 2.2. Biểu đồ thống kê thực tế (Chart.js 4.4 + JSON an toàn qua `json_script`)
1. **Tài liệu tải lên 30 ngày gần nhất** (`Document` theo `created_at`).
2. **Lượt tải xuống 30 ngày gần nhất** (`Download` theo `downloaded_at`).
3. **Số lượng tài liệu theo Danh mục** (`Category.objects.annotate(doc_count=Count('documents'))` — giữ đầy đủ cả danh mục có `0` tài liệu).
4. **Phân bố trạng thái kiểm duyệt** (`Chờ duyệt`, `Đã duyệt`, `Từ chối`).

---

## 3. PHẠM VI MODERATOR DASHBOARD (`GET /dashboard/moderator/`)

- Tập trung vào điều phối công việc kiểm duyệt và hoàn toàn **tách biệt** khỏi dữ liệu thống kê quản trị người dùng của Admin Dashboard:
  - Thẻ đếm: Tài liệu chờ duyệt, Báo cáo chờ xử lý, Báo cáo đang xem xét, Bình luận đang bị ẩn.
  - Danh sách phân trang (10 bản ghi/trang): Tài liệu `pending` (`doc_page`), Báo cáo `pending` (`rep_page`), Báo cáo `reviewing` (`rev_page`), Bình luận ẩn `is_visible=False` (`cmt_page`).
  - Lịch sử xử lý gần đây: 10 tài liệu đã kiểm duyệt gần nhất và 10 báo cáo đã kết thúc gần nhất.
- Sử dụng liên kết trực tiếp tới các trang nghiệp vụ hiện có (`moderation:list`, `moderation:detail`, `reports:list`, `reports:detail`, `documents:detail`), không nhân bản luồng xử lý.

---

## 4. LƯỢC ĐỒ `Notification` & VÒNG ĐỜI SỰ KIỆN

### 4.1. Lược đồ model ([notifications/models.py](file:///d:/GraduationProject/document_sharing/notifications/models.py))
Bảng dữ liệu `notifications_notification`:
- `recipient`: `ForeignKey(AUTH_USER_MODEL, on_delete=CASCADE, related_name='notifications')`
- `actor`: `ForeignKey(AUTH_USER_MODEL, on_delete=SET_NULL, null=True, blank=True)`
- `notification_type`: `document_approved`, `document_rejected`, `report_reviewing`, `report_resolved`, `report_dismissed`, `comment_hidden`, `comment_restored`
- `title`: `CharField(max_length=200)`
- `message`: `TextField(max_length=1000)`
- `is_read`: `BooleanField(default=False)`
- `created_at`: `DateTimeField(auto_now_add=True)`
- `read_at`: `DateTimeField(null=True, blank=True)`
- `related_document`: `ForeignKey(Document, on_delete=SET_NULL, null=True, blank=True)`
- `related_report`: `ForeignKey(Report, on_delete=SET_NULL, null=True, blank=True)`
- **Ordering**: `['-created_at', '-id']`
- **Indexes**: `notif_recip_read_idx` (`recipient`, `is_read`), `notif_recip_created_idx` (`recipient`, `-created_at`), `notif_type_idx` (`notification_type`).
- **Liên kết an toàn**: `get_target_url()` chỉ sinh URL nội bộ đã kiểm chứng từ `notification_type` và đối tượng liên quan; trả về `None` (hiển thị thông báo fallback) nếu đối tượng bị xóa hoặc không còn khả dụng công khai.

### 4.2. Vòng đời kích hoạt sự kiện ([notifications/services.py](file:///d:/GraduationProject/document_sharing/notifications/services.py))
- Đăng ký tạo thông báo qua `transaction.on_commit(...)` bên trong `with transaction.atomic():` tại:
  - [documents/moderation_views.py](file:///d:/GraduationProject/document_sharing/documents/moderation_views.py): Phê duyệt / Từ chối tài liệu (kèm `rejection_reason` được Django autoescape khi hiển thị).
  - [documents/report_views.py](file:///d:/GraduationProject/document_sharing/documents/report_views.py): Chuyển trạng thái Report sang `Reviewing`, `Resolved`, `Dismissed`.
  - [comments/views.py](file:///d:/GraduationProject/document_sharing/comments/views.py): Ẩn (`comment_hide_view`) và khôi phục (`comment_restore_view`) bình luận.
- **Bảo đảm toàn vẹn**:
  - Không gửi thông báo nếu `actor_id == recipient_id` (người dùng tự thao tác).
  - Không tạo thông báo trùng lặp nếu trạng thái trước và sau không thay đổi.
  - Nếu giao dịch chính rollback do lỗi, callback `on_commit` bị hủy hoàn toàn (không sinh thông báo mồ côi).

---

## 5. DANH SÁCH URL MỚI

- **Dashboard ([dashboard/urls.py](file:///d:/GraduationProject/document_sharing/dashboard/urls.py))**:
  - `GET /dashboard/admin/` (`dashboard:admin`)
  - `GET /dashboard/moderator/` (`dashboard:moderator`)
- **Notifications ([notifications/urls.py](file:///d:/GraduationProject/document_sharing/notifications/urls.py))**:
  - `GET /notifications/` (`notifications:list` — phân trang 20/trang, hỗ trợ lọc `all`/`unread`, `GET` không làm thay đổi trạng thái)
  - `POST /notifications/<id>/read/` (`notifications:mark_read` — POST + CSRF, idempotent, khóa theo `recipient=request.user`)
  - `POST /notifications/read-all/` (`notifications:mark_all_read` — POST + CSRF, chỉ cập nhật của `request.user`)
  - `POST /notifications/<id>/delete/` (`notifications:delete` — POST + CSRF, khóa theo `recipient=request.user`)

---

## 6. TỐI ƯU TRUY VẤN & TƯƠNG THÍCH MYSQL 8.4

1. **Nhóm theo ngày theo múi giờ `Asia/Ho_Chi_Minh` trên Windows MySQL 8.4**: MySQL trên Windows chưa nạp bảng tên múi giờ `mysql.time_zone_name` khiến `CONVERT_TZ(col, 'UTC', 'Asia/Ho_Chi_Minh')` (được sinh bởi `TruncDate(..., tzinfo=...)`) trả `NULL`. Hàm `_local_date_expr()` trong [dashboard/views.py](file:///d:/GraduationProject/document_sharing/dashboard/views.py) tự tính offset hiện hành (`+07:00`) và dùng `DATE(CONVERT_TZ(field, '+00:00', '+07:00'))` chuẩn ORM cho MySQL, bảo đảm quy đổi chính xác các mốc giao ngày (ví dụ `18:30 UTC` -> `01:30+07:00` ngày hôm sau).
2. **Bảo vệ Check Constraint khi xóa `Report` có `Notification` tham chiếu (`cascade_without_nulling`)**: Khi `Notification.related_report` dùng `on_delete=SET_NULL`, Django `Collector` chuyển từ `fast_delete` sang `CASCADE` trên `Report.document`/`Report.comment` (vốn nullable kèm `CheckConstraint('report_exactly_one_target')`) và cố `UPDATE SET fk=NULL` trước khi xóa trên MySQL 8.4 (`can_defer_constraint_checks=False`). Hàm `cascade_without_nulling` trong [documents/models.py](file:///d:/GraduationProject/document_sharing/documents/models.py) thu thập `Report` với `nullable=False` để xóa trực tiếp `Report` trước khi xóa `Document`/`Comment`, giữ nguyên toàn vẹn dữ liệu và tương thích hoàn toàn với `pre_delete` signals bảo vệ báo cáo đang mở.
3. **Index & Query**: Bổ sung `dl_downloaded_at_idx` trên `Download(-downloaded_at)`; gộp điều kiện đếm bằng `Count(..., filter=Q(...))`; dùng `select_related` trên mọi danh sách/hàng đợi; context processor `unread_notifications_count` bỏ qua truy vấn với Guest.

---

## 7. MIGRATION & KẾT QUẢ KIỂM THỬ

- **Migrations mới đã áp dụng trên MySQL 8.4**:
  - `dashboard.0001_initial`
  - `documents.0006_download_dl_downloaded_at_idx`
  - `documents.0007_alter_report_comment_alter_report_document`
  - `notifications.0001_initial`
- **Kiểm tra hệ thống**:
  - `python manage.py check` → `System check identified no issues (0 silenced).`
  - `python manage.py makemigrations --check` → `No changes detected`.
- **Kiểm thử tự động trên MySQL test database (`accounts categories documents comments notifications dashboard`)**:
  - **138/138 tests passed (`0` failures, `0` errors)**.

---

## 8. GIỚI HẠN HIỆN TẠI

- Thông báo cập nhật khi tải lại trang (page refresh), không sử dụng WebSockets / Celery / Redis theo đúng phạm vi kiến trúc đã chốt.
- Biểu đồ Admin Dashboard sử dụng Chart.js tải qua CDN khi có kết nối mạng (khi ngoại tuyến, bảng số liệu và các thẻ KPI vẫn hiển thị đầy đủ dữ liệu thực tế).
- Không có tính năng cộng đồng ngoài phạm vi (theo dõi người dùng, nhắn tin, realtime chat).
