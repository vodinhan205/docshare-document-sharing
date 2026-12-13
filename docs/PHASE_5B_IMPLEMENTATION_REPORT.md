# BÁO CÁO TRIỂN KHAI PHASE 5B — COMMENTS MANAGEMENT SYSTEM

**Dự án**: DocShare — Website Quản lý và Chia sẻ Tài liệu  
**Môi trường**: Python 3.12 · Django 5.2 LTS · MySQL 8.4 (`document_sharing`)  
**Phạm vi**: Rà soát hồi quy Favorites (Phase 5A), triển khai `Comment` model, `CommentForm`, CRUD có kiểm tra quyền sở hữu, kiểm duyệt ẩn/khôi phục mềm (`can_moderate_comment`), giao diện Bootstrap 5.3 và kiểm thử tự động.

---

## 1. RÀ SOÁT HỒI QUY FAVORITES (PHASE 5A)
- `Favorite` giữ nguyên `UniqueConstraint(fields=['user', 'document'], name='unique_user_favorite')`.
- `favorite_add_view` bảo đảm idempotent (`get_or_create` + xử lý `IntegrityError`).
- `favorite_remove_view` kiểm tra `user=request.user`, không cho phép User A xóa Favorite của User B, và **cho phép người dùng xóa Favorite cũ của chính mình ngay cả khi tài liệu đã chuyển sang `Private`, `Pending` hoặc `Rejected`**.
- Các điều chỉnh test hợp pháp từ Phase 5A (`transaction.atomic()` quanh `assertRaises(IntegrityError)` và cập nhật `created_at` để kiểm thử sắp xếp) đã được xác minh là đúng kỹ thuật, không làm suy yếu bất kỳ assertion nào.

---

## 2. LƯỢC ĐỒ MODEL `Comment` (`comments/models.py`)

Bảng dữ liệu: `comments_comment`

| Trường | Kiểu dữ liệu Django | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | `BigAutoField` | Primary Key | Khóa chính |
| `user` | `ForeignKey(AUTH_USER_MODEL)` | `on_delete=PROTECT`, `related_name='comments'` | Người bình luận (bảo toàn khi khóa tài khoản) |
| `document` | `ForeignKey(Document)` | `on_delete=CASCADE`, `related_name='comments'` | Tài liệu được bình luận |
| `content` | `TextField(max_length=2000)` | Not Null | Nội dung văn bản thuần túy |
| `is_visible` | `BooleanField` | `default=True` | Trạng thái hiển thị (ẩn/khôi phục mềm) |
| `created_at` | `DateTimeField` | `auto_now_add=True` | Thời điểm tạo |
| `updated_at` | `DateTimeField` | `auto_now=True` | Thời điểm cập nhật |

- **Ordering**: `['-created_at']`.
- **Indexes**: `cmt_doc_created_idx` (`['document', '-created_at']`), `cmt_user_created_idx` (`['user', '-created_at']`), `cmt_doc_vis_created_idx` (`['document', 'is_visible', '-created_at']`).
- **Custom Permission**: `('can_moderate_comment', 'Có thể ẩn/khôi phục bình luận vi phạm')`.

---

## 3. KIỂM ĐỊNH DỮ LIỆU (`CommentForm`) & PHÂN QUYỀN
- `CommentForm` chỉ nhận trường `content`, cắt khoảng trắng đầu/cuối (`strip()`), từ chối nội dung rỗng hoặc toàn khoảng trắng, giới hạn tối đa **2.000 ký tự**, render bằng autoescaping mặc định của Django (không dùng `mark_safe` hay `|safe`).
- **Quy tắc truy cập & thao tác**:
  - Chỉ cho phép tạo và hiển thị bình luận công khai trên tài liệu `Public + Approved`. Tài liệu `Private`, `Pending`, `Rejected` không cho phép bình luận và ẩn toàn bộ bình luận trên trang chi tiết.
  - Chỉ tác giả bình luận được sửa hoặc xóa bình luận của chính mình (`HTTP 403` cho người khác).
  - Chỉ tài khoản có `comments.can_moderate_comment` hoặc `Superuser` được ẩn (`is_visible=False`) hoặc khôi phục (`is_visible=True`) bình luận bằng `POST` + CSRF.
- **Cập nhật `setup_roles`**: Cấp `comments.can_moderate_comment` cho cả `Moderators` (5 quyền) và `Administrators` (9 quyền).

---

## 4. URLS VÀ GIAO DIỆN
- `POST /documents/<slug>/comments/create/` (`comments:create`)
- `GET/POST /comments/<id>/edit/` (`comments:edit`)
- `GET/POST /comments/<id>/delete/` (`comments:delete`)
- `POST /comments/<id>/hide/` (`comments:hide`)
- `POST /comments/<id>/restore/` (`comments:restore`)
- Templates: `comment_list.html`, `comment_form.html`, `comment_confirm_delete.html`, `comment_moderation_actions.html` tích hợp vào `document_detail.html` với phân trang 20 bình luận/trang.

---

## 5. MIGRATION, KIỂM TRA HỆ THỐNG & GIỚI HẠN
- Migration đã áp dụng: `comments.0001_initial` trên MySQL 8.4 (`document_sharing`).
- `python manage.py check` → `System check identified no issues (0 silenced).`
- `python manage.py makemigrations --check` → `No changes detected`.
- Bộ kiểm thử `accounts`, `categories`, `documents`, `comments` chạy trên MySQL test database: **113/113** bài kiểm thử đạt 100% (`0` failed, `0` errors).
- Chưa triển khai bình luận lồng nhau (nested replies), đánh giá sao (`Rating`), báo cáo vi phạm (`Report`), thông báo (`Notification`) hoặc `Dashboard` tổng hợp (thuộc các phase tiếp theo).
