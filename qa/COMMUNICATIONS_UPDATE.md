# Cập nhật giao diện thông báo và tin nhắn

- Thông báo dùng chung một bố cục ở Sinh viên, Giảng viên, Khoa và các trang phụ: tiêu đề theo sự kiện, người/bộ phận gửi, ngày giờ Việt Nam, nội dung và tài liệu. Bỏ icon trang trí và các khối tiêu đề lặp lại.
- Cửa sổ chi tiết có một vùng cuộn; ngày tháng nằm trong lưới hai cột, tên tài liệu dài được xuống dòng. Không tự điền năm học hoặc ngày hạn khi nội dung chưa công bố.
- Danh sách ưu tiên chưa đọc rồi đến mới nhất; có bộ lọc và tìm thông báo. Bộ đếm lấy toàn bộ thư chưa đọc, không chỉ 30 mục đầu.
- Email đi qua mẫu chung tại bước tạo MIME: header tối giản, cỡ chữ và khoảng cách thống nhất, nội dung/tài liệu/hành động rõ ràng. [Xem các mẫu email](email-previews/index.html). Kiểm thử bằng SMTP giả, không gửi Gmail thật.
- Hội thoại riêng và nhóm có số tin chưa đọc; hội thoại chưa đọc được ưu tiên. Vị trí đọc nhóm lưu riêng theo người dùng. Tin nhắn giữ thứ tự thời gian, phân biệt người gửi và tài liệu đính kèm bằng bố cục đơn giản.
- Dải chữ vàng ở cuối trang test đã được bỏ theo yêu cầu. Mật khẩu và dữ liệu đang test được giữ nguyên.

Kiểm tra bổ sung: `qa/check_communications.py`; kiểm tra tổng hợp: `qa/run_checks.py`. Kết quả ở `communications-results.json` và `fix-summary.json`.

Đã xác nhận HTTP đăng nhập/trang Sinh viên và các asset mới trên máy chủ localhost. Công cụ điều khiển trình duyệt không khả dụng trong lượt này; chưa có nghiệm thu pixel/responsive bằng screenshot trình duyệt. Cần tải lại trang để dùng JavaScript mới.
