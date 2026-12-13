# BÁO CÁO TRIỂN KHAI PHASE 5A — FAVORITES MANAGEMENT SYSTEM

**Dự án**: DocShare — Website Quản lý và Chia sẻ Tài liệu  
**Môi trường**: Python 3.12 · Django 5.2 LTS · MySQL 8.4 (`document_sharing`)  
**Phạm vi**: Model `Favorite`, ràng buộc duy nhất, API/Views thêm/xóa/danh sách yêu thích, tích hợp giao diện Bootstrap 5.3 và thống kê hồ sơ cá nhân.

---

## 1. MODEL `Favorite` (`documents/models.py`)

Bảng dữ liệu: `documents_favorite`

| Trường | Kiểu dữ liệu Django | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | `BigAutoField` | Primary Key | Khóa chính |
| `user` | `ForeignKey(AUTH_USER_MODEL)` | `on_delete=CASCADE`, `related_name='favorites'` | Người dùng đánh dấu yêu thích |
| `document` | `ForeignKey(Document)` | `on_delete=CASCADE`, `related_name='favorited_by'` | Tài liệu được yêu thích |
| `created_at` | `DateTimeField` | `auto_now_add=True` | Thời điểm đánh dấu yêu thích |

- **Ordering**: `['-created_at']` (mới nhất hiển thị trước).

---

## 2. RÀNG BUỘC CƠ SỞ DỮ LIỆU (DATABASE CONSTRAINTS & INDEXES)

- **UniqueConstraint**: `UniqueConstraint(fields=['user', 'document'], name='unique_user_favorite')` — ngăn chặn tuyệt đối việc một người dùng đánh dấu yêu thích cùng một tài liệu nhiều lần ở tầng cơ sở dữ liệu.
- **Indexes**: `fav_user_created_idx` (`['user', '-created_at']`) — tối ưu truy vấn danh sách yêu thích của người dùng.

---

## 3. URLS VÀ VIEWS

- **`POST /documents/<slug>/favorite/add/`** (`documents:favorite_add`, `favorite_add_view`):
  - Yêu cầu `@login_required` và `@require_POST` + CSRF token.
  - Kiểm tra tài liệu phải đạt `status='approved'` và `visibility='public'`.
  - Sử dụng `Favorite.objects.get_or_create()` bên trong `transaction.atomic()` và bắt `IntegrityError` để bảo đảm tính **idempotent** ngay cả khi có yêu cầu đồng thời.
- **`POST /documents/<slug>/favorite/remove/`** (`documents:favorite_remove`, `favorite_remove_view`):
  - Yêu cầu `@login_required` và `@require_POST` + CSRF token.
  - Chỉ xóa bản ghi `Favorite` thuộc về `request.user`, an toàn khi bản ghi không tồn tại.
- **`GET /accounts/favorites/`** (`accounts:favorites`, `favorite_list_view`):
  - Yêu cầu `@login_required`.
  - Lọc danh sách yêu thích của chính `request.user` với điều kiện tài liệu hiện vẫn đang ở trạng thái `Public + Approved`.
  - Tối ưu truy vấn với `select_related('document', 'document__category', 'document__uploader')` và phân trang 12 tài liệu/trang.

---

## 4. QUY TẮC PHÂN QUYỀN (AUTHORIZATION RULES)

- Khách vãng lai (Guest): Không thể thêm, xóa hoặc xem danh sách yêu thích (bị chuyển hướng về trang đăng nhập).
- Người dùng đã đăng nhập: Chỉ có thể yêu thích tài liệu `Public + Approved`; mọi nỗ lực gửi POST tới tài liệu `Private`, `Pending` hoặc `Rejected` đều bị chặn với HTTP `403 Forbidden`.
- Mọi yêu cầu `GET` tới endpoint `/favorite/add/` hoặc `/favorite/remove/` đều bị từ chối với HTTP `405 Method Not Allowed`.
- Khi một tài liệu đã yêu thích bị chuyển về `Pending`/`Rejected`, bản ghi `Favorite` được giữ nguyên trong DB nhưng bị ẩn khỏi danh sách hiển thị công khai và bộ đếm hồ sơ.

---

## 5. TÍCH HỢP GIAO DIỆN (UI INTEGRATION)

- **[templates/accounts/favorite_list.html](file:///d:/GraduationProject/document_sharing/templates/accounts/favorite_list.html)**: Trang danh sách yêu thích của cá nhân kèm phân trang, empty state và nút bỏ yêu thích POST + CSRF.
- **[templates/documents/document_list_public.html](file:///d:/GraduationProject/document_sharing/templates/documents/document_list_public.html)**: Nút biểu tượng trái tim phản ánh trạng thái thực tế (`favorited_doc_ids`), chỉ hiển thị form POST cho người dùng đã đăng nhập.
- **[templates/documents/document_detail.html](file:///d:/GraduationProject/document_sharing/templates/documents/document_detail.html)**: Nút *Thêm vào yêu thích* / *Đã yêu thích (Bỏ lưu)* khi tài liệu `Public + Approved`.
- **[templates/partials/_navbar.html](file:///d:/GraduationProject/document_sharing/templates/partials/_navbar.html)**: Kết nối mục *Tài liệu yêu thích* tới `accounts:favorites`.

---

## 6. THỐNG KÊ HỒ SƠ CÁ NHÂN (`accounts/views.py`)

- Kết nối chỉ số `favorite_documents` với dữ liệu thực tế từ MySQL: số lượng bản ghi `Favorite` của người dùng có tài liệu hiện đang `Public + Approved`.
- Hiển thị đồng bộ 4 thẻ thống kê trên [templates/accounts/profile.html](file:///d:/GraduationProject/document_sharing/templates/accounts/profile.html): *Tài liệu đã đăng*, *Tài liệu yêu thích*, *Lượt tải tài liệu của bạn*, và *Tài liệu bạn đã tải*.

---

## 7. MIGRATION & KIỂM TRA HỆ THỐNG

- Migration áp dụng: `documents.0004_favorite` trên MySQL 8.4 (`document_sharing`).
- `python manage.py check` → `System check identified no issues (0 silenced).`
- `python manage.py makemigrations --check` → `No changes detected`.

---

## 8. KẾT QUẢ KIỂM THỬ VÀ GIỚI HẠN CÒN LẠI

- Bộ kiểm thử `accounts`, `categories`, `documents` chạy trên MySQL test database: **108/108** bài kiểm thử đạt 100% (`0` failed, `0` errors).
- **Phạm vi chưa triển khai (dành cho các phase tiếp theo)**: `Comment`, `Rating`, `Report`, `Notification` và `Dashboard` thống kê tổng hợp.
