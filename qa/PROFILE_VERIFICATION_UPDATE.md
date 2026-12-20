# Hồ sơ cá nhân và xác minh theo từng mục

## Quy tắc đã triển khai

Hồ sơ hiển thị ngay khi lưu. Không có bước Khoa/Admin duyệt toàn bộ hồ sơ sinh viên.

| Trạng thái | Cách hình thành |
|---|---|
| Tự khai | Nội dung chưa có minh chứng đối chiếu đang hiệu lực |
| Có minh chứng, chưa xác minh | Có ảnh/PDF, link tra cứu hoặc đơn vị cấp kèm mã chứng nhận; chưa được người có thẩm quyền đối chiếu |
| Đã xác minh | Giảng viên/Khoa trong phạm vi phụ trách đã ghi phương thức, căn cứ, người thực hiện, thời gian và kết quả |
| Xác thực từ dữ liệu chính thức | Hoạt động từ đề tài đã được duyệt; điểm nghiệm thu chỉ xuất hiện sau khi công bố kết quả |
| Bị từ chối xác minh | Kết quả đối chiếu không hợp lệ hoặc Admin xử lý gian lận, luôn có lý do |

Nguồn ngoài hỗ trợ tối đa 5 ảnh/PDF cho mỗi phiên bản, 10 MB/tệp, tổng 25 MB; thông tin đơn vị cấp, mã chứng nhận và link HTTPS là tùy chọn. Không tự truy cập link nguồn hoặc đánh dấu xác thực dựa trên định dạng tệp. Ảnh được giải mã rồi lưu lại; PDF được kiểm tra cấu trúc và từ chối nội dung chủ động, PDF bị khóa hoặc quá 100 trang. Đây là kiểm tra định dạng, không phải xác thực nội dung hay dịch vụ chống mã độc đầy đủ.

Giảng viên chỉ xác minh sinh viên thuộc đề tài đã duyệt mà mình hướng dẫn, gồm trưởng nhóm và thành viên đã chấp nhận. Khoa chỉ xử lý cùng đơn vị quản lý; tài khoản không tự sửa đơn vị để mở rộng quyền. Admin xem hồ sơ phục vụ quản lý/xử lý gian lận và không có quyền xác minh thông thường. Không ai tự xác minh mình.

Sửa nội dung, họ tên liên quan, GPA hoặc thay minh chứng sẽ hủy hiệu lực xác minh liên quan. Phiên bản, tệp cũ và các hành động đối chiếu được giữ trong lịch sử. Quyền xem tệp áp dụng cho cả API và đường dẫn static đã chuẩn hóa; người ngoài phạm vi chỉ xem thông tin hồ sơ và nhãn trạng thái.

Khoa có thể xác nhận một thành tích đã xác minh đủ điều kiện xét điểm khi ghi rõ quy chế/điều khoản nhà trường. Xác minh thông thường không mặc nhiên cho điểm. Chưa có bảng quy đổi điểm chính thức trong dữ liệu dự án nên hệ thống không tự đặt số điểm; điểm nghiệm thu đã công bố là dữ liệu riêng từ quy trình hội đồng.

## Các lối sử dụng

- Sinh viên: **Hồ sơ năng lực → Chỉnh sửa hồ sơ & ảnh**; thêm/chỉnh sửa từng mục để đính kèm ảnh/PDF hoặc nguồn; **Nguồn & lịch sử** để xem phiên bản và đề nghị xác minh khi cần.
- Giảng viên: hồ sơ khoa học và trang Portfolio đều có ảnh, thành tích, kỹ năng, kinh nghiệm; menu **Xác minh minh chứng** chỉ hiển thị hồ sơ trong phạm vi.
- Khoa: **Xác minh minh chứng**, chọn nguồn/tệp để đối chiếu rồi ghi kết quả, căn cứ và lý do. Hệ thống không xác minh tự động chứng nhận bên ngoài.
- Admin: **Gian lận hồ sơ**, ghi căn cứ xử lý và lý do từ chối.
- **In / Lưu Portfolio PDF** dùng hộp thoại in của trình duyệt, giữ nguyên nhãn trạng thái, người/thời gian xác minh, quy chế xét điểm và nguồn dữ liệu nội bộ của từng mục.

## Kiểm chứng

`qa/check_profile_evidence.py` qua **33/33 ca**, kiểm tra dữ liệu tổng hợp: năm trạng thái, ảnh/PDF thực, tệp giả/hỏng/chủ động, quyền sở hữu và phạm vi người xác minh, đường dẫn static, hồ sơ hiển thị ngay, đề nghị tự nguyện, lịch sử/phiên bản, sửa nội dung hủy xác minh, điểm cần quy chế, Admin chỉ xử lý gian lận, dữ liệu chính thức và nhãn xuất Portfolio. Kết quả được ghi trong `qa/profile-evidence-results.json` và tích hợp vào `qa/run_checks.py`; toàn bộ sáu bộ kiểm tra qua **541/541 ca**.

Bản đang chạy trên localhost trả HTTP 200 cho Portfolio và tài nguyên giao diện của sinh viên, giảng viên, Khoa và Admin; các trang xử lý xác minh/gian lận cũng trả 200 cho đúng vai trò. Xem `qa/profile-live-http-results.json` và `qa/profile-live-check.json`. Đối chiếu bản sao lưu xác nhận 39 tài khoản và các mật khẩu giữ nguyên.

Kiểm tra HTTP và render HTML/JavaScript không thay thế kiểm tra giao diện bằng trình duyệt hoặc xem tệp PDF sau khi in. Trình duyệt điều khiển không khả dụng trong phiên này; chưa xác nhận ảnh chụp bố cục trên thiết bị thật, PDF đầu ra hay dịch vụ tra cứu chứng nhận bên ngoài.

Các bảng mới được thêm bằng migration tương thích; không đổi mật khẩu, không xóa nội dung người dùng. Bản chạy thử tiếp tục dùng cơ sở dữ liệu cục bộ đã có và có bản sao lưu trước cập nhật.
