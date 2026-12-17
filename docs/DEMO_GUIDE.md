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
4. **Người dùng tải lên tài liệu**: Vào **Tải lên** (`/documents/upload/`), chọn danh mục, chọn hiển thị `Công khai`, tải tệp `sample_tailieu.pdf`. Mở **Tài liệu của tôi** (`/documents/my/`) cho thấy trạng thái `Chờ duyệt` (và chứng minh đường dẫn vật lý không lộ URL công khai).
5. **Kiểm duyệt viên duyệt tài liệu**: Trên cửa sổ trình duyệt khác đăng nhập `<MOD_USER>`, mở **Moderator Dashboard** (`/dashboard/moderator/`), vào tài liệu vừa tải và nhấn **Phê duyệt**.
6. **Tài liệu xuất hiện công khai**: Quay lại tab Khách / `<MEMBER_A>`, tải lại `/documents/` -> thấy tài liệu đã hiển thị công khai và tải xuống được qua Protected Download (`/documents/<slug>/download/`).
7. **Người dùng khác tương tác (Favorite, Comment, Rating)**: Đăng nhập `<MEMBER_B>`, mở trang chi tiết tài liệu trên -> bấm **Thêm vào yêu thích**, gửi một bình luận thảo luận và đánh giá **5 sao**.
8. **Người dùng gửi Báo cáo vi phạm**: `<MEMBER_B>` bấm **Báo cáo vi phạm** trên tài liệu hoặc bình luận, chọn lý do và gửi báo cáo. Kiểm tra `/accounts/reports/` thấy báo cáo ở trạng thái `Chờ xử lý`.
9. **Kiểm duyệt viên xử lý Báo cáo**: `<MOD_USER>` mở `/dashboard/moderator/` hoặc `/moderation/reports/`, chuyển báo cáo sang `Đang xem xét` rồi cập nhật thành `Đã xử lý` kèm ghi chú. (Nhấn mạnh: người gửi báo cáo không thể tự xử lý báo cáo của mình và nội dung đang có báo cáo mở không thể bị xóa.)
10. **Người dùng nhận Thông báo**: Quay lại tab `<MEMBER_A>` (nhận thông báo duyệt tài liệu) và `<MEMBER_B>` (nhận thông báo tiến trình xử lý báo cáo), quan sát biểu tượng chuông kèm badge đỏ trên navbar, mở `/notifications/` và nhấn **Đánh dấu tất cả đã đọc**.
11. **Administrator mở Admin Dashboard**: Đăng nhập `<ADMIN_USER>`, vào menu tài khoản chọn **Admin Dashboard** (`/dashboard/admin/`).
12. **Trình bày số liệu thống kê thực tế**: Giới thiệu các thẻ KPI (người dùng, tài liệu theo trạng thái, lượt tải, yêu thích, bình luận, đánh giá trung bình, báo cáo vi phạm) và 4 biểu đồ 30 ngày / danh mục / trạng thái được tính trực tiếp từ MySQL.

---

## 3. Kịch bản trình diễn "Thống kê tài liệu của tôi" (`/dashboard/my-statistics/`)

Kịch bản kiểm chứng trực tiếp tính năng thống kê cá nhân và cô lập dữ liệu người dùng:

1. **Chuẩn bị dữ liệu của người đăng (`<MEMBER_A>`)**: Đăng nhập bằng tài khoản người dùng chuẩn `<MEMBER_A>`, tải lên ít nhất 2–3 tài liệu (có thể gồm cả tài liệu `Công khai` và `Riêng tư`, hoặc hơn 10 tài liệu nếu muốn minh họa phân trang 10 mục/trang); dùng `<MOD_USER>` duyệt các tài liệu cần công khai.
2. **Tạo lượt xem hợp lệ từ tài khoản khác**: Mở một tài liệu công khai của `<MEMBER_A>` bằng trình duyệt ẩn danh (Guest) hoặc tài khoản `<MEMBER_B>` để tăng `views_count`. *(Lưu ý: nhấn mạnh rằng khi `<MEMBER_A>` tự xem tài liệu của mình thì `views_count` không tăng.)*
3. **Tạo tương tác Yêu thích hiện tại**: Dùng `<MEMBER_B>` bấm **Thêm vào yêu thích** trên tài liệu đó.
4. **Tạo Bình luận hiển thị**: Dùng `<MEMBER_B>` gửi bình luận dưới tài liệu đó (có thể thử ẩn 1 bình luận khác bằng `<MOD_USER>` để chứng minh bình luận bị ẩn không được tính).
5. **Tạo Đánh giá**: Dùng `<MEMBER_B>` đánh giá sao (1–5 sao) cho tài liệu.
6. **Tạo Lượt tải xuống (gồm cả Guest)**: Dùng cả Khách vãng lai (ẩn danh) và `<MEMBER_B>` tải tài liệu qua `/documents/<slug>/download/` để ghi nhận bản ghi `Download`.
7. **Đăng nhập lại bằng `<MEMBER_A>` và mở trang thống kê**: Chọn **Thống kê của tôi** trên navbar (`/dashboard/my-statistics/`).
8. **Kiểm tra KPI, Biểu đồ, Sắp xếp & Phân trang**:
   - Đối chiếu các thẻ KPI: Tổng lượt xem, Tổng tương tác (`= Yêu thích hiện tại + Bình luận hiển thị + Đánh giá`), Lượt yêu thích hiện tại, Tổng lượt tải xuống, Tổng tài liệu, Bình luận hiển thị, Đánh giá và Điểm trung bình.
   - Giới thiệu 3 biểu đồ Top 10 tài liệu và giải thích `views_count` là bộ đếm tích lũy nên không vẽ biểu đồ theo ngày.
   - Thử đổi tiêu chí **Sắp xếp** (*Lượt xem*, *Yêu thích hiện tại*, *Lượt tải xuống*, *Tổng tương tác*, ...) theo chiều giảm dần/tăng dần và chuyển trang nếu có từ 11 tài liệu trở lên.
9. **Kiểm chứng cô lập dữ liệu & bảo mật**:
   - Thử gắn tham số giả mạo trên thanh địa chỉ như `/dashboard/my-statistics/?user_id=2` -> hệ thống vẫn chỉ hiển thị thống kê của `<MEMBER_A>`.
   - Chuyển sang phiên của `<MEMBER_B>` (hoặc tài khoản chưa tải lên tài liệu nào) và mở `/dashboard/my-statistics/` -> chỉ hiển thị dữ liệu riêng của `<MEMBER_B>` (hoặc trạng thái rỗng `0`) và hoàn toàn không thấy tài liệu của `<MEMBER_A>`.
