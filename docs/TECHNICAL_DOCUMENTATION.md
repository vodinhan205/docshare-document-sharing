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
| `dashboard` | Khai báo permission `DashboardAccess`, Admin Dashboard (KPI + biểu đồ 30 ngày tương thích MySQL 8.4), Moderator Dashboard (hàng đợi kiểm duyệt phân trang), **Thống kê tài liệu cá nhân** (`my_statistics_view`) và lệnh `seed_demo_data`. |

---

## 3. Lược đồ dữ liệu & Quan hệ khóa ngoại cốt lõi
Chi tiết đầy đủ bảng, ràng buộc và chỉ mục được trình bày trong [DATABASE_DESIGN.md](DATABASE_DESIGN.md). Tổng quan các liên kết chính:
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
- **Notifications**: Các view kiểm duyệt tài liệu, xử lý báo cáo và ẩn/khôi phục bình luận gọi dịch vụ trong [notifications/services.py](../notifications/services.py) bên trong `transaction.atomic()`. Nhờ `transaction.on_commit()`, thông báo chỉ được ghi vào MySQL sau khi giao dịch chính commit thành công; tự loại trừ trường hợp `actor_id == recipient_id` và trạng thái không thay đổi.
- **Admin Dashboard**: Thực thi truy vấn tổng hợp ORM thuần trên MySQL 8.4; riêng thống kê theo ngày 30 ngày qua sử dụng `DATE(CONVERT_TZ(field, '+00:00', '+07:00'))` để tương thích với MySQL Windows khi chưa nạp bảng tên múi giờ `mysql.time_zone_name`.

### 5.5. Luồng Khám phá Tài liệu & Thống kê Tài liệu Cá nhân (`my_statistics_view`)
- **Khám phá tài liệu công khai (`_filter_public_documents` trong `documents/views.py`)**: Để tương thích MySQL 8.4 và tránh lỗi `NotSupportedError 1235` (`LIMIT & IN/ALL/ANY/SOME subquery`), trang hiện tại được đánh giá qua `page_docs = list(page_obj.object_list)` (tối đa 12 bản ghi), sau đó truy vấn `Favorite.objects.filter(user=request.user, document_id__in=page_doc_ids)` bằng danh sách khóa chính tường minh.
- **Ghi nhận lượt xem (`document_detail_view` trong `documents/views.py`)**: Khi `request.method == 'GET' and not is_owner` và đã vượt qua `can_view_document`, hệ thống tăng `views_count` nguyên tử bằng `Document.objects.filter(pk=doc.pk).update(views_count=F('views_count') + 1)`. Đây là bộ đếm tích lũy trọn đời (không ghi nhận lịch sử sự kiện theo ngày, không lọc trùng IP/session khi tải lại trang và không tính lượt tự xem của chủ sở hữu).
- **Thống kê cá nhân (`dashboard.views.my_statistics_view`)**:
  - **Route & Template**: `GET /dashboard/my-statistics/` (`dashboard:my_statistics`), template `templates/dashboard/my_statistics.html`.
  - **Xác thực & Cô lập quyền sở hữu**: Bảo vệ bằng `@login_required` và `@require_GET` (trả `405` với `POST`). Mở cho mọi tài khoản đã đăng nhập (`User`, `Moderator`, `Administrator`, `Superuser`), không yêu cầu `is_staff` hay quyền quản trị Dashboard; phạm vi truy vấn cố định `Document.objects.filter(uploader=request.user)` (bao gồm cả tài liệu `Public`, `Private`, `Pending`, `Approved`, `Rejected`), bỏ qua hoàn toàn tham số `user_id`/`uploader`/`owner` từ URL hoặc query string.
  - **Chiến lược truy vấn MySQL 8.4**:
    - KPI tổng quan dùng các truy vấn độc lập từng bảng (`Document.aggregate(Count, Coalesce(Sum('views_count'), 0))`, `Favorite.count()`, `Download.count()`, `Comment.filter(is_visible=True).count()`, `Rating.aggregate(Count, Avg)`) để không làm sai lệch số đếm do nhân bản dòng khi join nhiều quan hệ `1-N` cùng lúc.
    - Bảng chi tiết từng tài liệu dùng helper `_doc_count_subquery(model_cls, **extra_filters)` tạo correlated scalar subquery (`OuterRef('pk')`, `order_by()`, `values('document_id').annotate(c=Count('id')).values('c')[:1]` bọc trong `Coalesce(..., Value(0), IntegerField())`) và tính `total_interactions = F('favorites_count') + F('visible_comments_count') + F('ratings_count')` (`Report` không được tính).
    - Không sử dụng `QuerySet` đã cắt `LIMIT` bên trong `__in`.
  - **Sắp xếp, Phân trang & Biểu đồ**: Hỗ trợ 7 khóa sắp xếp whitelisted trong `PERSONAL_STATS_SORT_OPTIONS` (`views`, `favorites`, `comments`, `ratings`, `interactions`, `downloads`, `newest`) kèm chiều `desc`/`asc` và tie-breaker xác định (`-id`/`id`); phân trang 10 tài liệu/trang. Top 10 dữ liệu thật cho 3 biểu đồ Chart.js 4.4.3 được tuần tự hóa an toàn qua `json_script("personal-chart-data")` kèm fallback `<noscript>` / khi `typeof Chart === 'undefined'`.

---

## 6. Cơ chế bảo mật tổng thể
- Mật khẩu băm PBKDF2 SHA256; chống CSRF trên toàn bộ form `POST`; chống Open Redirect qua `url_has_allowed_host_and_scheme`; chống XSS bằng cơ chế autoescape mặc định của Django (không dùng `|safe` hay `mark_safe` với dữ liệu người dùng); chống IDOR bằng truy vấn gắn chặt `recipient=request.user` / kiểm tra `uploader_id` / `user_id`; bảo vệ báo cáo đang mở khỏi mọi hình thức xóa (`Model.delete()`, `QuerySet.delete()`, cascade, Django Admin bulk delete) nhờ `pre_delete` signals + `transaction.atomic()` savepoint.
