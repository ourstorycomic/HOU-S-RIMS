# Sửa luồng thao tác và hiệu năng

Phạm vi: các ảnh lỗi sinh viên, giảng viên, Khoa và yêu cầu giảm độ trễ đăng nhập/thao tác. Bản sửa giao diện/luồng đã được đẩy lên main ở commit 88c56c1 và triển khai thành công lên Vercel. Phần dưới ghi thêm kết quả đo production và tối ưu truy vấn bổ sung.

## Các thay đổi

| Nhóm phản ánh | Xử lý và kiểm chứng |
|---|---|
| Đăng nhập/tải trang chậm | Loại bỏ context processor sinh viên chạy lặp; gom truy vấn danh sách sinh viên và tải hướng dẫn; thư viện thống kê/vẽ biểu đồ chỉ nạp khi sử dụng. Tệp tĩnh công khai không truy vấn tài khoản/database. |
| Tab chưa mở vẫn gọi API | Chỉ tải lịch, hồ sơ đăng ký, tài liệu mẫu và đợt báo cáo khi mở tab tương ứng. Danh sách sinh viên không được truy vấn/dựng sẵn trên trang khám phá; chuyển tab mới tải qua AJAX. Kiểm thử Chrome kiểm tra danh sách request trên trang đầu và chuyển tab sau đó. |
| Tìm sinh viên theo AJAX | Debounce, hủy request cũ, tìm không dấu, cập nhật HTML qua endpoint có xác thực. Không tải lại cả trang. |
| Số thành viên sai sau khi rời/xóa | Đếm tập ID duy nhất gồm trưởng nhóm và người đã đồng ý; tránh cộng trưởng nhóm hai lần. Tìm kiếm lại lấy trạng thái mới. |
| Thiếu lời mời ở đầu trang | Truy vấn lời mời không phụ thuộc việc người dùng có đề tài hay không; người từ chối không được coi là thành viên đã tham gia. |
| Xóa thành viên và hủy đề tài | Hộp xác nhận SweetAlert; xóa thất bại không tự xóa hàng trên màn hình và không tự gán nhóm về 0. |
| Trưởng nhóm/thành viên từ chối | Đồng bộ trạng thái khi dựng HTML, gọi API và polling; không biến trưởng nhóm thành thành viên thường. Bộ nhớ phía trình duyệt được cập nhật theo trạng thái server. |
| Thanh tiến trình đăng ký | Chờ GVHD: 33%, chờ Khoa: 66%, duyệt xong: 100%; payload trang và cập nhật trực tiếp nhất quán. |
| Bảng/định dạng trả lời trợ lý | Bộ dựng Markdown hỗ trợ bảng, tiêu đề, danh sách, đoạn mã và chữ đậm; nội dung HTML đầu vào được escape. |
| Tin nhắn có dấu `**`, bong bóng không đồng nhất | Chữ đậm được dựng sau bước lọc HTML; bong bóng tạm dùng cùng lớp hiển thị với tin đã gửi. |
| Có nhóm nhưng còn thông báo chưa có nhóm | Khi cập nhật nhóm trực tiếp, xóa thông báo trống cũ. |
| Ảnh chat mở sang trang khác | Popup xem ảnh có nút đóng, ảnh giới hạn theo chiều cao màn hình. |
| Mô tả/yêu cầu hướng dẫn co quá nhỏ | Cho nội dung giãn trong cột, giữ khu vực nút ổn định; hỗ trợ nội dung dài và màn hình hẹp. |
| Soạn thảo hiện 0 từ/0 ký tự | Đồng bộ bộ đếm và textarea từ sự kiện input; bổ sung hàm đồng bộ cho ghi chú đồng ý/từ chối hướng dẫn. |
| Đợt đăng ký chưa mở | Không dùng các đợt đã hoàn thành làm lựa chọn thay thế cho đăng ký mới. Máy chủ vẫn kiểm tra trạng thái và thời gian nhận đăng ký. |
| Đợt báo cáo dạng dropdown khó hiểu | Hiện các nút lựa chọn đợt và trạng thái, tách mục lịch sử; từng loại báo cáo có các đợt độc lập và nhiều lần tiến độ. |
| Tiến độ/tổng kết/slide không tải được | Đã kiểm thử tạo đợt, công bố, nộp PDF thật, GVHD duyệt và Khoa duyệt cho cả bốn loại. Nếu Khoa chưa công bố đợt tương ứng, hệ thống giải thích và chặn nộp. |
| Đề tài chưa có tên chính thức | Bổ sung nhắc cập nhật tên ở cổng nộp báo cáo. |
| Khoa thấy hồ sơ trước GVHD | Giữ khả năng tra cứu nhưng ghi rõ “Chờ GVHD”; API từ chối quyết định cấp Khoa trước khi GVHD duyệt. Đã kiểm thử cả bốn loại báo cáo. |
| Quyết định Khoa và hạn nộp lại | Lựa chọn trực tiếp bằng radio thay cho dropdown; hạn nộp lại của GVHD và Khoa dùng `datetime-local`. |
| Lịch tràn trang/khung trắng lớn | Bỏ giãn toàn bộ chiều cao cột lịch, cố định hợp lý chiều cao ô ngày; kiểm tra không tràn ngang ở 390/768 px. |
| Đặt lịch trùng/giờ quá khứ | Chặn lịch chồng của nhóm và GVHD, khóa theo người tham gia khi tạo; vẫn cho phép lịch nối tiếp. Kiểm tra thời gian quá khứ ở server. |
| Nhiều sự kiện trong một ngày | Nút “sự kiện khác” mở danh sách ngày, có thể mở chi tiết từng sự kiện. |
| Thành tích Scopus viết cố định | Xóa thẻ quảng bá không dựa trên dữ liệu ở lịch giảng viên. |
| Form cột mốc | Nhãn tiếng Việt, dấu bắt buộc và chọn ngày giờ trực tiếp. |
| Nút xác nhận nổi sai vị trí, nút tải bị bóp, hover chữ trắng | Thanh xác nhận nằm trong luồng nội dung; chuẩn hóa chiều rộng tối thiểu, xuống dòng, màu hover và bố cục nút trên màn hình hẹp. |
| Tìm lịch sử theo tệp/ngày | Thêm ô tìm nội dung/tên tệp và khoảng ngày; lọc trên dữ liệu đã tải, không gọi lại API mỗi ký tự. |

## Số đo local

- Khởi tạo ứng dụng trước tối ưu import: 8.055, 8.053, 7.880 giây.
- Sau tối ưu import: 4.316, 4.407, 4.379 giây; trung vị giảm khoảng 46%.
- Danh sách 156 sinh viên: 4 truy vấn, khoảng 6–7 ms trong SQLite kiểm thử.
- Đăng nhập và dựng trang với tài khoản giả, ứng dụng đã chạy: khoảng 0.28–0.33 giây.

Đây là số đo trên máy local và dữ liệu kiểm thử. Độ trễ Vercel/Supabase thực tế còn phụ thuộc cold start, vùng triển khai, mạng và cấu hình database; chưa đo lại production trong đợt này.

## Kiểm thử tái lập

```powershell
python -X utf8 qa/run_checks.py
python -X utf8 qa/check_workflow_polish.py
node qa/check_chat_send.js
node --experimental-websocket qa/check_browser_flows.mjs
```

Lệnh Chrome cần máy chủ `qa/serve_browser_review.py` ở cổng 5056 và Chrome headless riêng ở cổng 9227. Các bộ kiểm thử dùng database/tài khoản giả và vô hiệu hóa SMTP. Không dùng dữ liệu production để chạy các ca tạo/xóa.

Kết quả được lưu tại `qa/fix-summary.json`, `qa/browser-flow-results.json`; các log `qa/final-*.log` chứa chi tiết từng bộ kiểm thử. Kiểm tra Chrome bao gồm màn hình các vai trò, nộp tệp, duyệt, AJAX, bộ đếm, popup, chuyển tab và responsive.

Không tự xóa các cuộc hẹn hoặc hồ sơ cũ trên database thật. Những bản ghi trùng đã được tạo trước bản sửa cần được đối chiếu trước khi hợp nhất/xóa.

## Kết quả xác nhận cuối

- Backend: 3,192 kiểm tra đạt, 0 thất bại, trong 15 bộ kiểm thử.
- Chrome: 71 kiểm tra đạt, 0 thất bại; không ghi nhận exception JavaScript chưa xử lý hoặc HTTP 404/5xx nội bộ trên các trang đã kiểm tra.
- Kiểm tra cú pháp Python/JavaScript và `git diff --check`: đạt.
- Dữ liệu cũ trên production và độ trễ Vercel thực tế chưa được thay đổi/đo lại trong đợt sửa này.

## Kiểm tra production và tối ưu bổ sung

Commit 88c56c1 triển khai thành công; kiểm tra đăng nhập tài khoản sinh viên, các trang đăng ký, thành viên, lịch, nộp báo cáo và đăng xuất đều trả HTTP 200. Các tệp JS/CSS trên tên miền production khớp bản nguồn.

Số đo production đầu tiên vẫn chậm: đăng nhập khoảng 15.36 giây; các trang sinh viên khoảng 11.16–11.80 giây. Vì vậy đã bổ sung:

- Đọc chỉ tiêu giảng viên bằng một truy vấn thay vì truy vấn từng người. Kiểm tra cấp phát thực tế vẫn đọc thiết lập hiện hành.
- Nạp cùng lúc quan hệ đề tài/batch của giảng viên để tránh truy vấn lặp khi dựng dữ liệu trang.
- Chỉ định region `hnd1` trong `vercel.json`, khớp vùng Supabase `ap-northeast-1` (Tokyo).

Phép đo local với cùng database Supabase, mọi giao dịch chỉ đọc: 60 xuống 28 truy vấn; thời gian dựng trang 6.811 xuống 3.652 giây. Không sửa bản ghi production. Cần phân biệt số đo này với thời gian HTTP trên Vercel sau deployment mới.

Kiểm thử bổ sung: thêm 60 giảng viên không làm số truy vấn trang tăng theo từng giảng viên; thay chỉ tiêu được phản ánh ngay ở lần đọc tiếp theo. Kiểm tra cấu hình `vercel.json` với schema chính thức đạt.

Deployment c268a58 đã được xác nhận trên production, region hnd1. Đăng nhập khoảng 1.96 giây; các trang đăng ký, thành viên, lịch và nộp báo cáo khoảng 0.62–1.05 giây; tìm thành viên AJAX khoảng 0.26 giây. Đây là số đo một lượt với ứng dụng đang hoạt động, không phải cam kết thời gian cho mọi phiên truy cập.

## Đồng bộ khung chat và lịch

- Tin nhắn đang gửi và đã lưu dùng chung hàm dựng HTML, font, padding và trạng thái. Bỏ khoảng trắng thụt dòng trong phần nội dung và giữ chỗ thanh cuộn để tin dài không đổi chiều rộng khi danh sách bắt đầu cuộn. Nhãn dán cũng dùng chung hàm dựng.
- Chọn một sự kiện trong danh sách lịch ngày sẽ đóng danh sách trước khi mở chi tiết; không giữ hai lớp popup chồng nhau.
- Trên desktop, lịch và cột thông tin có chiều cao theo phần màn hình còn lại và cuộn riêng. Thông báo có nút thu gọn, danh sách được giới hạn chiều cao; phần hỗ trợ được rút gọn. Mobile tiếp tục xếp thành một cột.
- Kiểm thử: 97 ca Chrome đạt, không có exception JavaScript chưa xử lý hoặc HTTP 404/5xx nội bộ; 45 kiểm tra hồi quy đạt; 10 kiểm tra gửi tin đạt. Bao gồm 24 ca đo kích thước trước/sau gửi ở chiều rộng 1558px và 390px, cả chat nhóm và cá nhân. Dữ liệu trả về trong các ca đo được mô phỏng từ đúng payload gửi đi, không tạo tin thử trên production.

## Hộp thư, phân trang và hội thoại

- Bỏ tiêu đề chọn đợt và các nút lặp ở cổng nộp báo cáo. Giữ thời hạn, thông báo chi tiết và yêu cầu tệp; nếu có nhiều kỳ cùng loại, chỉ hiện một lựa chọn gọn. Lịch sử bao gồm các kỳ trước, không cần nút chuyển sang dữ liệu cũ.
- Danh sách thành viên dùng API phân trang 12 người; thông báo 10 mục; lịch sử báo cáo 6 bản nộp. Tìm kiếm/bộ lọc được áp dụng trước phân trang. Giảng viên và các bảng dài dùng phân trang giao diện 12 mục, vẫn tìm trên toàn bộ danh sách đã nạp. Các endpoint thông báo/báo cáo giữ cách trả cũ khi không có tham số phân trang để tương thích những màn hình khác.
- Hồ sơ công khai có nút nhắn riêng theo người nhận; xác nhận cho sinh viên, giảng viên, Khoa và quản trị. Thay thông tin khoa lặp trên hồ sơ/thẻ thành viên bằng chuyên ngành, bỏ emoji ở bộ lọc trạng thái.
- Chat hiển thị danh sách và hội thoại thành hai trạng thái riêng, có nút quay lại; không xếp danh sách lên trên khung chat trên điện thoại. Số ở menu là tổng tin nhóm/cá nhân chưa đọc, không còn là số nhóm tham gia. Hội thoại chưa đọc được đánh dấu và ưu tiên lên đầu; đọc xong sẽ đồng bộ lại số đếm.
- Hộp thư dùng một popup: danh sách bên trái và nội dung/tệp/thao tác bên phải; chuyển thông báo giữ nguyên popup. Điện thoại có trang danh sách và trang nội dung với nút quay lại. API đọc từng mục kiểm tra quyền sở hữu.
- Chạy các bộ kiểm thử cô lập và Chrome trên dữ liệu giả. Các kiểm tra mới bao gồm phân trang, tìm kết quả ngoài trang đầu, quyền đọc thông báo, chuyển loại báo cáo sau khi mở từ thông báo, nhận/đọc tin nhóm và tin riêng, khung chat và hộp thư ở 1558px/390px. 106 ca luồng Chrome và 6 ca kiểm tra giao diện/vai trò bổ sung đạt; không có lỗi JavaScript chưa xử lý hoặc HTTP 404/5xx trong lượt kiểm tra.

Kết quả backend của đợt thay đổi này: 3.198 kiểm tra cô lập trong 15 bộ; gồm 2.476 kiểm tra validation. Không thay schema hoặc dữ liệu production. Các tệp kết quả đầy đủ được tạo bởi `qa/run_checks.py`.
