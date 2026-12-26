# Xóa đợt NCKH có đợt nộp báo cáo

Luồng `DELETE /api/batches/<id>` trước đây xóa đề tài, nhóm, hội đồng và đợt tiến độ cũ nhưng bỏ sót `submission_rounds`. Khóa ngoại từ bảng này đến `batches` chặn giao dịch, trả HTTP 409. Tái hiện bằng một đợt có campaign nháp cũng gặp lỗi; rollback giữ nguyên dữ liệu.

Đối chiếu Supabase bằng giao dịch chỉ đọc xác nhận đợt 28 vẫn tồn tại, có một đề tài, một nhóm và một đợt nộp báo cáo. Không thực hiện xóa dữ liệu production khi chẩn đoán.

Bản sửa dọn liên kết bài nộp, yêu cầu hồ sơ, tài liệu và dấu vết gửi thông báo của các campaign thuộc đợt trước khi xóa campaign và các dữ liệu còn lại. Hàng đợi email đang chờ/lỗi chỉ được hủy nếu thuộc các campaign đang xóa. Dữ liệu đợt khác, tin riêng, tài khoản và các email khác được giữ nguyên. Toàn bộ thay đổi nằm trong một giao dịch; lỗi giữa chừng hoàn tác cả dữ liệu và trạng thái hàng đợi.

Hàm dọn dữ liệu đề tài cũng xóa rõ các liên kết bài nộp và minh chứng trước dữ liệu cha. Không tắt khóa ngoại và không cần đổi schema. Hai cách xử lý nút xóa trên giao diện được gộp về một hàm xác nhận, hiển thị tên đợt và phạm vi xóa vĩnh viễn.

Kiểm thử sử dụng dữ liệu giả, bật khóa ngoại SQLite và chặn SMTP:

- `qa/check_batch_deletion.py`: 6 ca; đợt rỗng, campaign nháp, đầy đủ dữ liệu liên kết/migration cũ, giữ đợt khác, rollback và thử lại, dọn riêng đề tài.
- `qa/check_batch_deletion_browser.mjs`: 5 ca Chrome; khởi tạo campaign, hủy xác nhận, xóa bằng nút thật, giao diện sinh viên sau xóa và kiểm tra lỗi runtime/HTTP.
- Hồi quy: 5 ca xóa đợt báo cáo, 19 ca đợt báo cáo, 60 ca đường đi nghiệp vụ và 11 ca workflow đều đạt.
- Các kiểm tra JavaScript cho biểu mẫu ngày/năm học và `git diff --check` đạt.

Để chạy Chrome, khởi động `qa/serve_browser_review.py` và Chrome headless riêng ở cổng 9227 rồi chạy `node --experimental-websocket qa/check_batch_deletion_browser.mjs`. Bộ kiểm tra xóa batch được đưa vào `qa/run_checks.py` để các lần CI tiếp theo luôn kiểm tra phụ thuộc báo cáo này.
