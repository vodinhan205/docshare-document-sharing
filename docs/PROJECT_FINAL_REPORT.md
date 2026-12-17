# BÁO CÁO ĐỒ ÁN TỐT NGHIỆP (BẢN THẢO KỸ THUẬT)
## ĐỀ TÀI: XÂY DỰNG WEBSITE QUẢN LÝ VÀ CHIA SẺ TÀI LIỆU HỌC TẬP (DOCSHARE)

> **Ghi chú dành cho sinh viên**: Điền thông tin cá nhân, tên trường, giảng viên hướng dẫn và chèn ảnh chụp màn hình vào các vị trí đánh dấu `[Placeholder: ...]` trước khi nộp chính thức.

- **Trường / Khoa**: `[Placeholder: Tên Trường / Khoa Công nghệ Thông tin]`
- **Sinh viên thực hiện**: `[Placeholder: Họ và tên sinh viên - MSSV - Lớp]`
- **Giảng viên hướng dẫn**: `[Placeholder: Họ và tên giảng viên hướng dẫn]`
- **Thời gian thực hiện**: `[Placeholder: Học kỳ / Năm học]`

---

## 1. Giới thiệu đề tài
Đề tài xây dựng hệ thống web **DocShare — Website Quản lý và Chia sẻ Tài liệu** trên nền tảng **Python 3.12**, **Django 5.2 LTS**, **MySQL 8.4** và **Bootstrap 5.3**, cho phép người dùng tải lên, phân loại, tìm kiếm, chia sẻ và tải xuống tài liệu học tập một cách an toàn theo quy trình kiểm duyệt chặt chẽ.

## 2. Lý do chọn đề tài
Trong môi trường học tập và nghiên cứu CNTT, tài liệu thường phân tán qua nhiều kênh lưu trữ rời rạc, khó tìm kiếm theo danh mục và thiếu cơ chế kiểm duyệt nội dung cũng như kiểm soát tệp tải lên. Việc xây dựng một hệ thống tập trung có kiểm tra chữ ký tệp, lưu trữ riêng tư tách biệt khỏi URL công khai và phân quyền rõ ràng giúp nâng cao tính an toàn và hiệu quả chia sẻ học liệu.

## 3. Mục tiêu
- Xây dựng hoàn chỉnh hệ thống quản lý tài liệu đa vai trò (Guest, User, Moderator, Administrator, Superuser).
- Đảm bảo an toàn tệp tải lên/tải xuống qua lưu trữ riêng tư (`PrivateDocumentStorage`) và kiểm soát quyền phía server.
- Hỗ trợ các tính năng cộng đồng: Yêu thích, Bình luận, Đánh giá sao, Báo cáo vi phạm và Thông báo cá nhân.
- Cung cấp **Thống kê tài liệu của tôi** (`/dashboard/my-statistics/`) cho mọi người dùng đã đăng nhập, **Moderator Dashboard** và **Admin Dashboard** phục vụ thống kê và điều phối kiểm duyệt từ dữ liệu MySQL thực tế.

## 4. Phạm vi
- Ứng dụng web kiến trúc MVT đơn khối (Django 5.2 LTS + MySQL 8.4) triển khai và trình diễn trên môi trường Windows 10/11 64-bit.
- Hỗ trợ kiểm tra định dạng tệp phổ biến (PDF, DOC/DOCX, XLS/XLSX, PPT/PPTX, TXT, ZIP, RAR) với dung lượng tối đa 25 MB.
- Không triển khai xử lý tác vụ nền phân tán (Celery/Redis), giao tiếp thời gian thực (WebSockets) hay quét antivirus nhị phân chuyên dụng ngoài phạm vi kiểm tra chữ ký tệp.

## 5. Phân tích yêu cầu
- **Yêu cầu chức năng**: Đăng ký, đăng nhập, quản lý hồ sơ; quản trị danh mục; tải lên/sửa/xóa tài liệu; kiểm duyệt tài liệu; tìm kiếm và lọc; tải xuống có kiểm soát; yêu thích; bình luận và ẩn/khôi phục bình luận; đánh giá 1–5 sao; báo cáo vi phạm; thông báo cá nhân; **Thống kê tài liệu cá nhân** (`/dashboard/my-statistics/`); Admin & Moderator Dashboards.
- **Yêu cầu phi chức năng**: Bảo mật RBAC phía server, chống leo thang đặc quyền, bảo vệ toàn vẹn báo cáo đang mở, chuẩn hóa giao diện tiếng Việt responsive trên Bootstrap 5.3, truy vấn ORM hạn chế N+1.

## 6. Đối tượng sử dụng
1. **Khách vãng lai (Guest)**: Tìm kiếm, duyệt danh mục, xem chi tiết và tải tài liệu công khai đã phê duyệt.
2. **Người dùng (User)**: Tải lên/quản lý tài liệu cá nhân, theo dõi **Thống kê tài liệu của tôi** (`/dashboard/my-statistics/`), yêu thích, bình luận, đánh giá, gửi báo cáo và nhận thông báo.
3. **Kiểm duyệt viên (Moderator)**: Theo dõi Moderator Dashboard, duyệt/từ chối tài liệu, ẩn/khôi phục bình luận, xử lý báo cáo vi phạm.
4. **Quản trị viên (Administrator)**: Theo dõi Admin Dashboard thống kê toàn hệ thống, quản lý danh mục, kích hoạt/khóa mềm tài khoản người dùng và hỗ trợ kiểm duyệt.
5. **Quản trị tối cao (Superuser)**: Toàn quyền cấu hình phân quyền Groups/Permissions và quản trị hệ thống Django.

## 7. Công nghệ sử dụng
- **Backend**: Python 3.12, Django 5.2 LTS, `mysqlclient`, Pillow, `python-dotenv`, `tzdata`.
- **Database**: MySQL 8.4 Server (`utf8mb4`, `utf8mb4_unicode_ci`).
- **Frontend**: HTML5, CSS3, Bootstrap 5.3.3, Bootstrap Icons, JavaScript Vanilla, Chart.js 4.4 (CDN).

## 8. Phân tích và thiết kế hệ thống
Hệ thống được module hóa thành 6 Django apps (`accounts`, `categories`, `documents`, `comments`, `notifications`, `dashboard`) phối hợp qua cấu trúc `config/`. Luồng dữ liệu và ma trận phân quyền RBAC chi tiết được trình bày tại [TECHNICAL_DOCUMENTATION.md](TECHNICAL_DOCUMENTATION.md) và bộ sơ đồ đầy đủ tại [USE_CASE_AND_ERD_DIAGRAMS.md](USE_CASE_AND_ERD_DIAGRAMS.md).

`[Placeholder: Chèn sơ đồ Use Case tổng quát / ảnh sơ đồ kiến trúc nếu cần in phụ lục]`

## 9. Thiết kế cơ sở dữ liệu
Cơ sở dữ liệu MySQL gồm 9 bảng nghiệp vụ chính (`accounts_customuser`, `categories_category`, `documents_document`, `documents_download`, `documents_favorite`, `documents_rating`, `comments_comment`, `documents_report`, `notifications_notification`) cùng các bảng chuẩn của Django và model unmanaged `dashboard.DashboardAccess` quản lý permission. Chi tiết ERD và ràng buộc xem tại [DATABASE_DESIGN.md](DATABASE_DESIGN.md).

## 10. Triển khai các chức năng
- Phân hệ Tài khoản & RBAC (`accounts` + `setup_roles`).
- Phân hệ Danh mục (`categories`).
- Phân hệ Tài liệu, Tìm kiếm, Kiểm duyệt & Protected Download (`documents`).
- Phân hệ Yêu thích, Đánh giá 1–5 sao, Bình luận (`comments`) và Báo cáo vi phạm (`documents`).
- Phân hệ Thông báo cá nhân (`notifications`) dùng `transaction.on_commit()`.
- Phân hệ Dashboard quản trị (`Admin Dashboard`), điều phối kiểm duyệt (`Moderator Dashboard`) và **Thống kê tài liệu cá nhân** (`dashboard`).

### 10.1. Tính năng Thống kê Tài liệu Cá nhân ("Thống kê tài liệu của tôi" — `/dashboard/my-statistics/`)
- **Vấn đề giải quyết & Mục tiêu**: Trước đây người đóng góp tài liệu chưa có cái nhìn tổng hợp về mức độ tiếp cận và tương tác thực tế đối với toàn bộ tài liệu mình đã tải lên. Tính năng này giúp người tải lên đánh giá chất lượng và sự quan tâm của cộng đồng ngay trên một trang thống kê riêng tư, từ đó nâng cao động lực đóng góp học liệu cho hệ thống DocShare.
- **Đối tượng & Kiểm soát truy cập**: Mở cho mọi người dùng đã đăng nhập (`User`, `Moderator`, `Administrator`, `Superuser`) qua `GET /dashboard/my-statistics/` (`dashboard:my_statistics`), không đòi hỏi `is_staff` hay quyền quản trị Dashboard; khách vãng lai được chuyển hướng đăng nhập.
- **Quyền riêng tư & Phạm vi dữ liệu**: Sử dụng duy nhất `request.user` (`Document.objects.filter(uploader=request.user)`), bao gồm mọi tài liệu thuộc quyền sở hữu của người dùng đó (`Công khai`, `Riêng tư`, `Chờ duyệt`, `Đã duyệt`, `Từ chối`), bỏ qua mọi tham số `user_id`/`uploader`/`owner` từ client. Nội dung bình luận và dữ liệu của người dùng khác tuyệt đối không bị lộ.
- **Định nghĩa chỉ số & Phương pháp tính**: Tái sử dụng 100% schema hiện có (không phát sinh migration):
  - `Tổng tài liệu`: số bản ghi `Document` của `request.user`.
  - `Tổng lượt xem`: `SUM(Document.views_count)` (bộ đếm tích lũy trọn đời được tăng nguyên tử qua `F('views_count') + 1` trong `document_detail_view` khi có lượt `GET` hợp lệ từ người xem khác, không tính lượt tự xem của chủ sở hữu).
  - `Lượt yêu thích hiện tại`: số bản ghi `Favorite` hiện đang tồn tại trên tài liệu của `request.user` (không tính lịch sử các lần đã bỏ thích).
  - `Tổng lượt tải xuống`: số bản ghi `Download` thành công trên tài liệu của `request.user` (gồm cả lượt tải của Khách vãng lai).
  - `Bình luận hiển thị`: số bản ghi `Comment` có `is_visible=True`.
  - `Đánh giá`: số lượng `Rating` và điểm trung bình `Avg(Rating.score)`.
  - `Tổng tương tác`: `Yêu thích hiện tại + Bình luận hiển thị + Đánh giá` (loại trừ `Report`).
- **Tối ưu truy vấn & Giao diện**: KPI tổng hợp dùng truy vấn độc lập từng bảng; bảng chi tiết từng tài liệu dùng correlated scalar subqueries (`OuterRef`/`Subquery`/`Coalesce`) để tránh nhân bản kết quả khi join nhiều quan hệ `1-N` và tránh lỗi MySQL 1235 (`LIMIT` trong `IN` subquery). Giao diện cung cấp thẻ KPI, 3 biểu đồ cột Top 10 (Chart.js 4.4.3 qua `json_script`, có fallback an toàn), sắp xếp theo 7 tiêu chí (`desc`/`asc`), phân trang 10 tài liệu/trang và trạng thái rỗng.

`[Placeholder: Chèn ảnh chụp màn hình các chức năng chính: Trang chủ, Chi tiết tài liệu, Kiểm duyệt, Thông báo, Thống kê của tôi, Admin Dashboard, Moderator Dashboard]`

## 11. Giao diện
Giao diện xây dựng đồng bộ với `base.html`, thanh điều hướng `_navbar.html` (hiển thị liên kết `Thống kê của tôi` cho mọi thành viên đăng nhập, các mục quản trị theo đúng quyền hạn và chuông thông báo chưa đọc) và `_footer.html`, sử dụng Bootstrap 5.3 đáp ứng bố cục máy tính, máy tính bảng và điện thoại di động, toàn bộ nhãn hiển thị tiếng Việt nhất quán.

## 12. Bảo mật
- Mã hóa mật khẩu PBKDF2 SHA256; chống leo thang đặc quyền trong Django Admin (`CustomUserAdmin`, `SecureGroupAdmin`).
- Tách riêng `media/` và `private_media/`; tên tệp UUID4; kiểm tra magic bytes & cấu trúc OOXML/ZIP; `FileResponse` kèm header `X-Content-Type-Options: nosniff` và `Cache-Control: private, no-store, max-age=0`.
- Bảo toàn bằng chứng báo cáo (`pre_delete` signals + `cascade_without_nulling` + xử lý savepoint trên Admin); chống xung đột lợi ích khi xử lý báo cáo hoặc tự duyệt tài liệu; chống CSRF, XSS và IDOR (kể cả trên `/dashboard/my-statistics/`).

## 13. Kiểm thử
Hệ thống đã chạy kiểm thử tự động trên MySQL test database (`python manage.py test accounts categories documents comments notifications dashboard`) với **143/143** ca kiểm thử đạt (**0** thất bại, **0** lỗi, `230.536s`), bao gồm bộ `PersonalDocumentAnalyticsTest` (`3/3`) và kiểm thử hồi quy MySQL Error 1235, kết hợp smoke check HTTP trực tiếp qua `runserver` và kiểm tra trên 2 tài khoản MySQL thực tế. Chi tiết xem tại [TEST_REPORT.md](TEST_REPORT.md).

## 14. Kết quả đạt được
- Hoàn thiện đầy đủ các phân hệ theo đặc tả Phase 1–7 cùng tính năng Thống kê tài liệu cá nhân và khắc phục triệt để lỗi MySQL 8.4 (`1235`), không còn cảnh báo hệ thống (`manage.py check`) hay migration chờ xử lý (`makemigrations --check`).
- Bộ tài liệu cài đặt, sử dụng, thiết kế CSDL, sơ đồ Use Case/ERD, kỹ thuật, báo cáo kiểm thử và hướng dẫn demo đã đồng bộ, sẵn sàng cho buổi bảo vệ.

## 15. Hạn chế
- `Document.views_count` là bộ đếm tích lũy trọn đời (chưa lưu lịch sử sự kiện lượt xem theo ngày/tháng và chưa lọc trùng khi người xem tải lại trang), nên chưa có biểu đồ lượt xem theo chuỗi thời gian.
- Chưa có cơ chế thông báo đẩy thời gian thực (WebSockets) và xử lý hàng đợi bất đồng bộ (Celery/Redis); người dùng thấy thông báo mới khi tải lại trang.
- Biểu đồ trực quan trên Admin Dashboard và Thống kê cá nhân phụ thuộc CDN Chart.js khi trực tuyến (khi ngoại tuyến vẫn giữ nguyên KPI và bảng dữ liệu).
- Kiểm tra tệp dựa trên chữ ký định dạng và cấu trúc file, chưa tích hợp công cụ quét virus chuyên sâu.

## 16. Hướng phát triển
- Tích hợp xem trước tài liệu PDF/Office an toàn trong trình duyệt.
- Tích hợp thông báo thời gian thực (Django Channels / WebSockets) nếu quy mô hệ thống mở rộng.
- Bổ sung hệ thống quét mã độc tập trung cho tệp tải lên và sao lưu tự động theo lịch trình.

## 17. Kết luận
Dự án **DocShare** đã đạt được các mục tiêu kỹ thuật và nghiệp vụ đề ra: cung cấp một nền tảng quản lý và chia sẻ tài liệu học tập an toàn, phân quyền minh bạch, toàn vẹn dữ liệu trên MySQL 8.4 và sẵn sàng trình diễn, bàn giao cho hội đồng tốt nghiệp.
