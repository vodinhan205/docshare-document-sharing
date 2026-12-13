# TÀI LIỆU PHÂN TÍCH VÀ THIẾT KẾ HỆ THỐNG
## DỰ ÁN: WEBSITE QUẢN LÝ VÀ CHIA SẺ TÀI LIỆU (DOCUMENT SHARING SYSTEM)
### ĐỒ ÁN TỐT NGHIỆP CAO ĐẲNG CÔNG NGHỆ THÔNG TIN
### PHIÊN BẢN: 1.1 (CẬP NHẬT CHUẨN HÓA BẢO MẬT & PHÂN QUYỀN RBAC)

---

## 1. TỔNG QUAN HỆ THỐNG (SYSTEM OVERVIEW)

### 1.1. Mục tiêu dự án
Hệ thống "Website quản lý và chia sẻ tài liệu" được xây dựng nhằm cung cấp giải pháp lưu trữ, phân loại, tìm kiếm và chia sẻ tài liệu học tập, nghiên cứu và công việc một cách an toàn, thuận tiện, tối ưu hóa trải nghiệm người dùng và đảm bảo an toàn thông tin theo tiêu chuẩn chuyên nghiệp.

Hệ thống phục vụ 4 nhóm đối tượng:
1. **Khách vãng lai (Guest)**: Tìm kiếm tài liệu, xem thông tin và tải xuống các tài liệu công khai đã được phê duyệt (`status='approved'` & `visibility='public'`), đăng ký tài khoản mới.
2. **Người dùng đã đăng nhập (User)**: Quản lý thông tin cá nhân, tải lên tài liệu mới, quản lý tài liệu cá nhân, tải tài liệu hợp lệ, lưu tài liệu yêu thích, bình luận thảo luận và gửi báo cáo vi phạm.
3. **Người kiểm duyệt (Moderator)**: Được phân quyền qua Django Group `Moderators` để thực hiện kiểm duyệt tài liệu (phê duyệt, từ chối kèm lý do), kiểm duyệt bình luận và xử lý báo cáo vi phạm mà không có toàn quyền quản trị hệ thống.
4. **Quản trị viên (Admin & Superuser)**:
   - **Admin**: Thuộc nhóm `Administrators` (`is_staff=True`), quản trị danh mục, người dùng, báo cáo vi phạm và theo dõi Dashboard thống kê.
   - **Superuser**: Toàn quyền cấu hình và quản trị cao nhất trên nền tảng Django (`is_superuser=True`).

### 1.2. Môi trường và Công nghệ (Technology Stack)
- **Hệ điều hành**: Windows 10/11 64-bit.
- **Ngôn ngữ**: Python 3.12.
- **Web Framework**: Django 5.2 LTS (kiến trúc MVT - Model, View, Template).
- **Hệ quản trị CSDL**: MySQL 8.4 Server (bộ mã `utf8mb4`, collation `utf8mb4_unicode_ci`).
- **Database Driver**: `mysqlclient` 2.3.x.
- **Frontend**: HTML5, CSS3, Bootstrap 5.3, Bootstrap Icons, JavaScript (ES6 Vanilla).
- **Quản lý cấu hình**: `python-dotenv` (.env file cho bảo mật thông tin nhạy cảm).
- **Lưu trữ tệp an toàn**: Local File Storage với cơ chế mã hóa tên tệp bằng UUID4 (32 ký tự hex) chống trùng lặp và bảo vệ tuyệt đối không công khai đường dẫn trực tiếp.

---

## 2. KIẾN TRÚC HỆ THỐNG VÀ CẤU TRÚC ỨNG DỤNG DJANGO

Hệ thống được tổ chức theo mô hình module hóa cao, chia thành 5 Django apps chuyên biệt:

```
document_sharing/
│
├── config/                  # Thư mục cấu hình trung tâm của Django project
│   ├── __init__.py
│   ├── asgi.py
│   ├── settings.py          # Cấu hình chính (Auth, MySQL, Apps, Media, Static)
│   ├── urls.py              # Định tuyến cấp cao nhất (chỉ mở download view, không mở direct media docs)
│   └── wsgi.py
│
├── accounts/                # Phân hệ Quản lý tài khoản và Phân quyền
│   ├── models.py            # CustomUser model (kế thừa AbstractUser, email bắt buộc & unique)
│   ├── forms.py             # Form Đăng ký, Đăng nhập, Cập nhật hồ sơ, Đổi mật khẩu
│   ├── views.py             # Logic đăng ký, đăng nhập, hồ sơ, profile
│   ├── urls.py              # Routing cho accounts/
│   └── admin.py             # Tích hợp CustomUser vào Django Admin
│
├── categories/              # Phân hệ Danh mục tài liệu
│   ├── models.py            # Category model (slug, icon, mô tả, index tối ưu)
│   ├── views.py             # Danh sách danh mục, lọc tài liệu theo danh mục
│   ├── urls.py
│   └── admin.py
│
├── documents/               # Phân hệ Quản lý và Tải tài liệu
│   ├── models.py            # Document, Download, Favorite, Report models (Choices, Index, Constraints)
│   ├── forms.py             # Form tải lên, chỉnh sửa tài liệu, báo cáo vi phạm
│   ├── views.py             # Danh sách, chi tiết, upload, my documents, secure download
│   ├── validators.py        # Kiểm tra phần mở rộng, magic bytes, MIME, dung lượng tối đa 25MB
│   ├── utils.py             # Hàm sinh đường dẫn file UUID4 32 ký tự hex an toàn
│   ├── urls.py
│   └── admin.py
│
├── comments/                # Phân hệ Bình luận và Thảo luận
│   ├── models.py            # Comment model
│   ├── forms.py             # Form gửi bình luận
│   ├── views.py             # Logic tạo, xóa bình luận
│   └── urls.py
│
├── dashboard/               # Phân hệ Quản trị (Admin / Moderator Dashboard)
│   ├── views.py             # Thống kê tổng quan, duyệt tài liệu, quản lý User, Category, Report
│   ├── urls.py
│   └── forms.py             # Form phê duyệt / từ chối tài liệu kèm lý do
│
├── templates/               # Giao diện dùng chung (Django Templates + Bootstrap 5.3)
│   ├── base.html            # Khung HTML gốc (Navbar, Footer, Toast/Alerts)
│   ├── partials/            # Component dùng chung (_navbar, _footer, _messages, _pagination)
│   ├── accounts/            # Giao diện đăng nhập, đăng ký, profile, đổi mật khẩu
│   ├── documents/           # Giao diện danh sách, chi tiết, upload, tài liệu của tôi, yêu thích
│   ├── categories/          # Giao diện duyệt danh mục
│   └── dashboard/           # Giao diện thống kê, danh sách chờ duyệt, quản lý
│
├── static/                  # Tệp tĩnh: CSS tùy biến, JS, Icons
│   ├── css/
│   ├── js/
│   └── img/
│
├── media/                   # Public Media Storage: Chỉ chứa tệp công khai (ảnh đại diện avatars/)
│   └── avatars/
│
├── private_media/           # Private Media Storage: Tệp tài liệu riêng tư (KHÔNG có URL route công khai)
│   └── documents/           # Chỉ truy cập qua protected download view có kiểm tra quyền server-side
│
├── docs/                    # Tài liệu kỹ thuật dự án
├── .env.example             # Mẫu biến môi trường an toàn
├── .gitignore
├── requirements.txt         # Danh mục thư viện Python
└── manage.py
```

---

## 3. THIẾT KẾ CƠ SỞ DỮ LIỆU (DATABASE SCHEMA & ERD)

### 3.1. Thiết kế Chi tiết các Thực thể (Data Dictionary)

#### 1. Bảng `accounts_customuser` (Kế thừa `AbstractUser`)
Quản lý thông tin tài khoản người dùng trong hệ thống.
| Tên trường | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | BigAutoField | PK | Khóa chính |
| `username` | VarChar(150) | Unique, Not Null | Tên đăng nhập |
| `email` | VarChar(254) | Unique, Not Null, Blank=False | Địa chỉ Email (bắt buộc duy nhất) |
| `password` | VarChar(128) | Not Null | Mật khẩu băm chuẩn Django (PBKDF2 SHA256) |
| `full_name` | VarChar(150) | Blank=True | Họ và tên hiển thị |
| `avatar` | ImageField | Upload to avatars/%Y/%m/, Nullable | Ảnh đại diện |
| `bio` | Text | Blank=True | Tiểu sử / giới thiệu cá nhân |
| `is_active` | Boolean | Default True | Trạng thái tài khoản (vô hiệu hóa thay vì xóa dữ liệu) |
| `is_staff` | Boolean | Default False | Cho phép đăng nhập vào khu vực quản trị |
| `is_superuser`| Boolean | Default False | Quản trị viên tối cao có mọi quyền |
| `date_joined` | DateTime | Auto Now Add | Ngày đăng ký tài khoản |
| `last_login` | DateTime | Nullable | Thời điểm đăng nhập gần nhất |

**Chính sách vô hiệu hóa tài khoản (Account Deletion Policy)**:
- Khi người dùng hoặc quản trị viên yêu cầu đóng tài khoản, hệ thống chuyển trạng thái `is_active = False`.
- Tuyệt đối không xóa vật lý bản ghi tài khoản hoặc tự động xóa các `Document` mà tài khoản đó đã tải lên. Các tài liệu công khai đã được duyệt vẫn tiếp tục phục vụ cộng đồng.

#### 2. Bảng `categories_category`
Quản lý các danh mục phân loại tài liệu.
| Tên trường | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | BigAutoField | PK | Khóa chính |
| `name` | VarChar(100) | Unique, Not Null | Tên danh mục |
| `slug` | SlugField(120) | Unique, Not Null, Index | Slug URL thân thiện |
| `description`| Text | Blank=True | Mô tả danh mục |
| `icon` | VarChar(50) | Default 'bi-folder'| Icon hiển thị từ Bootstrap Icons |
| `is_active` | Boolean | Default True | Trạng thái hiển thị danh mục |
| `created_at` | DateTime | Auto Now Add | Ngày tạo |
| `updated_at` | DateTime | Auto Now | Ngày cập nhật cuối |

**Indexes & Ordering**:
- Meta ordering: `['name']`.
- Index: `models.Index(fields=['slug', 'is_active'])`.

#### 3. Bảng `documents_document`
Lưu trữ thông tin chi tiết và tệp tài liệu được tải lên.
| Tên trường | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | BigAutoField | PK | Khóa chính |
| `title` | VarChar(255) | Not Null | Tiêu đề tài liệu |
| `slug` | SlugField(255) | Unique, Not Null, Index | Slug định danh trên URL |
| `description`| Text | Blank=True | Tóm tắt / mô tả tài liệu |
| `category_id`| BigInt | FK -> Category (on_delete=PROTECT) | Danh mục (không cho xóa danh mục khi có tài liệu) |
| `uploader_id`| BigInt | FK -> CustomUser (on_delete=PROTECT / SET_NULL, Nullable) | Người đăng tải (bảo toàn khi vô hiệu hóa tài khoản) |
| `file` | FileField | Upload to document_file_path, Not Null | Tệp vật lý lưu với tên UUID4 32 ký tự hex |
| `original_filename`| VarChar(255)| Not Null | Tên tệp gốc an toàn phục vụ khi tải về |
| `file_size` | BigInt | Not Null | Dung lượng tệp tính bằng Bytes (tối đa 25MB) |
| `file_extension` | VarChar(20) | Not Null | Đuôi mở rộng (.pdf, .docx, .xlsx, .pptx, v.v.) |
| `mime_type` | VarChar(100) | Not Null | MIME type xác định bởi hệ thống qua file signature |
| `status` | VarChar(20) | Choices, Default 'pending' | `pending` (Chờ duyệt), `approved` (Đã duyệt), `rejected` (Từ chối) |
| `rejection_reason`| Text | Blank=True | Lý do từ chối nếu không được duyệt |
| `visibility` | VarChar(20) | Choices, Default 'public' | `public` (Công khai), `private` (Riêng tư) |
| `views_count`| PositiveInt | Default 0 | Số lượt xem chi tiết |
| `downloads_count`| PositiveInt | Default 0 | Số lượt tải thành công |
| `created_at` | DateTime | Auto Now Add | Thời điểm upload |
| `updated_at` | DateTime | Auto Now | Thời điểm cập nhật cuối |

**Indexes & Ordering**:
- Meta ordering: `['-created_at']`.
- Indexes:
  - `models.Index(fields=['status', 'visibility', '-created_at'])` (Tối ưu trang chủ & danh sách công khai).
  - `models.Index(fields=['category', 'status', 'visibility'])` (Tối ưu lọc danh mục).
  - `models.Index(fields=['uploader', '-created_at'])` (Tối ưu trang tài liệu của tôi).

#### 4. Bảng `documents_download`
Ghi lại nhật ký các lượt tải xuống nhằm phục vụ thống kê và theo dõi lịch sử.
| Tên trường | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | BigAutoField | PK | Khóa chính |
| `document_id`| BigInt | FK -> Document (CASCADE) | Tài liệu được tải |
| `user_id` | BigInt | FK -> CustomUser (SET_NULL, Nullable, Blank=True) | Người tải (NULL nếu là Guest) |
| `ip_address` | GenericIPAddress | Nullable, Blank=True | Địa chỉ IP người tải |
| `user_agent` | VarChar(255) | Blank=True | Thông tin trình duyệt / thiết bị |
| `downloaded_at` | DateTime | Auto Now Add | Thời điểm thực hiện tải |

**Chính sách tải xuống của Guest**:
- Khách vãng lai (Guest) **được phép tải xuống trực tiếp** các tài liệu công khai đã phê duyệt (`status='approved'` và `visibility='public'`).
- Không bắt buộc Guest phải đăng nhập mới được tải.
- Khi Guest tải, bản ghi `Download` lưu `user = NULL`, ghi nhận `ip_address` và `user_agent` để phục vụ thống kê lưu lượng.

**Indexes & Ordering**:
- Meta ordering: `['-downloaded_at']`.
- Indexes:
  - `models.Index(fields=['document', '-downloaded_at'])`.
  - `models.Index(fields=['user', '-downloaded_at'])`.

#### 5. Bảng `documents_favorite`
Lưu trữ danh sách tài liệu yêu thích của người dùng.
| Tên trường | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | BigAutoField | PK | Khóa chính |
| `user_id` | BigInt | FK -> CustomUser (CASCADE) | Người dùng yêu thích |
| `document_id`| BigInt | FK -> Document (CASCADE) | Tài liệu được yêu thích |
| `created_at` | DateTime | Auto Now Add | Thời điểm đánh dấu |

**Ràng buộc & Ordering**:
- Meta ordering: `['-created_at']`.
- Ràng buộc duy nhất: `UniqueConstraint(fields=['user', 'document'], name='unique_user_favorite')`.

#### 6. Bảng `comments_comment`
Quản lý các bình luận thảo luận dưới tài liệu.
| Tên trường | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | BigAutoField | PK | Khóa chính |
| `document_id`| BigInt | FK -> Document (CASCADE) | Thuộc tài liệu nào |
| `user_id` | BigInt | FK -> CustomUser (CASCADE) | Người gửi bình luận |
| `content` | Text | Not Null | Nội dung bình luận |
| `is_active` | Boolean | Default True | Trạng thái hiển thị (dùng khi ẩn bình luận vi phạm) |
| `created_at` | DateTime | Auto Now Add | Thời điểm gửi |
| `updated_at` | DateTime | Auto Now | Thời điểm sửa |

**Indexes & Ordering**:
- Meta ordering: `['-created_at']`.
- Index: `models.Index(fields=['document', 'is_active', '-created_at'])`.

#### 7. Bảng `documents_report`
Phân hệ tiếp nhận và giải quyết phản ánh vi phạm bản quyền / nội dung xấu.
| Tên trường | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | BigAutoField | PK | Khóa chính |
| `document_id`| BigInt | FK -> Document (CASCADE) | Tài liệu bị phản ánh |
| `reporter_id`| BigInt | FK -> CustomUser (CASCADE) | Người gửi báo cáo |
| `reason` | VarChar(50) | Choices, Not Null | copyright, inappropriate, spam, other |
| `description`| Text | Blank=True | Mô tả chi tiết vi phạm |
| `status` | VarChar(20) | Choices, Default 'pending' | `pending` (Chờ xử lý), `resolved` (Đã xử lý), `dismissed` (Bỏ qua) |
| `admin_note` | Text | Blank=True | Ghi chú xử lý của Quản trị viên / Kiểm duyệt viên |
| `created_at` | DateTime | Auto Now Add | Thời điểm báo cáo |
| `resolved_at`| DateTime | Nullable, Blank=True | Thời điểm xử lý xong |

**Indexes & Ordering**:
- Meta ordering: `['-created_at']`.
- Index: `models.Index(fields=['status', '-created_at'])`.

---

### 3.2. Sơ đồ Quan hệ Thực thể (Entity Relationship Diagram - ERD)

```mermaid
erDiagram
    CUSTOM_USER ||--o{ DOCUMENT : "uploads"
    CUSTOM_USER ||--o{ DOWNLOAD : "downloads"
    CUSTOM_USER ||--o{ FAVORITE : "bookmarks"
    CUSTOM_USER ||--o{ COMMENT : "writes"
    CUSTOM_USER ||--o{ REPORT : "submits"
    
    CATEGORY ||--o{ DOCUMENT : "categorizes"
    
    DOCUMENT ||--o{ DOWNLOAD : "has"
    DOCUMENT ||--o{ FAVORITE : "favorited_by"
    DOCUMENT ||--o{ COMMENT : "receives"
    DOCUMENT ||--o{ REPORT : "reported_by"

    CUSTOM_USER {
        bigint id PK
        varchar username UK
        varchar email UK "Bắt buộc & Unique"
        varchar password "PBKDF2 SHA256"
        varchar full_name
        varchar avatar
        text bio
        boolean is_active "Soft deactivation"
        boolean is_staff
        boolean is_superuser
        datetime date_joined
    }

    CATEGORY {
        bigint id PK
        varchar name UK
        varchar slug UK "Indexed"
        text description
        varchar icon
        boolean is_active
        datetime created_at
    }

    DOCUMENT {
        bigint id PK
        varchar title
        varchar slug UK "Indexed"
        text description
        bigint category_id FK "PROTECT"
        bigint uploader_id FK "PROTECT / SET_NULL"
        varchar file "UUID4 32 hex chars"
        varchar original_filename "Sanitized display name"
        bigint file_size "<= 25MB"
        varchar file_extension
        varchar mime_type "Verified via signature"
        varchar status "pending | approved | rejected"
        text rejection_reason
        varchar visibility "public | private"
        int views_count
        int downloads_count
        datetime created_at "Indexed"
    }

    DOWNLOAD {
        bigint id PK
        bigint document_id FK "CASCADE"
        bigint user_id FK "SET_NULL (Nullable for Guest)"
        varchar ip_address
        varchar user_agent
        datetime downloaded_at "Indexed"
    }

    FAVORITE {
        bigint id PK
        bigint user_id FK "CASCADE"
        bigint document_id FK "CASCADE"
        datetime created_at
    }

    COMMENT {
        bigint id PK
        bigint document_id FK "CASCADE"
        bigint user_id FK "CASCADE"
        text content
        boolean is_active
        datetime created_at
    }

    REPORT {
        bigint id PK
        bigint document_id FK "CASCADE"
        bigint reporter_id FK "CASCADE"
        varchar reason
        text description
        varchar status "pending | resolved | dismissed"
        text admin_note
        datetime created_at
    }
```

---

## 4. MA TRẬN PHÂN QUYỀN VÀ TRUY CẬP TÀI LIỆU (AUTHORIZATION & RBAC)

### 4.1. Quy tắc Phân quyền Xem & Tải Tài liệu (Document Visibility Matrix)

Mọi yêu cầu truy cập chi tiết (`detail`), tải xuống (`download`), chỉnh sửa (`edit`), xóa (`delete`) đều phải được thẩm định nghiêm ngặt tại **Server-Side**, không phụ thuộc vào trạng thái ẩn/hiện nút trên giao diện.

| Trạng thái Tài liệu (`status` + `visibility`) | Khách vãng lai (Guest) | Thành viên khác (Other User) | Người tải lên (Uploader) | Moderator / Admin / Superuser |
| :--- | :---: | :---: | :---: | :---: |
| **Public + Approved** | Xem & Tải ✔ | Xem & Tải ✔ | Xem & Tải ✔ | Xem & Tải ✔ |
| **Private + Approved** | Cấm ✖ (404/403) | Cấm ✖ (404/403) | Xem & Tải ✔ | Xem & Tải ✔ |
| **Bất kỳ + Pending** (Chờ duyệt) | Cấm ✖ (404/403) | Cấm ✖ (404/403) | Xem & Tải ✔ | Xem & Tải ✔ |
| **Bất kỳ + Rejected** (Từ chối) | Cấm ✖ (404/403) | Cấm ✖ (404/403) | Xem & Tải ✔ | Xem & Tải ✔ |

> [!WARNING]
> Tuyệt đối không cho phép tài liệu `private` bị tải bởi người dùng khác chỉ vì tài liệu đó đã được `approved`. Tính riêng tư luôn được ưu tiên bảo vệ.

### 4.2. Hệ thống Phân quyền Vai trò (RBAC Architecture)

Hệ thống sử dụng cơ chế **Django Groups and Permissions**, phân biệt rõ 4 cấp độ:

```
+--------------------------------------------------------------------------+
| Superuser (is_superuser=True): Toàn quyền quản trị hệ thống Django      |
+--------------------------------------------------------------------------+
      |
      v
+--------------------------------------------------------------------------+
| Admin (Group 'Administrators', is_staff=True): Quản trị người dùng,     |
| danh mục, cấu hình hệ thống, duyệt tài liệu và xử lý báo cáo vi phạm     |
+--------------------------------------------------------------------------+
      |
      v
+--------------------------------------------------------------------------+
| Moderator (Group 'Moderators', is_staff=False/True): Được cấp các quyền |
| cụ thể: can_moderate_documents, change_document, delete_comment          |
+--------------------------------------------------------------------------+
      |
      v
+--------------------------------------------------------------------------+
| User (Thành viên xác thực): Upload, quản lý tệp cá nhân, favorite,     |
| comment, report, download tài liệu hợp lệ                                |
+--------------------------------------------------------------------------+
      |
      v
+--------------------------------------------------------------------------+
| Guest: Tìm kiếm, xem chi tiết và tải tài liệu Public + Approved, đăng ký |
+--------------------------------------------------------------------------+
```

- Không dùng `is_staff` làm điều kiện duy nhất để cấp toàn bộ quyền nghiệp vụ.
- Kiểm tra quyền nghiệp vụ bằng `request.user.has_perm('app_label.permission_codename')`.

---

## 5. QUY TRÌNH NGHIỆP VỤ & BẢO MẬT TỆP (FILE SECURITY & FLOWS)

### 5.1. Tiêu chuẩn Bảo mật Tệp Upload & Lưu trữ
1. **Tên tệp lưu trữ**:
   - Sử dụng chuỗi UUID4 ngẫu nhiên đầy đủ 32 ký tự hex: `uuid.uuid4().hex + ext`.
   - Tuyệt đối không dùng tên tệp người dùng cung cấp để tạo đường dẫn lưu trữ trực tiếp trên máy chủ.
   - `original_filename` được làm sạch (chỉ giữ ký tự an toàn) và chỉ dùng để ghi tiêu đề gợi ý tải về trong `Content-Disposition`.
2. **Xác thực định dạng & Chữ ký tệp (Magic Bytes Validation)**:
   - Whitelist phần mở rộng: `.pdf`, `.doc`, `.docx`, `.xls`, `.xlsx`, `.ppt`, `.pptx`, `.txt`, `.zip`, `.rar`.
   - **Không tin cậy MIME-type từ trình duyệt** (dễ bị giả mạo qua HTTP header).
   - **Không dùng thư viện `mimetypes` đơn thuần** vì nó chỉ đoán dựa trên đuôi mở rộng.
   - Kiểm tra trực tiếp chữ ký nhị phân (Magic Bytes / Header signatures) của tệp:
     - PDF: bắt đầu bằng `%PDF-` (`25 50 44 46 2D`).
     - DOCX / XLSX / PPTX / ZIP: bắt đầu bằng `PK\x03\x04` (`50 4B 03 04`).
     - DOC / XLS / PPT (OLE2 compound document): bắt đầu bằng `\xD0\xCF\x11\xE0` (`D0 CF 11 E0`).
     - RAR: bắt đầu bằng `Rar!\x1A\x07` (`52 61 72 21 1A 07`).
     - TXT: kiểm tra định dạng plain text / UTF-8 không chứa byte thực thi hoặc ký tự nhị phân nguy hiểm.
   - Từ chối ngay lập tức mọi file thực thi hoặc script: `.exe`, `.bat`, `.cmd`, `.sh`, `.php`, `.py`, `.js`, `.vbs`, `.msi`.
3. **Giới hạn dung lượng**:
   - Dung lượng tối đa: **25 MB** (`25 * 1024 * 1024` bytes).
4. **Bảo vệ đường dẫn tải xuống (Protected File Delivery)**:
   - Thư mục lưu tệp `media/documents/` **không được cấu hình route tĩnh công khai** trên web server hay trong `urls.py`. Người dùng không thể gõ URL trực tiếp để tải file mà không qua kiểm tra.
   - Toàn bộ việc tải file thực hiện thông qua View chuyên biệt:
     - Kiểm tra quyền truy cập Server-Side.
     - Sử dụng `FileResponse(file_handle, as_attachment=True, filename=safe_original_name)`.
     - Header bảo mật: `Content-Disposition: attachment; filename="..."` và `X-Content-Type-Options: nosniff`.
     - Ghi nhận lịch sử tải vào bảng `Download` và tăng `downloads_count`.

---

## 6. SƠ ĐỒ TUẦN TỰ NGHIỆP VỤ (SEQUENCE DIAGRAMS)

### 6.1. Quy trình Upload và Kiểm duyệt Tài liệu

```mermaid
sequenceDiagram
    autonumber
    actor U as Người dùng (User)
    participant V as View & Advanced Validator
    participant FS as Local Storage (Protected)
    participant DB as MySQL Database
    actor M as Moderator / Admin

    U->>V: Gửi Form Upload (Tệp, Tiêu đề, Danh mục, Chế độ xem)
    Note over V: Kiểm tra Extension + Magic Bytes + Dung lượng <= 25MB
    alt Tệp không hợp lệ hoặc chứa mã độc
        V-->>U: Trả về thông báo lỗi chi tiết trên form
    else Hợp lệ
        V->>FS: Băm tên file bằng UUID4 (32 hex) -> documents/%Y/%m/<uuid4>.ext
        V->>DB: Tạo Document mới (status='pending', uploader=user, original_filename=safe_name)
        DB-->>V: Đã lưu bản ghi
        V-->>U: Thông báo "Tài liệu đã được gửi, đang chờ kiểm duyệt"
    end

    M->>V: Truy cập Dashboard kiểm duyệt
    V->>DB: Truy vấn Document có status='pending'
    DB-->>V: Trả về danh sách chờ
    V-->>M: Hiển thị giao diện kiểm duyệt

    alt Phê duyệt (Approve)
        M->>V: Chọn Phê duyệt
        V->>DB: Cập nhật status='approved', rejection_reason=''
        V-->>M: Thông báo duyệt thành công
    else Từ chối (Reject)
        M->>V: Chọn Từ chối và nhập lý do
        V->>DB: Cập nhật status='rejected', rejection_reason=lý do
        V-->>M: Đã cập nhật trạng thái từ chối
    end
```

### 6.2. Quy trình Tải xuống An toàn (Secure Download Sequence)

```mermaid
sequenceDiagram
    autonumber
    actor C as Khách (Guest) hoặc Người dùng (User)
    participant S as Secure Download View
    participant DB as MySQL Database
    participant FS as Protected File Storage

    C->>S: Click tải xuống: /documents/<slug>/download/
    S->>DB: Tìm kiếm Document theo slug
    alt Tài liệu không tồn tại
        S-->>C: Trả về HTTP 404 Not Found
    else Tài liệu tồn tại
        Note over S: Kiểm tra quyền Server-Side:<br/>1. (status == 'approved' AND visibility == 'public') -> Cho phép<br/>2. Hoặc user.is_authenticated AND (user == uploader OR user có quyền duyệt) -> Cho phép<br/>3. Trường hợp khác -> Chặn
        alt Không thỏa mãn điều kiện quyền
            S-->>C: Trả về HTTP 403 Forbidden (Không có quyền truy cập tài liệu này)
        else Thỏa mãn điều kiện
            S->>DB: Tăng downloads_count + 1
            S->>DB: Tạo Download log (user=request.user hoặc NULL nếu Guest, ip, user_agent)
            S->>FS: Mở tệp nhị phân
            S-->>C: Trả về FileResponse(attachment, filename=safe_name, X-Content-Type-Options: nosniff)
        end
    end
```

---

## 7. KẾ HOẠCH TRIỂN KHAI 9 GIAI ĐOẠN

- **PHASE 1**: Phân tích yêu cầu, thiết kế kiến trúc, Use Cases, RBAC, Data Dictionary và ERD *(Đã hoàn thiện & chuẩn hóa v1.1)*.
- **PHASE 2 (Đang tiến hành)**: Cấu hình Git, `.env`, kết nối MySQL 8.4, cấu hình Django settings, Custom User Model, Base Bootstrap 5 templates, Migrations ban đầu và Unit Tests.
- **PHASE 3**: Hoàn thiện app `accounts`: Custom User Model, Authentication (Đăng ký, Đăng nhập, Đổi mật khẩu), Profile Management, Phân quyền Groups & Permissions.
- **PHASE 4**: Hoàn thiện app `categories` và `documents`: Upload tài liệu an toàn, danh sách, chi tiết, quản lý tài liệu cá nhân.
- **PHASE 5**: Triển khai tìm kiếm nâng cao, bộ lọc danh mục, lượt tải an toàn (Guest & User), yêu thích (`Favorite`) và bình luận (`Comment`).
- **PHASE 6**: Hoàn thiện app `dashboard`: Thống kê tổng quan, kiểm duyệt tài liệu (Approve/Reject), quản lý User, Category, Báo cáo vi phạm.
- **PHASE 7**: Tối ưu giao diện Bootstrap 5: Responsive toàn diện Mobile/Tablet/Desktop, UI trực quan, Toast message, Pagination.
- **PHASE 8**: Tích hợp toàn diện, kiểm thử Unit Tests, kiểm tra bảo mật (CSRF, XSS, IDOR, MIME/Magic Bytes), sửa lỗi.
- **PHASE 9**: Hoàn thiện tài liệu đồ án, README.md, hướng dẫn cài đặt và báo cáo đồ án tốt nghiệp.

---

## 8. CẬP NHẬT THIẾT KẾ PHASE 4A — MODELS VÀ PRIVATE DOCUMENT STORAGE

### 8.1. Tách biệt Public Media và Private Document Storage
- **Public Storage (`MEDIA_ROOT = BASE_DIR / 'media'`)**: Dùng cho ảnh đại diện người dùng (`avatars/%Y/%m/`), phục vụ qua `MEDIA_URL = '/media/'` trong môi trường phát triển.
- **Private Storage (`PRIVATE_MEDIA_ROOT = BASE_DIR / 'private_media'`)**: Dùng riêng cho tệp tài liệu (`documents/%Y/%m/<UUID4_HEX>.<ext>`) thông qua `PrivateDocumentStorage(FileSystemStorage)` với `base_url=None`.
- Hàm `PrivateDocumentStorage.url()` chủ động ném `ValueError` để ngăn chặn mọi thao tác vô tình sinh URL công khai từ `document.file.url`.
- `PRIVATE_MEDIA_ROOT` tuyệt đối không được khai báo trong `config/urls.py` hoặc phục vụ qua `static()`.
- Lưu ý: Lưu trữ riêng tư trên đĩa giúp ngăn chặn truy cập trực tiếp qua Web Server, không đồng nghĩa với mã hóa dữ liệu trên đĩa (encryption at rest). Kiểm soát quyền truy cập ở mức ứng dụng sẽ được thực hiện tại `DocumentDownloadView` ở Phase 4B/4C.

### 8.2. Chuẩn hóa Quan hệ & Ràng buộc Dữ liệu Phase 4A
- **`Category` (`categories_category`)**: `name` (unique, chuẩn hóa khoảng trắng), `slug` (unique, hỗ trợ chuyển ngữ tiếng Việt `đ -> d`), `description`, `icon`, `is_active`, `created_at`, `updated_at`.
- **`Document` (`documents_document`)**:
  - `category`: `ForeignKey(Category, on_delete=models.PROTECT)` — bảo toàn tài liệu, không cho phép xóa danh mục đang chứa tài liệu.
  - `uploader`: `ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)` — nhất quán với chính sách *soft deactivation* (`is_active=False`), không xóa vật lý người dùng đã có tài liệu.
  - `status`: mặc định `'pending'`, không tự động `'approved'`.
  - `visibility`: `'public'` hoặc `'private'`.
  - `original_filename`: được làm sạch ký tự điều khiển (`\r`, `\n`, `\0`), loại bỏ thành phần thư mục và path traversal (`..`), chỉ dùng làm metadata hiển thị / `Content-Disposition`.
- **Giới hạn của Signature-based File Validation**: Việc kiểm tra phần mở rộng, dung lượng `<= 25 MB`, magic bytes và cấu trúc OOXML/ZIP giúp ngăn chặn giả mạo định dạng và tệp thực thi đổi tên, nhưng **không** chứng minh tuyệt đối tệp hoàn toàn sạch mã độc (như macro độc hại hoặc payload ẩn bên trong cấu trúc hợp lệ).

---

## 9. CẬP NHẬT THIẾT KẾ PHASE 6 — DASHBOARD & NOTIFICATIONS

- **Phân hệ `notifications`**: Bổ sung model `Notification` lưu trữ thông báo cá nhân (`recipient`, `actor`, `notification_type`, `title`, `message`, `is_read`, `created_at`, `read_at`, `related_document`, `related_report`) cùng các sự kiện `transaction.on_commit()` sau khi kiểm duyệt tài liệu, xử lý báo cáo vi phạm hoặc ẩn/khôi phục bình luận thành công (không tự thông báo cho chính `actor`, không trùng lặp khi trạng thái không đổi).
- **Phân quyền Dashboard (`dashboard.DashboardAccess`)**: Khai báo hai permission tường minh `dashboard.view_admin_dashboard` (cấp cho `Administrators`) và `dashboard.view_moderator_dashboard` (cấp cho `Moderators` và `Administrators`) qua lệnh `setup_roles`.
- **Dashboard Routes**: `/dashboard/admin/` (KPI ORM, 4 biểu đồ 30 ngày & phân loại theo múi giờ `Asia/Ho_Chi_Minh`) và `/dashboard/moderator/` (hàng đợi tài liệu chờ duyệt, báo cáo Pending/Reviewing, bình luận ẩn và lịch sử kiểm duyệt gần đây).

