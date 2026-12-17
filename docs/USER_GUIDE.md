# HƯỚNG DẪN SỬ DỤNG HỆ THỐNG DOCSHARE (USER GUIDE)

Tài liệu mô tả đầy đủ các thao tác sử dụng theo từng vai trò đúng với các tính năng đã triển khai trong hệ thống.

---

## 1. Khách vãng lai (Guest — Chưa đăng nhập)

Khách có thể truy cập trực tiếp các khu vực công khai:
- **Duyệt trang chủ & Kho tài liệu**: Vào `/` hoặc `/documents/` để xem danh sách tài liệu ở trạng thái **Công khai + Đã duyệt**.
- **Tìm kiếm và lọc tài liệu**: Sử dụng ô tìm kiếm trên thanh điều hướng hoặc trên trang chủ (`/documents/search/?q=...`), kết hợp bộ lọc theo **Danh mục**, **Định dạng tệp** (`.pdf`, `.docx`, ...) và **Sắp xếp** (Mới nhất, Cũ nhất, Tiêu đề A–Z, Tải nhiều nhất).
- **Duyệt theo danh mục**: Vào `/categories/` để xem các danh mục đang bật (`is_active=True`) và tài liệu thuộc từng danh mục.
- **Xem chi tiết & Tải xuống tài liệu công khai**: Vào trang chi tiết `/documents/<slug>/` để xem mô tả, thông tin tệp, điểm đánh giá, bình luận công khai và nhấn **Tải xuống tài liệu** (`/documents/<slug>/download/`).
- **Đăng ký / Đăng nhập**: Truy cập `/accounts/register/` để tạo tài khoản mới hoặc `/accounts/login/` để đăng nhập (hỗ trợ cả tên đăng nhập hoặc email).

---

## 2. Người dùng đã đăng nhập (User)

Sau khi đăng nhập, người dùng sở hữu toàn bộ quyền của Khách cùng các chức năng cá nhân và cộng đồng:
- **Quản lý hồ sơ cá nhân**: Vào `/accounts/profile/` xem thống kê hoạt động (số tài liệu đã đăng, yêu thích, lượt tải nhận được, lượt đã tải) và nhấn **Chỉnh sửa hồ sơ** (`/accounts/profile/edit/`) để cập nhật họ tên, email, tiểu sử, ảnh đại diện (tối đa 2 MB), hoặc **Đổi mật khẩu** (`/accounts/password/change/`).
- **Tải lên tài liệu (`/documents/upload/`)**: Chọn tệp hợp lệ (tối đa 25 MB), tiêu đề, mô tả, danh mục và chế độ hiển thị (`Công khai` hoặc `Riêng tư`). Tài liệu mới tải lên luôn ở trạng thái **Chờ duyệt** (`pending`).
- **Quản lý tài liệu của tôi (`/documents/my/`)**: Xem danh sách tài liệu cá nhân (phân trang 15/trang), kiểm tra trạng thái duyệt hoặc lý do từ chối, **Chỉnh sửa** (`/documents/<slug>/edit/`) hoặc **Xóa** (`/documents/<slug>/delete/`).
  - *Lưu ý*: Khi chỉnh sửa tiêu đề, mô tả, danh mục, chế độ hiển thị hoặc thay tệp mới, tài liệu tự động quay lại trạng thái **Chờ duyệt**. Nếu tài liệu (hoặc bình luận của tài liệu) đang có báo cáo vi phạm chưa đóng, hệ thống chặn xóa để bảo toàn bằng chứng.
- **Yêu thích tài liệu**: Nhấn **Thêm vào yêu thích** / **Bỏ lưu** tại trang danh sách hoặc chi tiết tài liệu công khai; xem toàn bộ tại `/accounts/favorites/`.
- **Bình luận thảo luận**: Gửi bình luận mới dưới tài liệu công khai đã duyệt, chỉnh sửa hoặc xóa bình luận của chính mình (trừ khi bình luận đang bị gắn báo cáo chưa xử lý).
- **Đánh giá tài liệu (1–5 sao)**: Chọn điểm 1–5 sao và gửi/cập nhật/xóa đánh giá trên tài liệu công khai đã duyệt của người dùng khác (không thể tự đánh giá tài liệu của mình).
- **Báo cáo vi phạm**: Nhấn **Báo cáo vi phạm** trên tài liệu công khai (`/documents/<slug>/report/`) hoặc bình luận đang hiển thị (`/comments/<id>/report/`); theo dõi kết quả xử lý tại **Báo cáo đã gửi** (`/accounts/reports/`).
- **Trung tâm thông báo (`/notifications/`)**: Nhấn biểu tượng chuông trên thanh điều hướng để xem thông báo cá nhân (phân trang 20/trang, lọc Tất cả / Chưa đọc), bấm **Đã đọc**, **Đánh dấu tất cả đã đọc** hoặc **Xóa** thông báo.
- **Thống kê tài liệu của tôi (`/dashboard/my-statistics/`)**: Xem chi tiết toàn bộ số liệu tương tác, lượt xem và lượt tải cho các tài liệu do chính mình tải lên (xem hướng dẫn chi tiết ở mục 3 bên dưới).

---

## 3. Hướng dẫn sử dụng "Thống kê tài liệu của tôi" (`/dashboard/my-statistics/`)

1. **Cách truy cập**: Sau khi đăng nhập, nhấn mục **Thống kê của tôi** trực tiếp trên thanh điều hướng (navbar) hoặc trong menu thả xuống dưới tên tài khoản ở góc phải trên.
2. **Đối tượng sử dụng**: Mở cho **mọi tài khoản đã đăng nhập** (`User`, `Moderator`, `Administrator`, `Superuser`), không yêu cầu quyền quản trị `is_staff`. Khách vãng lai chưa đăng nhập không thấy liên kết này và sẽ được chuyển hướng sang trang đăng nhập nếu truy cập trực tiếp.
3. **Phạm vi dữ liệu riêng tư**: Mỗi tài khoản chỉ nhìn thấy số liệu của các tài liệu **do chính tài khoản đó tải lên** (`uploader == request.user`), bao gồm cả tài liệu `Công khai`, `Riêng tư`, `Chờ duyệt`, `Đã duyệt` và `Từ chối`. Do vậy, hai tài khoản khác nhau sẽ nhìn thấy bảng số liệu khác nhau và không thể xem thống kê của người khác bằng cách đổi tham số URL.
4. **Ý nghĩa các thẻ chỉ số KPI**:
   - **Tổng lượt xem (`views_count`)**: Tổng lượt mở xem trang chi tiết tài liệu hợp lệ (`GET`) từ **người xem khác** (hệ thống **không** tính lượt tự xem của chính người tải lên). Đây là **bộ đếm tích lũy trọn đời** (không đếm khách truy cập duy nhất, không chống tăng khi tải lại trang và không lưu lịch sử lượt xem theo ngày/tháng).
   - **Lượt yêu thích hiện tại**: Số bản ghi yêu thích **đang còn hiệu lực tại thời điểm hiện tại** trên các tài liệu của bạn (khi người dùng bấm bỏ thích, con số này giảm tương ứng; không tính lịch sử các lần đã bỏ thích).
   - **Tổng lượt tải xuống**: Tổng số lượt tải tệp thành công từ Protected Download View trên tài liệu của bạn, **bao gồm cả lượt tải của Khách vãng lai** (không tính các lần tải lỗi hoặc bị từ chối quyền).
   - **Bình luận đang hiển thị**: Tổng số bình luận có `is_visible=True` trên tài liệu của bạn (bình luận đã bị kiểm duyệt viên ẩn không được tính và trang thống kê cũng không hiển thị nội dung bình luận).
   - **Tổng lượt đánh giá & Điểm đánh giá trung bình**: Số lượt đánh giá 1–5 sao và điểm trung bình cộng của các đánh giá trên tài liệu do bạn tải lên (`Chưa có đánh giá` nếu chưa có lượt nào).
   - **Tổng tài liệu đã tải lên**: Tổng số tài liệu của bạn thuộc mọi trạng thái kiểm duyệt/hiển thị.
5. **Ý nghĩa Tổng tương tác**:
   - Công thức cố định: `Tổng tương tác = Lượt yêu thích hiện tại + Bình luận hiển thị + Lượt đánh giá`.
   - Các báo cáo vi phạm (`Report`) không phải tương tác tích cực nên **không** được cộng vào chỉ số này.
6. **Cách sử dụng 3 biểu đồ trực quan**:
   - Hệ thống hiển thị 3 biểu đồ cột cho **Top 10 tài liệu** của bạn: (1) *Top tài liệu theo Lượt xem*, (2) *Yêu thích hiện tại & Lượt tải*, (3) *Tương tác theo tài liệu* (xếp chồng 3 thành phần Yêu thích, Bình luận, Đánh giá).
   - Nếu trình duyệt tắt JavaScript hoặc không tải được thư viện Chart.js từ CDN, phần biểu đồ hiển thị thông báo tiếng Việt an toàn nhưng các thẻ KPI và bảng số liệu chi tiết vẫn hoạt động đầy đủ.
7. **Sắp xếp bảng chi tiết từng tài liệu**:
   - Dùng bộ lọc **Sắp xếp** phía trên bảng để chọn 1 trong 7 tiêu chí: *Lượt xem*, *Yêu thích hiện tại*, *Bình luận hiển thị*, *Lượt đánh giá*, *Tổng tương tác*, *Lượt tải xuống*, hoặc *Ngày tải lên*, kết hợp chiều **Giảm dần** / **Tăng dần** rồi nhấn **Áp dụng**.
8. **Phân trang**:
   - Bảng hiển thị tối đa **10 tài liệu mỗi trang**. Dùng nút **Trước** / **Sau** ở chân bảng để chuyển trang (trạng thái sắp xếp đang chọn vẫn được giữ nguyên qua tham số URL).
9. **Trạng thái rỗng (Empty State)**:
   - Khi tài khoản chưa tải lên tài liệu nào, toàn bộ chỉ số đếm hiển thị `0`, điểm trung bình hiển thị `Chưa có đánh giá`, các biểu đồ được ẩn và hiển thị hướng dẫn cùng nút **Tải tài liệu lên ngay**.

---

## 4. Kiểm duyệt viên (Moderator)

Tài khoản có nhóm `Moderators` (hoặc sở hữu quyền tương ứng):
- **Moderator Dashboard (`/dashboard/moderator/`)**: Xem nhanh tổng số mục cần xử lý và các hàng đợi phân trang: tài liệu chờ duyệt, báo cáo chờ xử lý, báo cáo đang xem xét, bình luận đang bị ẩn, cùng lịch sử kiểm duyệt gần đây.
- **Kiểm duyệt tài liệu (`/moderation/documents/`)**: Mở chi tiết tài liệu chờ duyệt (bao gồm tải tệp về kiểm tra nội dung), chọn **Phê duyệt** hoặc **Từ chối** kèm lý do bắt buộc (tối thiểu 5 ký tự). Hệ thống chặn kiểm duyệt viên tự duyệt/từ chối tài liệu do chính mình tải lên.
- **Kiểm duyệt bình luận**: Tại trang chi tiết tài liệu công khai, sử dụng nút **Ẩn bình luận** hoặc **Khôi phục bình luận** đối với các bình luận vi phạm.
- **Xử lý báo cáo vi phạm (`/moderation/reports/`)**: Xem chi tiết báo cáo (`/moderation/reports/<id>/`), chuyển trạng thái từ `Chờ xử lý` sang `Đang xem xét`, `Đã xử lý` hoặc `Bỏ qua` (bắt buộc nhập ghi chú xử lý khi đóng báo cáo). Hệ thống chặn tự xử lý báo cáo do chính mình gửi.

---

## 5. Quản trị viên nghiệp vụ (Administrator)

Tài khoản thuộc nhóm `Administrators` sở hữu toàn bộ chức năng kiểm duyệt ở mục 4 và bổ sung:
- **Admin Dashboard (`/dashboard/admin/`)**: Theo dõi các thẻ KPI người dùng, tài liệu, tương tác, đánh giá trung bình, báo cáo vi phạm, 4 biểu đồ thống kê (tải lên 30 ngày, lượt tải 30 ngày, theo danh mục, phân bố trạng thái kiểm duyệt) và hoạt động gần đây.
- **Quản lý danh mục (`/categories/manage/`)**: Tạo danh mục mới (`/categories/manage/create/`), chỉnh sửa (`/categories/manage/<slug>/edit/`) và vô hiệu hóa/kích hoạt lại danh mục (`/categories/manage/<slug>/deactivate/`).
- **Quản lý tài khoản trong Django Admin (`/admin/`)**: Xem danh sách người dùng, chỉnh sửa thông tin nghiệp vụ và kích hoạt/vô hiệu hóa tài khoản (`is_active`). Administrator không có quyền sửa `is_staff`, `is_superuser`, `groups`, `user_permissions` hay tài khoản Superuser.

---

## 6. Quản trị tối cao (Superuser)

Tài khoản tạo bằng `python manage.py createsuperuser` có toàn quyền trên hệ thống Django, bao gồm truy cập mọi trang nghiệp vụ, quản lý phân quyền Groups/Permissions trong `/admin/` và xử lý các thao tác xóa đặc biệt khi không bị ràng buộc báo cáo mở.
