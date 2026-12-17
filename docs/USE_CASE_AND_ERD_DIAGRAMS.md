# BỘ SƠ ĐỒ USE CASE & ERD CHUẨN CHỈNH HỆ THỐNG DOCSHARE

**Dự án**: DocShare — Website Quản lý và Chia sẻ Tài liệu học tập  
**Cơ sở dữ liệu**: MySQL 8.4 (`utf8mb4`) · **Framework**: Django 5.2 LTS · **Phân quyền**: RBAC theo Group & Permission tường minh

Tài liệu này cung cấp bộ sơ đồ **Use Case (UML)** và **ERD (Crow's Foot)** chuẩn hóa, đối chiếu trực tiếp 100% với mã nguồn, URL routing, models và migrations hiện hành trong dự án.

---

## PHẦN 1 — SƠ ĐỒ USE CASE CHUẨN UML

### 1.1. Tác nhân (Actors) và phân cấp kế thừa vai trò

| Tác nhân | Định danh kỹ thuật | Mô tả & Phạm vi quyền hạn |
| :--- | :--- | :--- |
| **Guest** (Khách vãng lai) | `AnonymousUser` | Chưa đăng nhập; duyệt danh mục bật, xem/tìm kiếm/tải tài liệu `Public + Approved`, đăng ký, đăng nhập. |
| **User** (Thành viên) | `CustomUser` (`is_active=True`) | Kế thừa quyền của `Guest`; quản lý hồ sơ cá nhân, tải lên/sửa/xóa tài liệu của mình, xem thống kê tài liệu của mình, yêu thích, bình luận, đánh giá, gửi báo cáo và quản lý thông báo cá nhân. |
| **Moderator** (Kiểm duyệt viên) | Group `Moderators` (**7 permissions**) | Kế thừa quyền của `User`; truy cập Moderator Dashboard, kiểm duyệt tài liệu (duyệt/từ chối), xem/tải tài liệu bị giới hạn, ẩn/khôi phục bình luận, xử lý báo cáo vi phạm (trừ tự xử lý tài liệu/báo cáo của chính mình). |
| **Administrator** (Quản trị viên nghiệp vụ) | Group `Administrators` (**12 permissions**) | Kế thừa quyền của `Moderator`; truy cập Admin Dashboard (KPI & biểu đồ), quản lý Danh mục (tạo/sửa/bật-tắt), xem & vô hiệu hóa/kích hoạt mềm `CustomUser` trong Django Admin (không thể nâng quyền staff/superuser hoặc sửa Superuser). |
| **Superuser** (Quản trị tối cao) | `is_superuser=True` | Toàn quyền hệ thống Django; quản lý `Group`/`Permission`, thêm/xóa tài khoản và xử lý dữ liệu đặc biệt (vẫn tuân thủ bảo vệ xóa khi có báo cáo mở). |

```mermaid
flowchart LR
    Guest["Actor: Guest (Khách vãng lai)"]
    User["Actor: User (Thành viên đã đăng nhập)"]
    Mod["Actor: Moderator (Nhóm Moderators - 7 perms)"]
    Admin["Actor: Administrator (Nhóm Administrators - 12 perms)"]
    Super["Actor: Superuser (is_superuser=True)"]

    User -->|"Kế thừa quyền Guest"| Guest
    Mod -->|"Kế thừa quyền User"| User
    Admin -->|"Kế thừa quyền Moderator"| Mod
    Super -->|"Toàn quyền trên Administrator"| Admin
```

---

### 1.2. Sơ đồ Use Case Tổng quát Toàn hệ thống

```mermaid
flowchart LR
    Guest["Actor: Guest"]
    User["Actor: User"]
    Mod["Actor: Moderator"]
    Admin["Actor: Administrator"]
    Super["Actor: Superuser"]

    subgraph DocShare["Hệ thống DocShare"]
        direction TB
        PKG1(["UC-PKG1: Tài khoản & Hồ sơ cá nhân"])
        PKG2(["UC-PKG2: Khám phá, Danh mục & Tải xuống"])
        PKG3(["UC-PKG3: Đóng góp & Quản lý tài liệu cá nhân"])
        PKG4(["UC-PKG4: Tương tác cộng đồng & Thông báo"])
        PKG5(["UC-PKG5: Kiểm duyệt nội dung & Báo cáo"])
        PKG6(["UC-PKG6: Quản trị danh mục, Người dùng & Dashboard"])
    end

    Guest --> PKG1
    Guest --> PKG2

    User --> PKG1
    User --> PKG2
    User --> PKG3
    User --> PKG4

    Mod --> PKG5
    Admin --> PKG6
    Super --> PKG6
```

---

### 1.3. Sơ đồ Use Case Phân rã theo 5 Phân hệ Nghiệp vụ

#### Phân hệ A — Tài khoản & Hồ sơ cá nhân (`accounts`)

```mermaid
flowchart LR
    Guest["Actor: Guest"]
    User["Actor: User"]

    subgraph AccountsSys["Phân hệ Tài khoản (accounts)"]
        UC01(["UC01: Đăng ký tài khoản"])
        UC02(["UC02: Đăng nhập bằng Username hoặc Email"])
        UC03(["UC03: Đăng xuất qua POST"])
        UC04(["UC04: Xem hồ sơ & Thống kê cá nhân"])
        UC05(["UC05: Chỉnh sửa hồ sơ & Ảnh đại diện"])
        UC06(["UC06: Đổi mật khẩu giữ phiên"])
        UC07(["UC07: Xác thực phiên đăng nhập"])
    end

    Guest --> UC01
    Guest --> UC02
    User --> UC03
    User --> UC04
    User --> UC05
    User --> UC06

    UC04 -. "<<include>>" .-> UC07
    UC05 -. "<<include>>" .-> UC07
    UC06 -. "<<include>>" .-> UC07
```

#### Phân hệ B — Danh mục, Khám phá & Quản lý Tài liệu (`categories`, `documents`)

```mermaid
flowchart LR
    Guest["Actor: Guest"]
    User["Actor: User"]
    Mod["Actor: Moderator / Admin (Có quyền restricted)"]

    subgraph DocsSys["Phân hệ Danh mục & Tài liệu"]
        UC08(["UC08: Xem danh sách & Chi tiết danh mục hoạt động"])
        UC09(["UC09: Duyệt, Tìm kiếm, Lọc & Sắp xếp tài liệu công khai"])
        UC10(["UC10: Xem chi tiết metadata tài liệu"])
        UC11(["UC11: Tải xuống tài liệu an toàn (FileResponse)"])
        UC12(["UC12: Tải lên tài liệu mới (Private Storage + Magic Bytes)"])
        UC13(["UC13: Xem danh sách Tài liệu của tôi"])
        UC14(["UC14: Chỉnh sửa tài liệu cá nhân"])
        UC15(["UC15: Xóa tài liệu cá nhân"])
        UC_CHK_VIEW(["Kiểm tra quyền xem server-side"])
        UC_CHK_DL(["Kiểm tra quyền tải & Ghi nhật ký Download"])
        UC_VAL(["Kiểm tra định dạng, 25MB & chữ ký tệp"])
        UC_RESET(["Đưa tài liệu về Chờ duyệt khi sửa nội dung"])
        UC_PROT(["Kiểm tra không có Report Pending/Reviewing"])
    end

    Guest --> UC08
    Guest --> UC09
    Guest --> UC10
    Guest --> UC11

    User --> UC12
    User --> UC13
    User --> UC14
    User --> UC15

    Mod --> UC10
    Mod --> UC11

    UC10 -. "<<include>>" .-> UC_CHK_VIEW
    UC11 -. "<<include>>" .-> UC_CHK_DL
    UC12 -. "<<include>>" .-> UC_VAL
    UC14 -. "<<extend>>" .-> UC_VAL
    UC14 -. "<<extend>>" .-> UC_RESET
    UC15 -. "<<include>>" .-> UC_PROT
```

#### Phân hệ C — Tương tác Cộng đồng, Thông báo & Thống kê cá nhân (`documents`, `comments`, `notifications`, `dashboard`)

```mermaid
flowchart LR
    Guest["Actor: Guest"]
    User["Actor: User"]

    subgraph CommunitySys["Phân hệ Cộng đồng & Thông báo"]
        UC16(["UC16: Đọc bình luận công khai & Điểm đánh giá"])
        UC17(["UC17: Thêm hoặc Bỏ yêu thích tài liệu"])
        UC18(["UC18: Xem danh sách Tài liệu yêu thích"])
        UC19(["UC19: Tạo, Sửa hoặc Xóa bình luận của mình"])
        UC20(["UC20: Đánh giá tài liệu (1-5 sao)"])
        UC21(["UC21: Gửi báo cáo vi phạm Tài liệu hoặc Bình luận"])
        UC22(["UC22: Xem lịch sử Báo cáo đã gửi"])
        UC23(["UC23: Xem trung tâm Thông báo cá nhân"])
        UC24(["UC24: Đánh dấu đã đọc / Xóa thông báo"])
        UC35(["UC35: Xem Thống kê tài liệu của tôi"])
        UC_NOT_OWN(["Xác minh không phải chủ sở hữu nội dung"])
        UC_NOTIF_TX(["Nhận thông báo từ sự kiện đã commit"])
        UC_OWN_STATS(["Cô lập dữ liệu theo uploader = request.user"])
    end

    Guest --> UC16

    User --> UC17
    User --> UC18
    User --> UC19
    User --> UC20
    User --> UC21
    User --> UC22
    User --> UC23
    User --> UC24
    User --> UC35

    UC20 -. "<<include>>" .-> UC_NOT_OWN
    UC21 -. "<<include>>" .-> UC_NOT_OWN
    UC23 -. "<<extend>>" .-> UC_NOTIF_TX
    UC35 -. "<<include>>" .-> UC_OWN_STATS
```

#### Phân hệ D — Kiểm duyệt Nội dung & Báo cáo (`moderation`, `reports`, `comments`, `dashboard`)

```mermaid
flowchart LR
    Mod["Actor: Moderator (hoặc Admin / Superuser)"]

    subgraph ModerationSys["Phân hệ Kiểm duyệt & Điều phối"]
        UC25(["UC25: Xem Moderator Dashboard (Hàng đợi phân trang)"])
        UC26(["UC26: Xem danh sách & Chi tiết tài liệu chờ duyệt"])
        UC27(["UC27: Phê duyệt hoặc Từ chối tài liệu kèm lý do"])
        UC28(["UC28: Ẩn hoặc Khôi phục bình luận vi phạm"])
        UC29(["UC29: Xem hàng đợi & Chi tiết báo cáo vi phạm"])
        UC30(["UC30: Cập nhật trạng thái Báo cáo (Reviewing/Resolved/Dismissed)"])
        UC_NOT_SELF(["Chặn tự duyệt/từ chối tài liệu của mình"])
        UC_COI(["Chặn tự xử lý Báo cáo do chính mình gửi"])
        UC_EMIT(["Tạo Notification cho Uploader/Author/Reporter"])
    end

    Mod --> UC25
    Mod --> UC26
    Mod --> UC27
    Mod --> UC28
    Mod --> UC29
    Mod --> UC30

    UC27 -. "<<include>>" .-> UC_NOT_SELF
    UC30 -. "<<include>>" .-> UC_COI
    UC27 -. "<<include>>" .-> UC_EMIT
    UC28 -. "<<include>>" .-> UC_EMIT
    UC30 -. "<<include>>" .-> UC_EMIT
```

#### Phân hệ E — Quản trị Hệ thống & Dashboard (`categories`, `accounts`, `dashboard`, Django Admin)

```mermaid
flowchart LR
    Admin["Actor: Administrator"]
    Super["Actor: Superuser"]

    subgraph AdminSys["Phân hệ Quản trị & Thống kê"]
        UC31(["UC31: Xem Admin Dashboard (KPI & Biểu đồ 30 ngày)"])
        UC32(["UC32: Quản lý Danh mục (Tạo, Sửa, Bật/Tắt)"])
        UC33(["UC33: Xem & Khóa mềm/Mở khóa CustomUser trong Admin"])
        UC34(["UC34: Quản lý Groups, Permissions & Xóa nâng cao trong Admin"])
    end

    Admin --> UC31
    Admin --> UC32
    Admin --> UC33

    Super --> UC31
    Super --> UC32
    Super --> UC33
    Super --> UC34
```

---

### 1.4. Bảng ánh xạ Use Case với URL và Phân quyền Thực tế

| Mã UC | Tên Use Case | Tác nhân chính | Endpoint URL | Kiểm tra quyền Server-side |
| :--- | :--- | :--- | :--- | :--- |
| UC01 | Đăng ký tài khoản | Guest | `/accounts/register/` | Chặn user đã đăng nhập; gán mặc định user chuẩn |
| UC02 | Đăng nhập | Guest | `/accounts/login/` | Hỗ trợ username/email; chống Open Redirect `next` |
| UC03 | Đăng xuất | User | `/accounts/logout/` | `@require_POST` + CSRF |
| UC04–06 | Hồ sơ cá nhân & Đổi mật khẩu | User | `/accounts/profile/`, `/accounts/profile/edit/`, `/accounts/password/change/` | `@login_required`; giữ session auth hash |
| UC08 | Duyệt danh mục công khai | Guest, User | `/categories/`, `/categories/<slug>/` | Chỉ `is_active=True`; lọc tài liệu qua `get_visible_documents_queryset` |
| UC09 | Tìm kiếm & Khám phá tài liệu | Guest, User | `/documents/`, `/documents/search/` | Chỉ `status=approved` & `visibility=public` |
| UC10–11 | Chi tiết & Tải xuống an toàn | Guest, User, Mod | `/documents/<slug>/`, `/documents/<slug>/download/` | `can_view_document`, `can_download_document`; stream `FileResponse` |
| UC12–15 | Quản lý tài liệu cá nhân | User | `/documents/upload/`, `/documents/my/`, `/documents/<slug>/edit/`, `/documents/<slug>/delete/` | `@login_required`, `uploader_id == request.user.id`, chặn xóa khi có Report mở |
| UC17–18 | Yêu thích tài liệu | User | `/documents/<slug>/favorite/add/`, `.../remove/`, `/accounts/favorites/` | `@login_required`, `@require_POST`, chỉ Public+Approved |
| UC19 | Bình luận cá nhân | User | `/documents/<slug>/comments/create/`, `/comments/<id>/edit/`, `.../delete/` | `@login_required`, `user_id == request.user.id`, chặn xóa khi có Report mở |
| UC20 | Đánh giá 1–5 sao | User | `/documents/<slug>/rating/add/`, `.../update/`, `.../delete/` | `@login_required`, `@require_POST`, `uploader_id != request.user.id` |
| UC21–22 | Báo cáo vi phạm & Lịch sử | User | `/documents/<slug>/report/`, `/comments/<id>/report/`, `/accounts/reports/` | `@login_required`, chặn báo cáo nội dung của mình & trùng lặp |
| UC23–24 | Thông báo cá nhân | User | `/notifications/`, `/notifications/<id>/read/`, `/notifications/read-all/`, `/notifications/<id>/delete/` | `@login_required`, `recipient=request.user`, đọc/xóa dùng `@require_POST` |
| UC25 | Moderator Dashboard | Mod, Admin, Super | `/dashboard/moderator/` | `dashboard.view_moderator_dashboard` hoặc Superuser |
| UC26–27 | Kiểm duyệt tài liệu | Mod, Admin, Super | `/moderation/documents/`, `.../<slug>/`, `.../approve/`, `.../reject/` | `documents.can_moderate_document`; chặn tự duyệt/từ chối |
| UC28 | Ẩn/Khôi phục bình luận | Mod, Admin, Super | `/comments/<id>/hide/`, `/comments/<id>/restore/` | `comments.can_moderate_comment`, `@require_POST` |
| UC29–30 | Xử lý báo cáo vi phạm | Mod, Admin, Super | `/moderation/reports/`, `.../<id>/`, `.../<id>/update/` | `documents.can_manage_report`; chặn `reporter == request.user` |
| UC31 | Admin Dashboard | Admin, Super | `/dashboard/admin/` | `dashboard.view_admin_dashboard` hoặc Superuser |
| UC32 | Quản lý danh mục | Admin, Super | `/categories/manage/`, `.../create/`, `.../<slug>/edit/`, `.../<slug>/deactivate/` | Nhóm `Administrators` + `categories.*_category` hoặc Superuser |
| UC33–34 | Quản trị Django Admin | Admin, Super | `/admin/` | `CustomUserAdmin` & `SecureGroupAdmin` |
| UC35 | Thống kê tài liệu của tôi | User, Mod, Admin, Super | `/dashboard/my-statistics/` | `@login_required`, `@require_GET`, chỉ lọc `uploader=request.user` |

---

### 1.5. Mã nguồn PlantUML Use Case (Tùy chọn xuất ảnh Vector/PNG cho Word)

> Sơ đồ PlantUML dưới đây sử dụng thống nhất mã `UC01`–`UC35` như Mục 1.3 và 1.4; các vai trò `Mod`, `Admin`, `Super` kế thừa quyền thực hiện `UC35` từ tác nhân `User`.

```plantuml
@startuml DocShare_UseCase_Diagram
left to right direction
skinparam packageStyle rectangle

actor "Guest\n(Khách vãng lai)" as Guest
actor "User\n(Thành viên)" as User
actor "Moderator\n(Kiểm duyệt viên)" as Mod
actor "Administrator\n(Quản trị viên)" as Admin
actor "Superuser\n(Quản trị tối cao)" as Super

Guest <|-- User
User <|-- Mod
Mod <|-- Admin
Admin <|-- Super

rectangle "Hệ thống Quản lý và Chia sẻ Tài liệu DocShare" {
  package "Tài khoản & Hồ sơ" {
    usecase "UC01: Đăng ký tài khoản" as UC01
    usecase "UC02: Đăng nhập (Username/Email)" as UC02
    usecase "UC03: Đăng xuất (POST)" as UC03
    usecase "UC04–06: Quản lý hồ sơ & Đổi mật khẩu" as UC04_06
  }

  package "Tài liệu & Danh mục" {
    usecase "UC08: Duyệt danh mục hoạt động" as UC08
    usecase "UC09: Tìm kiếm & Lọc tài liệu công khai" as UC09
    usecase "UC10–11: Xem chi tiết & Tải xuống an toàn" as UC10_11
    usecase "UC12–15: Tải lên, Sửa & Xóa tài liệu cá nhân" as UC12_15
    usecase "Kiểm tra chữ ký tệp & UUID4" as UC_VAL
  }

  package "Cộng đồng, Thông báo & Thống kê cá nhân" {
    usecase "UC17–18: Yêu thích tài liệu" as UC17_18
    usecase "UC19: Bình luận (Tạo/Sửa/Xóa)" as UC19
    usecase "UC20: Đánh giá 1-5 sao" as UC20
    usecase "UC21–22: Gửi & Theo dõi báo cáo vi phạm" as UC21_22
    usecase "UC23–24: Xem & Đánh dấu đã đọc thông báo" as UC23_24
    usecase "UC35: Xem Thống kê tài liệu của tôi" as UC35
  }

  package "Kiểm duyệt & Quản trị" {
    usecase "UC25: Moderator Dashboard" as UC25
    usecase "UC26–27: Duyệt / Từ chối tài liệu" as UC26_27
    usecase "UC28: Ẩn / Khôi phục bình luận" as UC28
    usecase "UC29–30: Xử lý báo cáo vi phạm" as UC29_30
    usecase "UC31: Admin Dashboard (KPI & Biểu đồ)" as UC31
    usecase "UC32: Quản lý danh mục (CRUD & Bật/Tắt)" as UC32
    usecase "UC33–34: Quản lý User & Phân quyền (Admin)" as UC33_34
  }
}

Guest --> UC01
Guest --> UC02
Guest --> UC08
Guest --> UC09
Guest --> UC10_11

User --> UC03
User --> UC04_06
User --> UC12_15
User --> UC17_18
User --> UC19
User --> UC20
User --> UC21_22
User --> UC23_24
User --> UC35

UC12_15 ..> UC_VAL : <<include>>

Mod --> UC25
Mod --> UC26_27
Mod --> UC28
Mod --> UC29_30

Admin --> UC31
Admin --> UC32
Admin --> UC33_34

Super --> UC33_34
@enduml
```

---

## PHẦN 2 — SƠ ĐỒ ERD CHUẨN CROW'S FOOT (MYSQL 8.4)

### 2.1. Quy ước ký hiệu Crow's Foot sử dụng
- `||--o{`: Quan hệ **1 bắt buộc** sang **0 hoặc nhiều** (Khóa ngoại `NOT NULL`).
- `|o--o{`: Quan hệ **0 hoặc 1 (tùy chọn / nullable)** sang **0 hoặc nhiều** (Khóa ngoại `NULL=True`, ví dụ `user_id = NULL` khi Guest tải, `reviewed_by_id = NULL` trước khi kiểm duyệt, hoặc `document`/`comment` XOR trên `Report`).
- `PK` = Khóa chính (`BigAutoField`), `FK` = Khóa ngoại, `UK` = Ràng buộc duy nhất (`UNIQUE` / `UniqueConstraint`).

---

### 2.2. Sơ đồ ERD Nghiệp vụ Đầy đủ (9 Bảng Dữ liệu Thực tế)

```mermaid
erDiagram
    CUSTOM_USER ||--o{ DOCUMENT : "tải lên / uploader_id (PROTECT)"
    CUSTOM_USER |o--o{ DOCUMENT : "kiểm duyệt / reviewed_by_id (SET_NULL)"
    CUSTOM_USER |o--o{ DOWNLOAD : "thực hiện tải / user_id (SET_NULL, Guest=NULL)"
    CUSTOM_USER ||--o{ FAVORITE : "yêu thích / user_id (CASCADE)"
    CUSTOM_USER ||--o{ RATING : "đánh giá / user_id (PROTECT)"
    CUSTOM_USER ||--o{ COMMENT : "bình luận / user_id (PROTECT)"
    CUSTOM_USER ||--o{ REPORT : "gửi báo cáo / reporter_id (PROTECT)"
    CUSTOM_USER |o--o{ REPORT : "xử lý báo cáo / reviewed_by_id (SET_NULL)"
    CUSTOM_USER ||--o{ NOTIFICATION : "nhận thông báo / recipient_id (CASCADE)"
    CUSTOM_USER |o--o{ NOTIFICATION : "tác nhân gây ra / actor_id (SET_NULL)"

    CATEGORY ||--o{ DOCUMENT : "phân loại / category_id (PROTECT)"

    DOCUMENT ||--o{ DOWNLOAD : "được tải / document_id (CASCADE)"
    DOCUMENT ||--o{ FAVORITE : "được yêu thích / document_id (CASCADE)"
    DOCUMENT ||--o{ RATING : "được đánh giá / document_id (CASCADE)"
    DOCUMENT ||--o{ COMMENT : "có bình luận / document_id (CASCADE)"
    DOCUMENT |o--o{ REPORT : "bị báo cáo XOR / document_id (cascade_without_nulling)"
    DOCUMENT |o--o{ NOTIFICATION : "liên quan tới / related_document_id (SET_NULL)"

    COMMENT |o--o{ REPORT : "bị báo cáo XOR / comment_id (cascade_without_nulling)"
    REPORT |o--o{ NOTIFICATION : "liên quan tới / related_report_id (SET_NULL)"

    CUSTOM_USER {
        bigint id PK
        varchar username UK "Unique(150)"
        varchar email UK "Unique(254)"
        varchar password "PBKDF2-SHA256(128)"
        varchar full_name "Blank(150)"
        varchar avatar "ImageField nullable"
        longtext bio "Blank"
        bool is_active "Default True (Soft deactivation)"
        bool is_staff "Default False"
        bool is_superuser "Default False"
        datetime date_joined "Auto"
        datetime last_login "Nullable"
    }

    CATEGORY {
        bigint id PK
        varchar name UK "Unique(100)"
        varchar slug UK "Unique(120)"
        longtext description "Blank"
        varchar icon "Default bi-folder(50)"
        bool is_active "Default True"
        datetime created_at "Auto add"
        datetime updated_at "Auto update"
    }

    DOCUMENT {
        bigint id PK
        varchar title "Not Null(255)"
        varchar slug UK "UniqueConstraint(255)"
        longtext description "Blank"
        bigint category_id FK "PROTECT"
        bigint uploader_id FK "PROTECT"
        bigint reviewed_by_id FK "SET_NULL nullable"
        varchar file "PrivateDocumentStorage UUID4"
        varchar original_filename "Sanitized(255)"
        bigint file_size "Bytes <= 25MB"
        varchar file_extension "Whitelist(20)"
        varchar mime_type "Signature MIME(100)"
        varchar status "pending|approved|rejected"
        longtext rejection_reason "Blank"
        varchar visibility "public|private"
        int views_count "Default 0"
        int downloads_count "Default 0"
        datetime reviewed_at "Nullable"
        datetime created_at "Auto add"
        datetime updated_at "Auto update"
    }

    DOWNLOAD {
        bigint id PK
        bigint document_id FK "CASCADE"
        bigint user_id FK "SET_NULL nullable (Guest)"
        datetime downloaded_at "Auto add"
    }

    FAVORITE {
        bigint id PK
        bigint user_id FK "CASCADE + UK(user,doc)"
        bigint document_id FK "CASCADE + UK(user,doc)"
        datetime created_at "Auto add"
    }

    RATING {
        bigint id PK
        bigint user_id FK "PROTECT + UK(user,doc)"
        bigint document_id FK "CASCADE + UK(user,doc)"
        smallint score "Check 1..5"
        datetime created_at "Auto add"
        datetime updated_at "Auto update"
    }

    COMMENT {
        bigint id PK
        bigint user_id FK "PROTECT"
        bigint document_id FK "CASCADE"
        longtext content "Max 2000"
        bool is_visible "Default True (Soft hide)"
        datetime created_at "Auto add"
        datetime updated_at "Auto update"
    }

    REPORT {
        bigint id PK
        bigint reporter_id FK "PROTECT"
        bigint document_id FK "cascade_without_nulling (XOR)"
        bigint comment_id FK "cascade_without_nulling (XOR)"
        varchar reason "6 choices(50)"
        longtext description "Max 1000 blank"
        varchar status "pending|reviewing|resolved|dismissed"
        bigint reviewed_by_id FK "SET_NULL nullable"
        datetime reviewed_at "Nullable"
        longtext resolution_note "Max 1000 blank"
        datetime created_at "Auto add"
        datetime updated_at "Auto update"
    }

    NOTIFICATION {
        bigint id PK
        bigint recipient_id FK "CASCADE"
        bigint actor_id FK "SET_NULL nullable"
        varchar notification_type "7 choices(40)"
        varchar title "Max 200"
        longtext message "Max 1000"
        bool is_read "Default False"
        datetime created_at "Auto add"
        datetime read_at "Nullable"
        bigint related_document_id FK "SET_NULL nullable"
        bigint related_report_id FK "SET_NULL nullable"
    }
```

---

### 2.3. Sơ đồ ERD Phân hệ Phân quyền RBAC (Django Auth & `DashboardAccess`)

```mermaid
erDiagram
    CUSTOM_USER ||--o{ USER_GROUPS : "thuộc nhóm"
    AUTH_GROUP ||--o{ USER_GROUPS : "gán cho user"
    AUTH_GROUP ||--o{ GROUP_PERMISSIONS : "sở hữu quyền"
    AUTH_PERMISSION ||--o{ GROUP_PERMISSIONS : "cấp cho nhóm"
    CUSTOM_USER ||--o{ USER_PERMISSIONS : "quyền riêng"
    AUTH_PERMISSION ||--o{ USER_PERMISSIONS : "gán trực tiếp"
    DJANGO_CONTENT_TYPE ||--o{ AUTH_PERMISSION : "định nghĩa cho model"

    AUTH_GROUP {
        int id PK
        varchar name UK "Moderators | Administrators"
    }

    AUTH_PERMISSION {
        int id PK
        int content_type_id FK
        varchar codename "view_admin_dashboard | ..."
        varchar name
    }

    DJANGO_CONTENT_TYPE {
        int id PK
        varchar app_label "dashboard | documents | comments | ..."
        varchar model "dashboardaccess | document | ..."
    }

    USER_GROUPS {
        bigint id PK
        bigint customuser_id FK
        int group_id FK
    }

    GROUP_PERMISSIONS {
        bigint id PK
        int group_id FK
        int permission_id FK
    }

    USER_PERMISSIONS {
        bigint id PK
        bigint customuser_id FK
        int permission_id FK
    }
```

---

### 2.4. Bảng tổng hợp Ràng buộc Toàn vẹn, Chỉ mục & Chính sách Xóa

| Bảng | Khóa ngoại & `on_delete` | Ràng buộc Unique & Check | Chỉ mục (Indexes) |
| :--- | :--- | :--- | :--- |
| `accounts_customuser` | *(kế thừa `AbstractUser`)* | `username` UK, `email` UK | PK, `username`, `email` |
| `categories_category` | — | `name` UK, `slug` UK | `cat_slug_active_idx`, `cat_active_name_idx` |
| `documents_document` | `category` (`PROTECT`), `uploader` (`PROTECT`), `reviewed_by` (`SET_NULL`) | `unique_document_slug` (`slug`) | `doc_status_vis_created_idx`, `doc_cat_status_vis_idx`, `doc_uploader_created_idx`, `doc_created_at_idx` |
| `documents_download` | `document` (`CASCADE`), `user` (`SET_NULL`) | — | `dl_doc_at_idx`, `dl_user_at_idx`, `dl_downloaded_at_idx` |
| `documents_favorite` | `user` (`CASCADE`), `document` (`CASCADE`) | `unique_user_favorite` (`user`, `document`) | `fav_user_created_idx` |
| `documents_rating` | `user` (`PROTECT`), `document` (`CASCADE`) | `unique_user_document_rating` (`user`, `document`); `rating_score_range_1_5` (`1 <= score <= 5`) | `rating_doc_score_idx`, `rating_user_created_idx` |
| `comments_comment` | `user` (`PROTECT`), `document` (`CASCADE`) | Bảo vệ xóa qua `pre_delete` khi có Report mở (`ProtectedError`) | `cmt_doc_created_idx`, `cmt_user_created_idx`, `cmt_doc_vis_created_idx` |
| `documents_report` | `reporter` (`PROTECT`), `document` (`cascade_without_nulling`), `comment` (`cascade_without_nulling`), `reviewed_by` (`SET_NULL`) | `report_exactly_one_target` (`document` XOR `comment`); `unique_reporter_document_report`; `unique_reporter_comment_report` | `rep_status_created_idx`, `rep_reporter_created_idx`, `rep_document_idx`, `rep_comment_idx` |
| `notifications_notification` | `recipient` (`CASCADE`), `actor` (`SET_NULL`), `related_document` (`SET_NULL`), `related_report` (`SET_NULL`) | — | `notif_recip_read_idx`, `notif_recip_created_idx`, `notif_type_idx` |

---

### 2.5. Mã nguồn PlantUML ERD (Tùy chọn xuất ảnh Vector/PNG cho Word)

```plantuml
@startuml DocShare_ERD
hide circle
skinparam linetype ortho

entity "accounts_customuser" as user {
  *id : BIGINT <<PK>>
  --
  *username : VARCHAR(150) <<UK>>
  *email : VARCHAR(254) <<UK>>
  *password : VARCHAR(128)
  full_name : VARCHAR(150)
  avatar : VARCHAR(100)
  bio : LONGTEXT
  *is_active : BOOLEAN
  *is_staff : BOOLEAN
  *is_superuser : BOOLEAN
  *date_joined : DATETIME
  last_login : DATETIME
}

entity "categories_category" as cat {
  *id : BIGINT <<PK>>
  --
  *name : VARCHAR(100) <<UK>>
  *slug : VARCHAR(120) <<UK>>
  description : LONGTEXT
  icon : VARCHAR(50)
  *is_active : BOOLEAN
  *created_at : DATETIME
  *updated_at : DATETIME
}

entity "documents_document" as doc {
  *id : BIGINT <<PK>>
  --
  *category_id : BIGINT <<FK>>
  *uploader_id : BIGINT <<FK>>
  reviewed_by_id : BIGINT <<FK>>
  --
  *title : VARCHAR(255)
  *slug : VARCHAR(255) <<UK>>
  description : LONGTEXT
  *file : VARCHAR(100)
  *original_filename : VARCHAR(255)
  *file_size : BIGINT
  *file_extension : VARCHAR(20)
  *mime_type : VARCHAR(100)
  *status : VARCHAR(20)
  rejection_reason : LONGTEXT
  *visibility : VARCHAR(20)
  *views_count : INT
  *downloads_count : INT
  reviewed_at : DATETIME
  *created_at : DATETIME
  *updated_at : DATETIME
}

entity "documents_download" as dl {
  *id : BIGINT <<PK>>
  --
  *document_id : BIGINT <<FK>>
  user_id : BIGINT <<FK>>
  --
  *downloaded_at : DATETIME
}

entity "documents_favorite" as fav {
  *id : BIGINT <<PK>>
  --
  *user_id : BIGINT <<FK,UK>>
  *document_id : BIGINT <<FK,UK>>
  --
  *created_at : DATETIME
}

entity "documents_rating" as rate {
  *id : BIGINT <<PK>>
  --
  *user_id : BIGINT <<FK,UK>>
  *document_id : BIGINT <<FK,UK>>
  --
  *score : SMALLINT <<CHK 1..5>>
  *created_at : DATETIME
  *updated_at : DATETIME
}

entity "comments_comment" as cmt {
  *id : BIGINT <<PK>>
  --
  *user_id : BIGINT <<FK>>
  *document_id : BIGINT <<FK>>
  --
  *content : LONGTEXT
  *is_visible : BOOLEAN
  *created_at : DATETIME
  *updated_at : DATETIME
}

entity "documents_report" as rep {
  *id : BIGINT <<PK>>
  --
  *reporter_id : BIGINT <<FK>>
  document_id : BIGINT <<FK,XOR>>
  comment_id : BIGINT <<FK,XOR>>
  reviewed_by_id : BIGINT <<FK>>
  --
  *reason : VARCHAR(50)
  description : LONGTEXT
  *status : VARCHAR(20)
  reviewed_at : DATETIME
  resolution_note : LONGTEXT
  *created_at : DATETIME
  *updated_at : DATETIME
}

entity "notifications_notification" as notif {
  *id : BIGINT <<PK>>
  --
  *recipient_id : BIGINT <<FK>>
  actor_id : BIGINT <<FK>>
  related_document_id : BIGINT <<FK>>
  related_report_id : BIGINT <<FK>>
  --
  *notification_type : VARCHAR(40)
  *title : VARCHAR(200)
  *message : LONGTEXT
  *is_read : BOOLEAN
  *created_at : DATETIME
  read_at : DATETIME
}

cat ||--o{ doc : "PROTECT"
user ||--o{ doc : "uploader (PROTECT)"
user |o--o{ doc : "reviewed_by (SET_NULL)"
user |o--o{ dl : "SET_NULL (Guest=NULL)"
doc ||--o{ dl : "CASCADE"
user ||--o{ fav : "CASCADE"
doc ||--o{ fav : "CASCADE"
user ||--o{ rate : "PROTECT"
doc ||--o{ rate : "CASCADE"
user ||--o{ cmt : "PROTECT"
doc ||--o{ cmt : "CASCADE"
user ||--o{ rep : "reporter (PROTECT)"
user |o--o{ rep : "reviewed_by (SET_NULL)"
doc |o--o{ rep : "XOR (cascade_without_nulling)"
cmt |o--o{ rep : "XOR (cascade_without_nulling)"
user ||--o{ notif : "recipient (CASCADE)"
user |o--o{ notif : "actor (SET_NULL)"
doc |o--o{ notif : "SET_NULL"
rep |o--o{ notif : "SET_NULL"
@enduml
```
