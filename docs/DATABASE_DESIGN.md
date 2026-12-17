# THIẾT KẾ CƠ SỞ DỮ LIỆU DOCSHARE (DATABASE DESIGN — MYSQL 8.4)

Tài liệu mô tả chính xác lược đồ thực thể, khóa chính, khóa ngoại, ràng buộc toàn vẹn, chỉ mục và hành vi `on_delete` tương ứng với mã nguồn và toàn bộ migration hiện hành trong workspace.

---

## 1. Sơ đồ Quan hệ Thực thể (Mermaid ERD)

```mermaid
erDiagram
    CUSTOM_USER ||--o{ DOCUMENT : "uploads (PROTECT)"
    CUSTOM_USER |o--o{ DOCUMENT : "reviews (SET_NULL)"
    CUSTOM_USER |o--o{ DOWNLOAD : "downloads (SET_NULL)"
    CUSTOM_USER ||--o{ FAVORITE : "favorites (CASCADE)"
    CUSTOM_USER ||--o{ RATING : "rates (PROTECT)"
    CUSTOM_USER ||--o{ COMMENT : "writes (PROTECT)"
    CUSTOM_USER ||--o{ REPORT : "submits (PROTECT)"
    CUSTOM_USER |o--o{ REPORT : "reviews (SET_NULL)"
    CUSTOM_USER ||--o{ NOTIFICATION : "receives (CASCADE)"
    CUSTOM_USER |o--o{ NOTIFICATION : "triggers (SET_NULL)"

    CATEGORY ||--o{ DOCUMENT : "categorizes (PROTECT)"

    DOCUMENT ||--o{ DOWNLOAD : "has (CASCADE)"
    DOCUMENT ||--o{ FAVORITE : "favorited_by (CASCADE)"
    DOCUMENT ||--o{ RATING : "rated_by (CASCADE)"
    DOCUMENT ||--o{ COMMENT : "receives (CASCADE)"
    DOCUMENT |o--o{ REPORT : "target_doc (cascade_without_nulling)"
    DOCUMENT |o--o{ NOTIFICATION : "related_doc (SET_NULL)"

    COMMENT |o--o{ REPORT : "target_cmt (cascade_without_nulling)"
    REPORT |o--o{ NOTIFICATION : "related_report (SET_NULL)"

    CUSTOM_USER {
        bigint id PK
        varchar username UK
        varchar email UK
        varchar password
        varchar full_name
        varchar avatar
        longtext bio
        bool is_active
        bool is_staff
        bool is_superuser
        datetime date_joined
        datetime last_login
    }

    CATEGORY {
        bigint id PK
        varchar name UK
        varchar slug UK
        longtext description
        varchar icon
        bool is_active
        datetime created_at
        datetime updated_at
    }

    DOCUMENT {
        bigint id PK
        varchar title
        varchar slug UK
        longtext description
        bigint category_id FK
        bigint uploader_id FK
        bigint reviewed_by_id FK
        varchar file
        varchar original_filename
        bigint file_size
        varchar file_extension
        varchar mime_type
        varchar status
        longtext rejection_reason
        varchar visibility
        int views_count
        int downloads_count
        datetime reviewed_at
        datetime created_at
        datetime updated_at
    }

    DOWNLOAD {
        bigint id PK
        bigint document_id FK
        bigint user_id FK
        datetime downloaded_at
    }

    FAVORITE {
        bigint id PK
        bigint user_id FK
        bigint document_id FK
        datetime created_at
    }

    RATING {
        bigint id PK
        bigint user_id FK
        bigint document_id FK
        smallint score
        datetime created_at
        datetime updated_at
    }

    COMMENT {
        bigint id PK
        bigint user_id FK
        bigint document_id FK
        longtext content
        bool is_visible
        datetime created_at
        datetime updated_at
    }

    REPORT {
        bigint id PK
        bigint reporter_id FK
        bigint document_id FK
        bigint comment_id FK
        varchar reason
        longtext description
        varchar status
        bigint reviewed_by_id FK
        datetime reviewed_at
        longtext resolution_note
        datetime created_at
        datetime updated_at
    }

    NOTIFICATION {
        bigint id PK
        bigint recipient_id FK
        bigint actor_id FK
        varchar notification_type
        varchar title
        longtext message
        bool is_read
        datetime created_at
        datetime read_at
        bigint related_document_id FK
        bigint related_report_id FK
    }
```

---

## 2. Chi tiết các bảng dữ liệu, ràng buộc và chỉ mục

### 2.1. `accounts_customuser` (`accounts.CustomUser`)
- **PK**: `id` (`BigAutoField`)
- **Unique**: `username`, `email` (`blank=False`)
- **Trường chính**: `full_name` (`150`), `avatar` (`avatars/%Y/%m/`, nullable), `bio`, `is_active`, `is_staff`, `is_superuser`, `date_joined`, `last_login`.
- **Ordering**: `['-date_joined']`.

### 2.2. `categories_category` (`categories.Category`)
- **PK**: `id` (`BigAutoField`)
- **Unique**: `name` (`100`), `slug` (`120`)
- **Trường chính**: `description`, `icon` (`50`, mặc định `'bi-folder'`), `is_active` (`True`), `created_at`, `updated_at`.
- **Indexes**: `cat_slug_active_idx` (`slug`, `is_active`), `cat_active_name_idx` (`is_active`, `name`).
- **Ordering**: `['name']`.

### 2.3. `documents_document` (`documents.Document`)
- **PK**: `id` (`BigAutoField`)
- **Foreign Keys**:
  - `category` → `categories.Category` (`on_delete=PROTECT`)
  - `uploader` → `accounts.CustomUser` (`on_delete=PROTECT`)
  - `reviewed_by` → `accounts.CustomUser` (`on_delete=SET_NULL`, nullable)
- **UniqueConstraint**: `unique_document_slug` trên `['slug']` (kết hợp `unique=True`).
- **Trường chính**: `title` (`255`), `description`, `file` (`PrivateDocumentStorage`), `original_filename` (`255`), `file_size` (`BigIntegerField`), `file_extension` (`20`), `mime_type` (`100`), `status` (`pending` | `approved` | `rejected`), `rejection_reason`, `visibility` (`public` | `private`), `views_count`, `downloads_count`, `reviewed_at`, `created_at`, `updated_at`.
- **Permissions**: `can_view_restricted_document`, `can_moderate_document`, `can_download_restricted_document`.
- **Indexes**: `doc_status_vis_created_idx`, `doc_cat_status_vis_idx`, `doc_uploader_created_idx`, `doc_created_at_idx`.

### 2.4. `documents_download` (`documents.Download`)
- **PK**: `id` (`BigAutoField`)
- **Foreign Keys**: `document` (`CASCADE`), `user` (`SET_NULL`, nullable cho Guest).
- **Trường chính**: `downloaded_at`.
- **Indexes**: `dl_doc_at_idx` (`document`, `-downloaded_at`), `dl_user_at_idx` (`user`, `-downloaded_at`), `dl_downloaded_at_idx` (`-downloaded_at`).

### 2.5. `documents_favorite` (`documents.Favorite`)
- **PK**: `id` (`BigAutoField`)
- **Foreign Keys**: `user` (`CASCADE`), `document` (`CASCADE`).
- **UniqueConstraint**: `unique_user_favorite` trên `['user', 'document']`.
- **Indexes**: `fav_user_created_idx` (`user`, `-created_at`).

### 2.6. `documents_rating` (`documents.Rating`)
- **PK**: `id` (`BigAutoField`)
- **Foreign Keys**: `user` (`PROTECT`), `document` (`CASCADE`).
- **Trường chính**: `score` (`PositiveSmallIntegerField`, 1–5), `created_at`, `updated_at`.
- **Constraints**:
  - `UniqueConstraint(fields=['user', 'document'], name='unique_user_document_rating')`
  - `CheckConstraint(condition=Q(score__gte=1, score__lte=5), name='rating_score_range_1_5')`
- **Indexes**: `rating_doc_score_idx` (`document`, `score`), `rating_user_created_idx` (`user`, `-created_at`).

### 2.7. `comments_comment` (`comments.Comment`)
- **PK**: `id` (`BigAutoField`)
- **Foreign Keys**: `user` (`PROTECT`), `document` (`CASCADE`).
- **Trường chính**: `content` (`max_length=2000`), `is_visible` (`True`), `created_at`, `updated_at`.
- **Permissions**: `can_moderate_comment`.
- **Indexes**: `cmt_doc_created_idx`, `cmt_user_created_idx`, `cmt_doc_vis_created_idx`.

### 2.8. `documents_report` (`documents.Report`)
- **PK**: `id` (`BigAutoField`)
- **Foreign Keys**:
  - `reporter` → `CustomUser` (`on_delete=PROTECT`)
  - `document` → `Document` (`on_delete=cascade_without_nulling`, nullable)
  - `comment` → `comments.Comment` (`on_delete=cascade_without_nulling`, nullable)
  - `reviewed_by` → `CustomUser` (`on_delete=SET_NULL`, nullable)
- **Constraints**:
  - `CheckConstraint(name='report_exactly_one_target')`: đảm bảo `(document IS NOT NULL AND comment IS NULL) OR (document IS NULL AND comment IS NOT NULL)`.
  - `UniqueConstraint(['reporter', 'document'], name='unique_reporter_document_report')`
  - `UniqueConstraint(['reporter', 'comment'], name='unique_reporter_comment_report')`
- **Lý do dùng `cascade_without_nulling`**: Trên MySQL 8.4 (`can_defer_constraint_checks=False`), khi `Notification.related_report` (`SET_NULL`) làm Django `Collector` không dùng `fast_delete` cho `Report`, `CASCADE` mặc định của Django sẽ chạy `UPDATE documents_report SET fk = NULL` trước khi xóa `Report`, gây vi phạm `report_exactly_one_target`. Hàm `cascade_without_nulling` giữ nguyên quan hệ khóa ngoại và thu thập `Report` với `nullable=False` để xóa trực tiếp bản ghi `Report` trước `Document`/`Comment` (sau khi qua kiểm tra `pre_delete` bảo vệ báo cáo `pending`/`reviewing`).
- **Permissions**: `can_manage_report`.
- **Indexes**: `rep_status_created_idx`, `rep_reporter_created_idx`, `rep_document_idx`, `rep_comment_idx`.

### 2.9. `notifications_notification` (`notifications.Notification`)
- **PK**: `id` (`BigAutoField`)
- **Foreign Keys**:
  - `recipient` → `CustomUser` (`on_delete=CASCADE`)
  - `actor` → `CustomUser` (`on_delete=SET_NULL`, nullable)
  - `related_document` → `documents.Document` (`on_delete=SET_NULL`, nullable)
  - `related_report` → `documents.Report` (`on_delete=SET_NULL`, nullable)
- **Trường chính**: `notification_type` (`40`), `title` (`200`), `message` (`1000`), `is_read` (`False`), `created_at`, `read_at` (nullable).
- **Indexes**: `notif_recip_read_idx` (`recipient`, `is_read`), `notif_recip_created_idx` (`recipient`, `-created_at`), `notif_type_idx` (`notification_type`).
- **Ordering**: `['-created_at', '-id']`.

### 2.10. `dashboard.DashboardAccess` (Unmanaged Model)
- `managed = False`, `default_permissions = ()` — không tạo bảng vật lý trong MySQL, chỉ dùng để đăng ký hai permission tường minh `dashboard.view_admin_dashboard` và `dashboard.view_moderator_dashboard` trong `auth_permission`.

---

## 3. Tái sử dụng Lược đồ cho "Thống kê tài liệu của tôi" & Cập nhật `views_count`

- **Không thay đổi schema / không phát sinh migration**: Tính năng thống kê tài liệu cá nhân (`/dashboard/my-statistics/`) tái sử dụng hoàn toàn các bảng hiện hữu `documents_document`, `documents_favorite`, `documents_download`, `comments_comment`, `documents_rating` và `categories_category`.
- **Phạm vi sở hữu**: Dựa trên khóa ngoại `Document.uploader` (`uploader_id = request.user.id`, `on_delete=PROTECT`), giữ nguyên toàn bộ ràng buộc `UniqueConstraint`, `CheckConstraint`, chỉ mục và chính sách xóa `pre_delete` / `cascade_without_nulling` đã thiết lập.
- **Cơ chế tăng `Document.views_count`**: Cột `views_count` (`PositiveIntegerField`, mặc định `0`) được cập nhật nguyên tử bằng `F('views_count') + 1` trong `document_detail_view` khi có lượt truy cập `GET` hợp lệ từ người xem khác không phải chủ sở hữu (`not is_owner`). Cột này lưu bộ đếm tích lũy trọn đời và chưa lưu bảng nhật ký lượt xem theo thời gian.
