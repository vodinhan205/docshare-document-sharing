# HƯỚNG DẪN TRÌNH DIỄN HỆ THỐNG TRƯỚC HỘI ĐỒNG (DEMO GUIDE)

Tài liệu hướng dẫn trình tự trình diễn thực tế 12 bước cho hệ thống **DocShare** trên máy Windows 10/11.

---

## 1. Chuẩn bị trước khi trình diễn

1. Đảm bảo MySQL 8.4 đang chạy và tệp `.env` đã cấu hình đúng.
2. Kích hoạt môi trường ảo và kiểm tra trạng thái hệ thống:
   ```powershell
   .\.venv\Scripts\Activate.ps1
   python manage.py check
   python manage.py migrate
   python manage.py setup_roles
   ```
3. *(Tùy chọn)* Nạp danh mục mẫu tổng hợp bằng lệnh idempotent (không ghi đè dữ liệu sẵn có, không tạo user mật khẩu cố định):
   ```powershell
   python manage.py seed_demo_data
   ```
4. Chuẩn bị sẵn các tài khoản kiểm thử (tạo trước khi demo, không dùng mật khẩu cố định trong mã nguồn):
   - `<ADMIN_USER>`: đã tạo qua đăng ký công khai và gán nhóm `Administrators` (`is_staff=True`).
   - `<MOD_USER>`: đã tạo qua đăng ký công khai và gán nhóm `Moderators`.
   - `<MEMBER_A>` & `<MEMBER_B>`: hai tài khoản người dùng chuẩn (hoặc `<MEMBER_A>` được đăng ký mới ngay ở Bước 3).
   - Một tệp PDF hợp lệ nhỏ (`sample_tailieu.pdf`, dung lượng < 25 MB) để minh họa tải lên.
5. Khởi chạy máy chủ:
   ```powershell
   python manage.py runserver 127.0.0.1:8000
   ```

---

## 2. Kịch bản trình diễn 12 bước

1. **Khách xem Trang chủ**: Mở trình duyệt ẩn danh truy cập `http://127.0.0.1:8000/`. Giới thiệu tổng quan hệ thống, ô tìm kiếm trung tâm và menu điều hướng (không hiện liên kết quản trị hay chuông thông báo).
2. **Khách tìm kiếm tài liệu công khai**: Nhập từ khóa vào ô tìm kiếm trên trang chủ -> chuyển tới `/documents/search/?q=...`, thử lọc theo danh mục hoặc định dạng và giải thích chỉ tài liệu `Public + Approved` mới hiển thị.
3. **Người dùng đăng ký & đăng nhập**: Truy cập `/accounts/register/`, đăng ký tài khoản `<MEMBER_A>`, sau đó đăng nhập tại `/accounts/login/` và mở `/accounts/profile/`.
4. **Người dùng tải lên tài liệu**: Vào **Tải lên** (`/documents/upload/`), chọn danh mục, chọn hiển thị `Công khai`, tải tệp `sample_tailieu.pdf`. Mở **Tài liệu của tôi** (`/documents/mine/`) cho thấy trạng thái `Chờ duyệt` (và chứng minh đường dẫn vật lý không lộ URL công khai).
5. **Kiểm duyệt viên duyệt tài liệu**: Trên cửa sổ trình duyệt khác đăng nhập `<MOD_USER>`, mở **Moderator Dashboard** (`/dashboard/moderator/`), vào tài liệu vừa tải và nhấn **Phê duyệt**.
6. **Tài liệu xuất hiện công khai**: Quay lại tab Khách / `<MEMBER_A>`, tải lại `/documents/` -> thấy tài liệu đã hiển thị công khai và tải xuống được qua Protected Download (`/documents/<slug>/download/`).
7. **Người dùng khác tương tác (Favorite, Comment, Rating)**: Đăng nhập `<MEMBER_B>`, mở trang chi tiết tài liệu trên -> bấm **Thêm vào yêu thích**, gửi một bình luận thảo luận và đánh giá **5 sao**.
8. **Người dùng gửi Báo cáo vi phạm**: `<MEMBER_B>` bấm **Báo cáo vi phạm** trên tài liệu hoặc bình luận, chọn lý do và gửi báo cáo. Kiểm tra `/accounts/reports/` thấy báo cáo ở trạng thái `Chờ xử lý`.
9. **Kiểm duyệt viên xử lý Báo cáo**: `<MOD_USER>` mở `/dashboard/moderator/` hoặc `/moderation/reports/`, chuyển báo cáo sang `Đang xem xét` rồi cập nhật thành `Đã xử lý` kèm ghi chú. (Nhấn mạnh: người gửi báo cáo không thể tự xử lý báo cáo của mình và nội dung đang có báo cáo mở không thể bị xóa.)
10. **Người dùng nhận Thông báo**: Quay lại tab `<MEMBER_A>` (nhận thông báo duyệt tài liệu) và `<MEMBER_B>` (nhận thông báo tiến trình xử lý báo cáo), quan sát biểu tượng chuông kèm badge đỏ trên navbar, mở `/notifications/` và nhấn **Đánh dấu tất cả đã đọc**.
11. **Administrator mở Admin Dashboard**: Đăng nhập `<ADMIN_USER>`, vào menu tài khoản chọn **Admin Dashboard** (`/dashboard/admin/`).
12. **Trình bày số liệu thống kê thực tế**: Giới thiệu các thẻ KPI (người dùng, tài liệu theo trạng thái, lượt tải, yêu thích, bình luận, đánh giá trung bình, báo cáo vi phạm) và 4 biểu đồ 30 ngày / danh mục / trạng thái được tính trực tiếp từ MySQL.
