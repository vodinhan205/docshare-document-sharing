# BÁO CÁO TRIỂN KHAI PHASE 8 — PERSONAL DOCUMENT ANALYTICS ("THỐNG KÊ TÀI LIỆU CỦA TÔI")

**Dự án**: DocShare — Website Quản lý và Chia sẻ Tài liệu  
**Môi trường**: Python 3.12 · Django 5.2 LTS · MySQL 8.4 (`document_sharing`) · Bootstrap 5.3 · Chart.js 4.4.3 (CDN)

---

## 1. Mục tiêu & Phạm vi
- Xây dựng trang **"Thống kê tài liệu của tôi"** (`/dashboard/my-statistics/`) cho phép **mọi người dùng đã đăng nhập** (`User`, `Moderator`, `Administrator`, `Superuser`) theo dõi lượt xem, yêu thích hiện tại, bình luận hiển thị, đánh giá, tổng tương tác và lượt tải xuống trên các tài liệu do chính tài khoản mình tải lên.
- Bổ sung cơ chế ghi nhận `Document.views_count` thực tế khi người xem khác truy cập chi tiết tài liệu hợp lệ.
- Không thay đổi phân quyền hiện có của **Admin Dashboard** (`/dashboard/admin/`) và **Moderator Dashboard** (`/dashboard/moderator/`).
- Không thay đổi schema CSDL và không tạo migration mới.

---

## 2. Tệp đã tạo mới & chỉnh sửa
- **Tạo mới**: [templates/dashboard/my_statistics.html](../templates/dashboard/my_statistics.html)
- **Chỉnh sửa**:
  - [documents/views.py](../documents/views.py): cập nhật `Document.views_count` nguyên tử bằng `F('views_count') + 1` trong `document_detail_view` khi `request.method == 'GET' and not is_owner`.
  - [dashboard/urls.py](../dashboard/urls.py): thêm route `my-statistics/` (`dashboard:my_statistics`).
  - [dashboard/views.py](../dashboard/views.py): bổ sung `_doc_count_subquery`, `_short_chart_label`, `PERSONAL_STATS_SORT_OPTIONS` và `my_statistics_view`.
  - [templates/partials/_navbar.html](../templates/partials/_navbar.html): thêm liên kết **"Thống kê của tôi"** trên navbar và menu dropdown người dùng cho mọi tài khoản đã đăng nhập.
  - [dashboard/tests.py](../dashboard/tests.py): bổ sung lớp kiểm thử `PersonalDocumentAnalyticsTest`.

---

## 3. Route, Xác thực & Cô lập quyền sở hữu
- **Route**: `GET /dashboard/my-statistics/` (`dashboard:my_statistics`).
- **Decorator**: `@login_required` và `@require_GET` (khách vãng lai chuyển hướng `302` về trang đăng nhập; `POST` trả về `405 Method Not Allowed`).
- **Cô lập theo `request.user`**:
  - Mọi truy vấn KPI, bảng chi tiết và biểu đồ đều lọc cố định theo `Document.objects.filter(uploader=request.user)` (bao gồm tài liệu `Public`, `Private`, `Pending`, `Approved`, `Rejected` của chính người dùng đó).
  - Không đọc hay chấp nhận `user_id`, `uploader`, `owner` từ URL hoặc query string.
  - Không lộ nội dung bình luận (kể cả bình luận ẩn) hay thông tin tài liệu của người dùng khác.

---

## 4. Định nghĩa chỉ số & Nguồn dữ liệu ORM
- **Tổng tài liệu đã tải lên**: `Count('id')` trên `Document.objects.filter(uploader=request.user)`.
- **Tổng lượt xem**: `Coalesce(Sum('views_count'), Value(0))` trên tài liệu của `request.user`.
- **Lượt yêu thích hiện tại**: `Favorite.objects.filter(document__uploader=request.user).count()` — phản ánh số bản ghi `Favorite` đang tồn tại, không tính lịch sử đã bỏ thích.
- **Tổng lượt tải xuống**: `Download.objects.filter(document__uploader=request.user).count()` — tính các lượt tải thành công đã ghi log (bao gồm cả Khách vãng lai với `user=None`), không tính lượt tải lỗi/403/404.
- **Bình luận đang hiển thị**: `Comment.objects.filter(document__uploader=request.user, is_visible=True).count()`.
- **Tổng lượt đánh giá & Điểm trung bình**: `Rating.objects.filter(document__uploader=request.user).aggregate(Count('id'), Avg('score'))`.
- **Tổng tương tác**: `Lượt yêu thích hiện tại + Bình luận hiển thị + Tổng lượt đánh giá` (không tính `Report`).

---

## 5. Thiết kế Truy vấn Hiệu năng & Tương thích MySQL 8.4
- **Tránh nhân bản kết quả (Cartesian join multiplication)**:
  - Phần KPI sử dụng các truy vấn độc lập từng bảng thay vì join đồng thời `Favorite`, `Comment`, `Rating`, `Download`.
  - Bảng chi tiết từng tài liệu dùng helper `_doc_count_subquery` (`Subquery` tương quan theo `OuterRef('pk')`, `.order_by()`, `.values('document_id').annotate(c=Count('id')).values('c')[:1]` bọc trong `Coalesce(..., Value(0), IntegerField())`).
- **Phòng tránh lỗi MySQL Error 1235**: Không sử dụng sliced `QuerySet` trong `__in`.
- **Sắp xếp & Phân trang xác định**: Whitelist 7 khóa trong `PERSONAL_STATS_SORT_OPTIONS` (`views`, `favorites`, `comments`, `ratings`, `interactions`, `downloads`, `newest`) + tie-breaker (`-id`/`id`); phân trang 10 bản ghi/trang qua `Paginator`.

---

## 6. Giao diện & Biểu đồ
- **Thẻ KPI tổng quan**: Hiển thị 4 thẻ chính (Tổng lượt xem, Tổng tương tác kèm phân tách thành phần, Lượt yêu thích hiện tại, Tổng lượt tải xuống) và 4 thẻ phụ (Tổng tài liệu, Bình luận hiển thị, Tổng lượt đánh giá, Điểm trung bình). Tài khoản rỗng hiển thị `0` và `"Chưa có đánh giá"`.
- **Biểu đồ Chart.js 4.4.3**: 3 biểu đồ cột Top 10 tài liệu (*Lượt xem*, *Yêu thích hiện tại & Lượt tải*, *Tương tác xếp chồng*) truyền dữ liệu an toàn qua `json_script("personal-chart-data")`. Có `<noscript>` và fallback khi `typeof Chart === 'undefined'` để vẫn hiển thị KPI và bảng bình thường. Không vẽ biểu đồ chuỗi thời gian giả cho `views_count`.
- **Bảng chi tiết**: 10 dòng/trang, hiển thị Trạng thái, Hiển thị, Lượt xem, Yêu thích, Bình luận, Đánh giá, Tổng tương tác, Lượt tải.

---

## 7. Kiểm thử & Xác minh thực tế trên MySQL 8.4
- **Migrations**: Không tạo migration mới (`makemigrations --check` → `No changes detected`).
- **System Check**: `python manage.py check` → `System check identified no issues (0 silenced).`
- **Kiểm thử tính năng (`PersonalDocumentAnalyticsTest`)**: **3/3** test methods passed (`11.222s`).
- **Kiểm thử toàn dự án trên MySQL (`test_document_sharing`)**: **143/143** tests passed (`0` failures, `0` errors, `230.536s`).
- **Xác minh HTTP thực tế**:
  - `runserver` (`127.0.0.1:8000`) với khách ẩn danh `GET /dashboard/my-statistics/` → `302 Location: /accounts/login/?next=/dashboard/my-statistics/`.
  - `RequestFactory` + `CaptureQueriesContext` trực tiếp trên 2 tài khoản MySQL thực tế (`vodinhan1` với 0 tài liệu và `vodinhan_moderator` với 3 tài liệu) kèm tham số giả mạo `?user_id=...&uploader=...` → đều trả `HTTP 200` trong `10–13` queries với dữ liệu cô lập đúng từng người dùng.

---

## 8. Giới hạn & Trạng thái cuối
- `Document.views_count` là bộ đếm tích lũy trọn đời (chưa ghi log từng sự kiện xem theo ngày và chưa lọc trùng IP/session khi tải lại trang).
- Biểu đồ sử dụng Chart.js CDN khi có kết nối mạng.
- **Trạng thái**: Hoàn thành, ổn định, 143/143 ca kiểm thử đạt trên MySQL 8.4.
