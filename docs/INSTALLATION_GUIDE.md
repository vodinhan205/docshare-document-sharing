# HƯỚNG DẪN CÀI ĐẶT CHI TIẾT TRÊN WINDOWS 10/11 (INSTALLATION GUIDE)

Tài liệu hướng dẫn thiết lập và vận hành hệ thống **DocShare** từ mã nguồn trên Windows 10/11 (hỗ trợ Windows PowerShell và Command Prompt).

---

## Bước 1: Cài đặt Python 3.12
1. Tải bộ cài Python 3.12 (64-bit) từ trang chính thức: `https://www.python.org/downloads/`.
2. Khi cài đặt, **tích chọn "Add python.exe to PATH"**.
3. Kiểm tra lại trong PowerShell hoặc CMD:
   ```powershell
   python --version
   ```
   Kết quả kỳ vọng: `Python 3.12.x`.

## Bước 2: Cài đặt Git
1. Tải Git for Windows tại `https://git-scm.com/download/win` và cài đặt với cấu hình mặc định.
2. Kiểm tra:
   ```powershell
   git --version
   ```

## Bước 3: Cài đặt MySQL 8.4 Server
1. Tải MySQL Installer / MySQL 8.4 Community Server cho Windows 64-bit từ `https://dev.mysql.com/downloads/`.
2. Khởi chạy MySQL Server trên cổng mặc định `3306` và ghi nhớ mật khẩu tài khoản `root` đã thiết lập khi cài đặt.
3. Kiểm tra dịch vụ MySQL đã ở trạng thái `Running`.

## Bước 4: Chuẩn bị mã nguồn dự án
- Nếu clone từ Git repository:
  ```powershell
  git clone <URL_REPOSITORY> document_sharing
  cd document_sharing
  ```
- Hoặc giải nén/sao chép thư mục mã nguồn `document_sharing` vào ổ đĩa (ví dụ `D:\GraduationProject\document_sharing`) và mở terminal tại thư mục đó.

## Bước 5: Tạo và kích hoạt môi trường ảo `.venv`
- **Trong Windows PowerShell**:
  ```powershell
  python -m venv .venv
  .\.venv\Scripts\Activate.ps1
  ```
  *(Nếu gặp lỗi ExecutionPolicy trên máy mới: chạy `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` rồi kích hoạt lại.)*
- **Trong Windows CMD**:
  ```cmd
  python -m venv .venv
  .\.venv\Scripts\activate.bat
  ```

## Bước 6: Cài đặt các thư viện Python phụ thuộc
```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```
Kiểm tra các gói chính (`Django 5.2.x`, `mysqlclient`, `Pillow`, `python-dotenv`, `tzdata`) được cài đặt không lỗi.

## Bước 7: Tạo cơ sở dữ liệu và tài khoản ứng dụng trong MySQL 8.4
Mở MySQL Command Line Client hoặc MySQL Shell với quyền quản trị MySQL và thực thi các câu lệnh SQL sau (thay `<MAT_KHAU_MYSQL_CUA_BAN>` bằng mật khẩu mạnh tự chọn):

```sql
CREATE DATABASE IF NOT EXISTS document_sharing
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'document_user'@'localhost'
  IDENTIFIED BY '<MAT_KHAU_MYSQL_CUA_BAN>';

GRANT ALL PRIVILEGES ON document_sharing.* TO 'document_user'@'localhost';
GRANT ALL PRIVILEGES ON test_document_sharing.* TO 'document_user'@'localhost';
FLUSH PRIVILEGES;
```
> **Lưu ý**: CSDL `test_document_sharing` chỉ được Django tạo/xóa tạm trong quá trình chạy lệnh kiểm thử tự động `manage.py test`.

## Bước 8: Cấu hình tệp `.env` thủ công
1. Sao chép `.env.example` thành `.env`:
   - PowerShell: `Copy-Item .env.example .env`
   - CMD: `copy .env.example .env`
2. Mở `.env` bằng trình soạn thảo và điền giá trị thực tế:
   - `SECRET_KEY`: tạo chuỗi ngẫu nhiên dài (ví dụ chạy `python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"`).
   - `DEBUG=True` (khi phát triển cục bộ).
   - `ALLOWED_HOSTS=localhost,127.0.0.1`
   - `DB_NAME=document_sharing`
   - `DB_USER=document_user`
   - `DB_PASSWORD=<MAT_KHAU_MYSQL_CUA_BAN>`
   - `DB_HOST=localhost`
   - `DB_PORT=3306`

> Tuyệt đối không đưa tệp `.env` lên Git hoặc chia sẻ công khai.

## Bước 9: Áp dụng Database Migrations
```powershell
python manage.py check
python manage.py migrate
python manage.py showmigrations
```
Xác nhận toàn bộ migration của các app (`accounts`, `categories`, `comments`, `dashboard`, `documents`, `notifications`, `admin`, `auth`, `contenttypes`, `sessions`) đều hiển thị `[X]`.

## Bước 10: Khởi tạo các nhóm quyền RBAC (`setup_roles`)
```powershell
python manage.py setup_roles
```
Lệnh hoạt động idempotent, tạo hai nhóm chuẩn `Moderators` (7 permissions) và `Administrators` (12 permissions).

## Bước 11: Tạo tài khoản Superuser đầu tiên
```powershell
python manage.py createsuperuser
```
Nhập `Username`, `Email`, và `Password` theo hướng dẫn trên màn hình.

### Cấp vai trò Moderator hoặc Administrator cho tài khoản nghiệp vụ (khuyến nghị)
Không cấp `is_superuser=True` cho tài khoản kiểm duyệt hoặc quản trị thông thường; hãy đăng ký tài khoản bình thường qua `/accounts/register/`, sau đó dùng Django Admin (`/admin/`) hoặc shell gán nhóm `Moderators` / `Administrators` và bật `is_staff=True` nếu cần truy cập trang `/admin/`.

## Bước 12: Khởi chạy Development Server
```powershell
python manage.py runserver
```
Hoặc chỉ định rõ cổng:
```powershell
python manage.py runserver 127.0.0.1:8000
```

## Bước 13: Truy cập và kiểm tra ứng dụng
- Trang chủ: `http://127.0.0.1:8000/`
- Kho tài liệu công khai: `http://127.0.0.1:8000/documents/`
- Danh mục: `http://127.0.0.1:8000/categories/`
- Đăng nhập: `http://127.0.0.1:8000/accounts/login/`
- Trang quản trị Django Admin: `http://127.0.0.1:8000/admin/`
