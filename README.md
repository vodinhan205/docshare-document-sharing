# DocShare — Website Quản lý và Chia sẻ Tài liệu

**DocShare** là hệ thống web quản lý, lưu trữ, kiểm duyệt và chia sẻ tài liệu học tập được xây dựng bằng **Django 5.2 LTS** và **MySQL 8.4**, áp dụng kiến trúc MVT (Model–View–Template), phân quyền RBAC theo nhóm/quyền tường minh và cơ chế lưu trữ tệp riêng tư (`PrivateDocumentStorage`) tách biệt hoàn toàn khỏi tệp công khai.

---

## 1. Tính năng chính

- **Quản lý tài khoản & Phân quyền (RBAC)**: Đăng ký, đăng nhập (username hoặc email), hồ sơ cá nhân kèm ảnh đại diện, đổi mật khẩu giữ phiên, khóa tài khoản mềm (`is_active=False`), nhóm quyền `Moderators` (7 permissions) và `Administrators` (12 permissions) cấu hình idempotent qua `setup_roles`, cùng kiểm soát đặc quyền nghiêm ngặt trong Django Admin.
- **Quản lý Danh mục (`categories`)**: Duyệt danh mục hoạt động công khai; tạo, sửa và bật/tắt danh mục (`is_active`) dành cho `Administrators` / `Superuser`.
- **Quản lý Tài liệu (`documents`)**: Tải lên tệp tối đa `25 MB` (hỗ trợ PDF, DOC/DOCX, XLS/XLSX, PPT/PPTX, TXT, ZIP, RAR) với kiểm tra phần mở rộng, dung lượng, MIME và magic bytes; lưu trữ ngoài URL công khai trong `private_media/` với tên tệp UUID4 32 ký tự hex; chỉnh sửa/xóa tài liệu cá nhân (tự động đưa tài liệu đã duyệt về trạng thái `Chờ duyệt` khi sửa nội dung chính).
- **Tìm kiếm, Lọc & Tải xuống an toàn**: Tìm kiếm toàn văn theo tiêu đề/mô tả/tên tệp gốc, lọc theo danh mục, định dạng và tiêu chí sắp xếp; tải xuống qua Protected Download View (`FileResponse`, `X-Content-Type-Options: nosniff`) có ghi nhận bảng `Download` (hỗ trợ cả Khách cho tài liệu `Public + Approved`).
- **Tương tác cộng đồng**: Yêu thích tài liệu (`Favorite`), bình luận thảo luận (`Comment` hỗ trợ sửa/xóa của tác giả và ẩn/khôi phục kiểm duyệt), đánh giá 1–5 sao (`Rating` tính trung bình bằng ORM), gửi và theo dõi báo cáo vi phạm (`Report` cho tài liệu hoặc bình luận).
- **Bảo vệ toàn vẹn dữ liệu báo cáo**: Cấm xóa `Document` và `Comment` đang có báo cáo ở trạng thái `Chờ xử lý` (`pending`) hoặc `Đang xem xét` (`reviewing`) trên mọi đường xóa (`Model.delete()`, `QuerySet.delete()`, cascade deletion, Django Admin bulk delete) bằng `pre_delete` signals và `cascade_without_nulling`.
- **Thông báo, Thống kê cá nhân & Dashboards**: Trung tâm thông báo cá nhân (`/notifications/`) kích hoạt qua `transaction.on_commit()`, chuông thông báo trên thanh điều hướng; trang **Thống kê tài liệu của tôi** (`/dashboard/my-statistics/`) cho mọi người dùng đã đăng nhập theo dõi lượt xem, yêu thích hiện tại, bình luận hiển thị, đánh giá, tương tác và lượt tải của riêng tài liệu mình tải lên; **Moderator Dashboard** (`/dashboard/moderator/`) và **Admin Dashboard** (`/dashboard/admin/`) tổng hợp KPI + biểu đồ 30 ngày theo múi giờ `Asia/Ho_Chi_Minh`.

---

## 2. Công nghệ sử dụng

- **Ngôn ngữ & Framework**: Python 3.12 · Django 5.2 LTS
- **Cơ sở dữ liệu**: MySQL 8.4 Server (`utf8mb4`, `mysqlclient>=2.3.0`)
- **Xử lý ảnh & cấu hình**: Pillow (`>=11.0.0`), `python-dotenv`, `tzdata`
- **Giao diện**: Bootstrap 5.3.3, Bootstrap Icons, HTML5/CSS3, JavaScript ES6 Vanilla, Chart.js 4.4 (CDN, có fallback bảng số liệu khi ngoại tuyến)
- **Môi trường phát triển mục tiêu**: Windows 10/11 64-bit

---

## 3. Kiến trúc & Cấu trúc thư mục

```text
document_sharing/
├── config/                     # Cấu hình trung tâm (settings.py, urls.py, wsgi.py, asgi.py)
├── accounts/                   # CustomUser, đăng ký/đăng nhập/hồ sơ, Django Admin hardening, setup_roles
├── categories/                 # Category model, duyệt công khai và quản trị danh mục
├── documents/                  # Document, Download, Favorite, Rating, Report, Storage, Validators, Moderation
├── comments/                   # Comment model, CRUD bình luận, ẩn/khôi phục kiểm duyệt & pre_delete signal
├── notifications/              # Notification model, services (on_commit), context processor & views
├── dashboard/                  # DashboardAccess permissions, Admin/Moderator Dashboards, Thống kê cá nhân & seed_demo_data
├── templates/                  # Giao diện Bootstrap 5.3 kế thừa base.html (tiếng Việt)
├── static/                     # Tệp tĩnh CSS/JS tùy biến
├── media/                      # Public storage cho ảnh đại diện (không track trong Git)
├── private_media/              # Private storage cho tài liệu tải lên (không public URL, không track Git)
├── docs/                       # Tài liệu phân tích, thiết kế, hướng dẫn & báo cáo kiểm thử
├── .env.example                # Mẫu biến môi trường (tạo thành .env khi cài đặt)
├── .gitignore
├── requirements.txt
└── manage.py
```

---

## 4. Yêu cầu cài đặt & Hướng dẫn nhanh trên Windows 10

### Điều kiện tiên quyết
- Python `3.12` (kèm `pip` và `venv`)
- MySQL Server `8.4` đang chạy trên cổng `3306`
- Git (tùy chọn nếu clone mã nguồn)

### Các bước cài đặt (PowerShell)

1. **Tạo và kích hoạt môi trường ảo `.venv`**:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
2. **Cài đặt thư viện phụ thuộc**:
   ```powershell
   pip install -r requirements.txt
   ```
3. **Chuẩn bị cơ sở dữ liệu MySQL 8.4** (trên MySQL client với tài khoản quản trị MySQL):
   ```sql
   CREATE DATABASE document_sharing CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   CREATE USER 'document_user'@'localhost' IDENTIFIED BY '<MAT_KHAU_MYSQL_MANH>';
   GRANT ALL PRIVILEGES ON document_sharing.* TO 'document_user'@'localhost';
   GRANT ALL PRIVILEGES ON test_document_sharing.* TO 'document_user'@'localhost';
   FLUSH PRIVILEGES;
   ```
   *(Lưu ý: Quyền trên `test_document_sharing.*` cần thiết để Django chạy automated tests trên MySQL.)*
4. **Tạo tệp `.env`** từ `.env.example` và điền giá trị thực tế:
   ```ini
   SECRET_KEY=<CHUOI_BI_MAT_NGẪU_NHIEN_DAI>
   DEBUG=True
   ALLOWED_HOSTS=localhost,127.0.0.1
   DB_NAME=document_sharing
   DB_USER=document_user
   DB_PASSWORD=<MAT_KHAU_MYSQL_MANH>
   DB_HOST=localhost
   DB_PORT=3306
   ```
5. **Chạy migration, khởi tạo nhóm quyền và tạo Superuser**:
   ```powershell
   .\.venv\Scripts\python.exe manage.py migrate
   .\.venv\Scripts\python.exe manage.py setup_roles
   .\.venv\Scripts\python.exe manage.py createsuperuser
   ```
6. *(Tùy chọn cho trình diễn)* **Khởi tạo danh mục mẫu tổng hợp**:
   ```powershell
   .\.venv\Scripts\python.exe manage.py seed_demo_data
   ```
7. **Khởi chạy máy chủ phát triển**:
   ```powershell
   .\.venv\Scripts\python.exe manage.py runserver
   ```
   Truy cập ứng dụng tại `http://127.0.0.1:8000/`.

Chi tiết đầy đủ xem tại [docs/INSTALLATION_GUIDE.md](docs/INSTALLATION_GUIDE.md).

---

## 5. Tài liệu dự án (Documentation Index)

- [Hướng dẫn cài đặt (Windows 10/11)](docs/INSTALLATION_GUIDE.md)
- [Hướng dẫn sử dụng theo vai trò](docs/USER_GUIDE.md)
- [Tài liệu kỹ thuật hệ thống](docs/TECHNICAL_DOCUMENTATION.md)
- [Thiết kế cơ sở dữ liệu MySQL 8.4](docs/DATABASE_DESIGN.md)
- [Bộ sơ đồ Use Case & ERD](docs/USE_CASE_AND_ERD_DIAGRAMS.md)
- [Báo cáo kiểm thử tự động](docs/TEST_REPORT.md)
- [Kịch bản trình diễn (Demo Guide)](docs/DEMO_GUIDE.md)
- [Báo cáo tổng kết đồ án tốt nghiệp](docs/PROJECT_FINAL_REPORT.md)
- [Báo cáo triển khai Thống kê tài liệu cá nhân](docs/PHASE_8_PERSONAL_ANALYTICS_IMPLEMENTATION_REPORT.md)

---

## 6. Kiểm tra hệ thống & Chạy kiểm thử tự động

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check
.\.venv\Scripts\python.exe manage.py test accounts categories documents comments notifications dashboard
```

Trạng thái đã kiểm chứng gần nhất: **143/143** automated tests passed (`0` failures, `0` errors) trên MySQL test database (`test_document_sharing`). Xem chi tiết tại [docs/TEST_REPORT.md](docs/TEST_REPORT.md).

---

## 7. Xử lý sự cố thường gặp

- **`ImproperlyConfigured: Biến môi trường SECRET_KEY không được để trống` / `Thiếu các biến cấu hình cơ sở dữ liệu`**: Kiểm tra xem tệp `.env` đã tồn tại ở thư mục gốc `document_sharing/` và đã điền đủ `SECRET_KEY`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` hay chưa.
- **Lỗi `mysqlclient` không kết nối được MySQL**: Đảm bảo dịch vụ MySQL 8.4 đang chạy, thông tin `DB_HOST`/`DB_PORT`/`DB_USER`/`DB_PASSWORD` khớp, và tài khoản có quyền trên cả `document_sharing` lẫn `test_document_sharing` (khi chạy `manage.py test`).
- **Tải tệp mẫu thất bại khi test**: Kiểm tra dung lượng `<= 25 MB` và định dạng/magic bytes khớp với phần mở rộng (`.pdf`, `.docx`, `.xlsx`, `.pptx`, `.txt`, `.zip`, `.rar`, ...).

---

## 8. Sao lưu & Khôi phục cơ bản

1. **Sao lưu dữ liệu MySQL**:
   ```powershell
   mysqldump -u document_user -p document_sharing > backup_docshare.sql
   ```
2. **Sao lưu tệp lưu trữ**: Đồng bộ đồng thời hai thư mục `media/` (ảnh đại diện) và `private_media/` (tệp tài liệu) cùng với tệp SQL sao lưu ở bước trên để tránh sai lệch tham chiếu tệp.
3. **Khôi phục**:
   ```powershell
   mysql -u document_user -p document_sharing < backup_docshare.sql
   ```
   Sau đó khôi phục lại nguyên vẹn hai thư mục `media/` và `private_media/`, rồi kiểm tra bằng `python manage.py check`.
