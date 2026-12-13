# BÁO CÁO TRIỂN KHAI PHASE 5C — RATINGS VÀ REPORTS MANAGEMENT SYSTEM

**Dự án**: DocShare — Website Quản lý và Chia sẻ Tài liệu  
**Môi trường**: Python 3.12 · Django 5.2 LTS · MySQL 8.4 (`document_sharing`)  
**Phạm vi**: Đánh giá tài liệu (`Rating` 1–5 sao, ORM aggregate), Báo cáo vi phạm (`Report` cho Tài liệu/Bình luận, kiểm duyệt `can_manage_report`), Lịch sử báo cáo cá nhân, giao diện Bootstrap 5.3 và bộ kiểm thử tự động.

---

## 1. LƯỢC ĐỒ MODEL `Rating` & LOGIC TÍNH TOÁN (`documents/models.py`)

Bảng dữ liệu: `documents_rating`
- `user`: `ForeignKey(AUTH_USER_MODEL, on_delete=PROTECT, related_name='ratings')`
- `document`: `ForeignKey(Document, on_delete=CASCADE, related_name='ratings')`
- `score`: `PositiveSmallIntegerField` (validators 1–5 + `CheckConstraint` `rating_score_range_1_5`)
- `created_at`, `updated_at`
- **Ràng buộc**: `UniqueConstraint(fields=['user', 'document'], name='unique_user_document_rating')`
- **Indexes**: `rating_doc_score_idx`, `rating_user_created_idx`.
- **Tính toán bằng ORM**:
  - Danh sách công khai (`_filter_public_documents`): dùng `.annotate(avg_rating=Avg('ratings__score'), rating_count=Count('ratings', distinct=True))` tránh hoàn toàn N+1 query.
  - Chi tiết tài liệu (`document_detail_view`): chỉ tính và hiển thị `Avg('score')`, `Count('id')`, phân bổ 1–5 sao khi tài liệu đang `Public + Approved`. Tài liệu `Private`/`Pending`/`Rejected` ẩn hoàn toàn thống kê đánh giá công khai.
- **Lưu ý nghiệp vụ**: Đánh giá phản ánh ý kiến người dùng về tài liệu lưu trữ trong hệ thống, không phải sự xác nhận học thuật chính thức về tính chính xác của tài liệu.

---

## 2. LƯỢC ĐỒ MODEL `Report` & VÒNG ĐỜI TRẠNG THÁI (`documents/models.py`)

Bảng dữ liệu: `documents_report`
- `reporter`: `ForeignKey(AUTH_USER_MODEL, on_delete=PROTECT, related_name='submitted_reports')`
- `document`: `ForeignKey(Document, on_delete=CASCADE, null=True, blank=True, related_name='reports')`
- `comment`: `ForeignKey(Comment, on_delete=CASCADE, null=True, blank=True, related_name='reports')`
- `reason`: `spam`, `inappropriate_content`, `copyright_violation`, `suspicious_file`, `misinformation`, `other`
- `description`: `TextField(blank=True, max_length=1000)`
- `status`: `pending` (mặc định) → `reviewing` → `resolved` / `dismissed`
- `reviewed_by` (`SET_NULL`), `reviewed_at`, `resolution_note`, `created_at`, `updated_at`
- **Ràng buộc toàn vẹn trên MySQL 8.4**:
  - `CheckConstraint` `report_exactly_one_target`: đảm bảo mỗi báo cáo gắn với **đúng một** mục tiêu (`document` XOR `comment`), không bao giờ cùng NULL hoặc cùng có giá trị.
  - `UniqueConstraint` `unique_reporter_document_report` trên `['reporter', 'document']` và `unique_reporter_comment_report` trên `['reporter', 'comment']`: hoạt động ổn định trên MySQL 8.4 với khóa ngoại nullable (`NULL != NULL`) để chặn báo cáo trùng lặp.
- **Custom Permission**: `documents.can_manage_report` (cấp cho `Moderators` và `Administrators` qua `setup_roles`, Superuser có toàn quyền).

---

## 3. BẢN ĐỒ URL & QUY TẮC BẢO MẬT

- **Ratings**:
  - `POST /documents/<slug>/rating/add/` (`documents:rating_add`)
  - `POST /documents/<slug>/rating/update/` (`documents:rating_update`)
  - `POST /documents/<slug>/rating/delete/` (`documents:rating_delete`)
  - Chỉ người dùng đã đăng nhập, không phải uploader, trên tài liệu `Public + Approved`; `GET` bị từ chối `405`.
- **Reports**:
  - `GET/POST /documents/<slug>/report/` (`reports:report_document`)
  - `GET/POST /comments/<id>/report/` (`reports:report_comment`)
  - `GET /accounts/reports/` (`accounts:reports` — chỉ hiển thị báo cáo của `request.user`)
  - `GET /moderation/reports/` (`reports:list`), `GET /moderation/reports/<id>/` (`reports:detail`), `POST /moderation/reports/<id>/update/` (`reports:update`) — yêu cầu `documents.can_manage_report` hoặc Superuser.
  - Cập nhật trạng thái báo cáo **không** tự động xóa/ẩn/duyệt tài liệu hoặc bình luận gốc; việc kiểm duyệt nội dung sử dụng luồng kiểm duyệt độc lập.

---

## 4. CHÍNH SÁCH BẢO TOÀN REPORT, XUNG ĐỘT LỢI ÍCH & CHUYỂN TRẠNG THÁI

- **Bảo toàn Report trên mọi đường xóa (Instance, QuerySet Bulk Delete, Cascade & Django Admin)**:
  - **Tầng Signal (`pre_delete`)**: Đăng ký `protect_document_with_open_reports` ([documents/signals.py](file:///d:/GraduationProject/document_sharing/documents/signals.py)) trong `DocumentsConfig.ready()` và `protect_comment_with_open_reports` ([comments/signals.py](file:///d:/GraduationProject/document_sharing/comments/signals.py)) trong `CommentsConfig.ready()` với `dispatch_uid` rõ ràng, không gây circular import.
  - **Tầng Model**: Giữ nguyên `Document.delete()` và `Comment.delete()` như lớp phòng thủ bổ sung.
  - **Bulk & Cascade Delete**: Khi `QuerySet.delete()` hoặc xóa cascade chạy qua Django `Collector`, `pre_delete` phát sinh `ProtectedError` làm rollback toàn bộ `transaction.atomic()`, không làm mất bất kỳ Document, Comment, Report hay tệp vật lý nào.
  - **Django Admin (`DocumentAdmin`, `CommentAdmin`)**: Ghi đè `changelist_view` và `delete_view` (bọc trong `transaction.atomic()` savepoint) để bắt `ProtectedError`, rollback sạch cả `LogEntry` lẫn DB mà không làm hỏng transaction ngoài, hiển thị thông báo lỗi tiếng Việt an toàn, không lộ traceback và tuyệt đối không hiển thị thông báo xóa thành công giả; khi tất cả báo cáo đã đóng (`resolved`/`dismissed`), Superuser vẫn thực hiện xóa bình thường.
- **Chống xung đột lợi ích (Conflict of Interest)**:
  - Người gửi báo cáo (`reporter`) tuyệt đối không được phép tự xử lý báo cáo của chính mình (áp dụng cho cả `Moderators`, `Administrators` và `Superuser`, trả về HTTP `403 Forbidden`).
- **Quy tắc chuyển trạng thái (`Report.ALLOWED_STATUS_TRANSITIONS`)**:
  - `pending` → `reviewing`, `resolved`, `dismissed`
  - `reviewing` → `resolved`, `dismissed`
  - `resolved` và `dismissed` là trạng thái kết thúc (terminal states), không cho phép mở lại hay chuyển trạng thái tiếp (trả về HTTP `400 Bad Request`).
  - Khi chuyển sang `resolved` hoặc `dismissed`, bắt buộc nhập `resolution_note` (tối thiểu 5 ký tự).
  - Luôn ghi nhận `reviewed_by = request.user` và `reviewed_at = timezone.now()` phía server.

---

## 5. MIGRATION, KIỂM THỬ & GIỚI HẠN
- Migration áp dụng: `documents.0005_rating_report` trên MySQL 8.4 (`document_sharing`).
- `python manage.py check` → `System check identified no issues (0 silenced).`
- `python manage.py makemigrations --check` → `No changes detected`.
- Bộ kiểm thử `accounts`, `categories`, `documents`, `comments` chạy trên MySQL test database: **123/123** bài kiểm thử đạt 100% (`0` failed, `0` errors).
- Chưa triển khai `Notifications` và `Dashboard` thống kê tổng hợp (thuộc Phase 6).
