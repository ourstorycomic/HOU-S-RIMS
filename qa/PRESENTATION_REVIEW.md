# Chuẩn hóa mã nguồn, giao diện và tài liệu

## Thay đổi

- Thay ghi chú đánh số công việc, tiêu đề phiên bản sửa và nhận xét về quá trình phát triển bằng mô tả chức năng.
- Loại bỏ log khởi tạo và theo dõi thao tác khỏi console; giữ thông báo lỗi phục vụ chẩn đoán.
- Đổi module hành động dùng chung thành `static/assets/js/portal.js`, cập nhật liên kết và phiên bản tài nguyên để trình duyệt nạp mã mới.
- Loại bỏ 23 script chỉnh sửa một lần không còn được sử dụng; giữ bộ kiểm tra, công cụ vận hành và báo cáo kiểm thử.
- Thống nhất thuật ngữ menu, tiêu đề, thông báo và nhãn thao tác; giảm biểu tượng trang trí và câu chữ quảng bá.
- Thay số lượng viết cố định ở trang khám phá bằng số mục đang hiển thị trong dữ liệu.
- Trang phân tích sử dụng thông tin tài khoản, ảnh đại diện và thông báo thực tế; bỏ thông báo mẫu và năm học chọn sẵn không có tác dụng.
- Sửa liên kết lịch giảng viên trên trang phân tích, bổ sung kiểm tra hồi quy cho cả bốn vai trò.
- Viết lại README theo cấu trúc chức năng, cài đặt, cấu hình, nâng cấp dữ liệu, vận hành và kiểm thử.

Tên tính năng trợ lý AI và thông tin nhà cung cấp cần cho tích hợp được giữ đúng chức năng. Thông tin tác giả, bản quyền thư viện và nhãn xác minh hồ sơ được giữ nguyên.

## Kiểm chứng

Bản cập nhật qua **541/541 ca kiểm tra tự động**, không có ca không đạt. `qa/run_checks.py` kiểm tra cú pháp, template, JavaScript, quyền truy cập và các luồng nghiệp vụ. Kết quả tổng hợp tại `qa/fix-summary.json`; kiểm tra vai trò trang phân tích tại `qa/fix-regression-results.json`.

`qa/presentation-live-http-results.json` ghi nhận 24 lượt HTTP thành công trên bản localhost, gồm trang chính, phân tích, Portfolio và tài nguyên JavaScript của sinh viên, giảng viên, Khoa, Admin. Các tài khoản dự án vẫn đăng nhập được bằng mật khẩu hiện có.

Kiểm tra HTTP và render không thay thế nghiệm thu trực quan trên trình duyệt/thiết bị thật. Không có thay đổi dữ liệu nghiệp vụ, mật khẩu hoặc triển khai ra môi trường công khai trong cập nhật này.
