# Hồ sơ, lịch hẹn, hướng nghiên cứu và email – 28/12/2026

## Luồng cuối cùng

- Chuyên ngành học của sinh viên (`User.major`), bộ môn của giảng viên và hướng nghiên cứu của đề tài (`Topic.field`) là các khái niệm độc lập. Chọn giảng viên không thay hướng nghiên cứu đã chọn và không cập nhật chuyên ngành của sinh viên.
- Gợi ý xét hướng nghiên cứu của đề tài với các hướng giảng viên khai báo. Không dùng tên người, chuyên ngành sinh viên hay bộ môn thay cho hướng nghiên cứu. Bộ lọc mặc định giữ người phù hợp; tùy chọn xem tất cả cho phép tìm người khác hướng.
- Khác hướng trả `409 MENTOR_RESEARCH_MISMATCH`, có bước xác nhận tiếp tục hoặc chọn lại. Chỉ sau xác nhận mới gửi lại với `confirm_research_mismatch: true`. Chỉ tiêu, quyền truy cập, trạng thái thành viên và các khóa hồ sơ đã chấm vẫn được kiểm tra. Khoa chuyển và phê duyệt đồng thời theo quy tắc đã xác nhận.
- `/profile/<id>` là hồ sơ giảng viên chính thức. Các đường dẫn cũ `/mentor/<id>`, `/mentor/detail?id=<id>`, `/student/mentors/<id>` và `/lecturer/dashboard` chuyển tới hồ sơ này. Trang bao gồm hướng nghiên cứu, số nhóm trong năm học, đề tài đã phê duyệt mà giảng viên hướng dẫn hoặc tham gia hội đồng; phân trang 10 đề tài. Không công khai tài liệu hay hồ sơ đang chờ duyệt.
- Giữ bản nháp trước khi từ đăng ký sang xem hồ sơ. Nút chọn giảng viên trên hồ sơ trở lại route đăng ký và chọn đúng ID; nếu đã có đề tài chờ duyệt thì dùng quy trình đổi giảng viên.
- Sinh viên và giảng viên dùng chung component và JavaScript tạo lịch hẹn. Có tiêu đề, nội dung, ngày, giờ bắt đầu/kết thúc; giảng viên có thêm lựa chọn nhắc hẹn, dùng cùng form. Nút gửi chỉ có một handler. Thành công cập nhật lịch tại chỗ; lỗi trùng giờ hiển thị trong form. `/api/calendar/topics` chỉ trả đề tài được phê duyệt, đúng người tham gia/hướng dẫn và đợt hoạt động.

## Email

- Giữ nguyên cơ chế gửi theo `User.email` đã đăng ký. Không thêm email nhận phụ và không chuyển hàng loạt đuôi `.edu` thành `.edu.vn`.
- Hai miền giả lập `hou.edu` và `students.hou.edu` được giữ trong hồ sơ. Thư mới tới các miền này được ghi nhận là bỏ qua với lý do `simulation_address`, không chuyển tới SMTP. Thư tồn cũ vẫn nằm ngoài phạm vi gửi tự động.
- Script nhập dữ liệu tham chiếu không ghi đè email đã có. Bổ sung Date, Message-ID và Auto-Submitted vào thông báo mới; các header không bảo đảm Gmail sẽ đưa thư vào Inbox.
- Đã sửa đúng một địa chỉ liên hệ của tài khoản mà chủ dự án xác nhận và gửi đúng một thư kiểm tra mới qua worker production. Đã quan sát thư nhận được ở Gmail và nằm trong Thư rác. Không gửi lại thư tồn hay đổi địa chỉ của tài khoản khác.

## Kiểm tra

- Bộ API/permission mới kiểm tra việc tách chuyên ngành/hướng nghiên cứu, xác nhận khác hướng, giữ quota, quyền chọn đề tài lịch, route hồ sơ và phân trang, email đăng ký và địa chỉ giả lập.
- Chrome QA kiểm tra hồ sơ hai người khác nhau, chọn từ hồ sơ và giữ nháp, chấp nhận/hủy cảnh báo khác hướng, form chung trên máy tính/điện thoại, tạo lịch ở cả hai vai trò, trùng giờ, nhắc hẹn và không tải lại trang.
- Các ca API và trình duyệt đều dùng tài khoản/tệp/database QA riêng, SMTP giả lập. Production chỉ có sửa địa chỉ đúng tài khoản được người dùng chỉ định và thư kiểm tra mới được yêu cầu.
- 20 ca trình duyệt mới, 15 luồng hồi quy trước đó và 214 kiểm tra render/API đều qua. Bộ chạy QA cấp database riêng theo tên suite để tránh xung đột với các lượt kiểm tra phụ.
- Lượt kiểm thử nghiệp vụ: 3219 kiểm tra qua trong 24 bộ kiểm thử cô lập. Bổ sung một ca ranh giới năm mới Việt Nam/UTC: dữ liệu ngày thành tích tương lai lấy theo đồng hồ ứng dụng, tránh CI ở UTC xem ngày hiện tại tại Việt Nam là “ngày mai”.

Chạy `python -X utf8 qa/run_checks.py`. Kiểm tra trình duyệt: khởi động `qa/serve_profile_calendar_review.py`, mở Chrome CDP cổng 9227, chạy `node --experimental-websocket qa/check_profile_calendar_alignment_browser.mjs`.
