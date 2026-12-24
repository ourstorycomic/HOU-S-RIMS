# Kiểm tra validate HOU S-RIMS

**Kết quả mới nhất: 3.022/3.022 ca backend trong tám bộ kiểm thử; 40/40 kiểm tra Chrome và 9/9 kiểm tra HTTP trên localhost đạt.** Riêng ma trận validate có 2.410 ca; xem thêm [lượt kiểm tra theo luồng](FLOW_REVIEW.md). Danh mục trường và form hiện có trong các CSV liên kết bên dưới. Các số danh mục là phạm vi rà soát, không phải số thao tác trình duyệt đã nghiệm thu.

Đã chạy lại toàn bộ tám bộ kiểm thử, gồm các kiểm tra số quá lớn, nhãn biểu đồ và luồng mới. Tổng trên không cộng các lần chạy lặp.

Báo cáo này tách kết quả chạy thực tế khỏi danh mục mã nguồn. Bảng CSV có từng ca kiểm tra, chức năng, đường API, trường dữ liệu, tình huống, HTTP và kết quả; không chỉ là danh sách chức năng đánh dấu chung.

- [Kết quả từng ca](validation-cases.csv)
- [Danh mục trường API](validation-field-inventory.csv)
- [Danh mục ràng buộc trên form](validation-form-inventory.csv)
- [Tổng hợp bảy bộ kiểm thử](fix-summary.json)
- [Kiểm tra HTTP trên hệ thống đang mở](live-validation-smoke.json)

Mỗi phép thử trường dữ liệu thay một trường trên yêu cầu hợp lệ, có ca đối chứng gửi thành công. Yêu cầu sai phải trả lỗi có kiểm soát; sau đó so sánh tất cả bảng để phát hiện thay đổi đã ghi ngoài ý muốn. Các ca tải tệp sử dụng thư mục riêng và kiểm tra tệp còn sót. Có thêm ca giả lập lỗi commit để kiểm tra hoàn tác. Các API ghi dữ liệu đều được thử JSON sai cấu trúc, bao gồm các đường tương thích cũ.

## Ràng buộc được rà soát

| Nhóm | Các điểm kiểm tra chính |
|---|---|
| Đăng nhập, đăng ký, cấp tài khoản | Trường bắt buộc, kiểu dữ liệu, tên tài khoản 3–50 ký tự, email, độ dài mật khẩu, giới hạn vai trò, trùng tên/email/mã sinh viên; tài khoản cũ vẫn đăng nhập được. |
| Hồ sơ | Họ tên 100, email 120, điện thoại 20 ký tự và 8–15 chữ số; ngày sinh hợp lệ, tuổi 16–100; GPA hữu hạn từ 0 đến 4; phân quyền đổi thông tin nội bộ. |
| Chuyên môn giảng viên | Quota nguyên 1–50; tối đa 20 hướng nghiên cứu, mỗi hướng 120 ký tự; quyền cập nhật; giữ giá trị hiện có khi mở hộp sửa. |
| Thành tích, kinh nghiệm, kỹ năng | Tên thành tích/dự án 200, kỹ năng 100, vai trò/thời gian 100; mô tả 5.000 ký tự văn bản; ngày đạt hợp lệ từ năm 1950 đến hiện tại, không nhận ngày tương lai. |
| Minh chứng | Đơn vị cấp 200, mã chứng nhận 150; mã có thể bỏ trống khi có nguồn khác; tối đa 10 link HTTPS công khai; giới hạn số tệp/dung lượng/ảnh/PDF; quyền sở hữu, thay phiên bản, lịch sử xác minh và hủy xác minh khi sửa. |
| Xác minh và xét điểm | Đúng người có thẩm quyền, đúng phương thức/quyết định; lý do/căn cứ không rỗng hoặc chỉ chứa định dạng; sinh viên không tự gán trạng thái và điểm; điều kiện xét điểm theo quy chế được lưu riêng. |
| Nhóm và lời mời | Thành viên phải là sinh viên tồn tại, giới hạn 5 người, không trùng; trưởng nhóm, lời mời đang chờ, chấp nhận/từ chối, lý do từ chối; hủy rồi đăng ký lại và khóa ngoại. |
| Đề tài, phân công | Tên 200, mô tả 5.000; đợt/giảng viên tồn tại và hợp lệ; quota, trạng thái duyệt, thành viên xác nhận, điều chuyển và lý do; sai quyền không làm đổi dữ liệu. |
| Đợt NCKH | Tên 3–100; năm học gồm hai năm liên tiếp; ngày kết thúc sau ngày bắt đầu; hạn nộp nằm trong khoảng đợt; kiểm tra cả tạo và sửa, trạng thái và đợt đang hoạt động trùng năm học. |
| Mốc, tiến độ, đợt báo cáo | Mốc thuộc đúng đề tài, hạn hợp lệ/tương lai; tiến độ nguyên 0–100; cờ bắt buộc là boolean; không nhận số thập phân hoặc boolean làm ID/phần trăm; danh sách đề tài hợp lệ và không trùng. |
| Lịch hẹn và lịch rảnh | Ngày giờ, tương lai, kết thúc sau bắt đầu, cùng ngày làm việc, giờ hành chính; khung 10–120 phút; quyền đặt/hủy/phản hồi; chống đặt trùng và không phát lại thông báo khi gửi lại cùng phản hồi. |
| Hội đồng | Đề tài đủ điều kiện hồ sơ, đúng đợt, không trùng hội đồng; một chủ tịch, một thư ký và ít nhất một ủy viên; vai trò không trùng; chặn GVHD theo tùy chọn; lịch giảng viên và phân bổ tự động. |
| Rubric và chấm điểm | Tiêu chí đúng cấu trúc, ID không trùng, tổng 10 điểm, trọng số 100% nếu sử dụng; đủ điểm từng tiêu chí, hữu hạn và trong giới hạn; tổng điểm khớp; kết quả chỉ chốt khi đủ phiếu. |
| Báo cáo và phản hồi | Đề tài/mốc/bản nộp đúng, hạn và trạng thái hợp lệ; quyền duyệt, phiên bản mới nhất, lý do yêu cầu chỉnh sửa; tệp và nội dung được kiểm tra trước khi lưu. |
| Tải tệp | Tệp rỗng, giả PDF/ảnh/Office, đuôi không cho phép, tên tệp; tệp hướng dẫn nhiều phần phải hợp lệ trước khi ghi; hoàn tác và dọn tệp khi lỗi. Kiểm tra cấu trúc không thay thế xác minh nội dung học thuật. |
| Tin nhắn | Nội dung 10.000 ký tự, loại tin, người nhận/nhóm, link và nguồn tệp; tệp thuộc người gửi; kiểm tra cả API phiên làm việc và API JWT cũ. |
| Dữ liệu và thống kê | CSV rỗng/chỉ có tiêu đề, Excel/SPSS hỏng; quyền bộ dữ liệu; cột tồn tại, danh sách cột/biến không trùng, kiểu/cỡ mẫu/phương sai; làm sạch cập nhật dữ liệu và phiên bản. |
| Word, biểu đồ, Power BI, trợ lý | Kiểu và cấu trúc đầu vào, quyền dữ liệu, cột/loại biểu đồ; bảng thống kê và ảnh trong Word; xuất được kết quả thực của cả sáu phân tích; câu hỏi/lịch sử hội thoại và lỗi dịch vụ có kiểm soát. |

## Nhóm lỗi đã xác nhận và sửa trong lượt này

1. Một số API nhận mảng/object cho trường văn bản, nhận boolean hoặc số lẻ làm ID/số nguyên, cắt dữ liệu quá dài hoặc trả 500. Đã thêm hợp đồng kiểu dữ liệu/độ dài dùng chung trước thao tác nghiệp vụ, giữ các kiểm tra nghiệp vụ ở controller.
2. Điểm là số nguyên quá lớn có thể gây tràn khi chuyển sang số thực. Đã đổi thành lỗi đầu vào có kiểm soát và thử lại điểm 0, 0,25, 10 cùng các trường hợp tràn. Danh sách đề tài/thành viên hội đồng và tùy chọn chặn GVHD chưa kiểm tra đủ kiểu; điểm tiêu chí mảng rỗng có thể đi vào nhánh dự phòng. Đã kiểm tra cấu trúc, giá trị và trùng lặp.
3. Đăng ký/cấp tài khoản cho phép trùng mã sinh viên. Đã kiểm tra mã sau khi bỏ khoảng trắng, không phân biệt hoa/thường; thêm chỉ mục duy nhất ở DB để chặn cả ghi đồng thời. Migration dừng nếu gặp dữ liệu cũ trùng, không tự xóa dữ liệu, và được kiểm tra chạy lại trên bản sao.
4. Đường lịch hẹn tương thích cũ bỏ qua một số kiểm tra; lịch hẹn có thể kéo qua đêm; đối chiếu yêu cầu trùng chưa tính đủ nội dung; duyệt lại cùng trạng thái phát thêm thông báo. Đã dùng cùng hợp đồng validate, giới hạn ngày làm việc và xử lý gửi lại.
5. Một số đường tải lên chỉ xét đuôi, nhận PDF rỗng/giả định dạng; dữ liệu Excel/SPSS hỏng trả 500; yêu cầu lỗi có thể để lại tệp. Đã đọc cấu trúc phù hợp, phân loại lỗi đầu vào thành 400, kiểm tra trước khi ghi và bổ sung dọn tệp/hoàn tác.
6. Xuất Word cần kiểm tra cả các hàng của bảng và ảnh, thay vì chỉ xét object ngoài cùng. Đã thêm kiểm tra và đối chứng xuất kết quả thực của sáu phân tích.
7. Form sửa sinh viên/giảng viên thiếu giới hạn nhập, có trường mã sinh viên cho sửa nhưng API không lưu, thông báo lỗi chung chung và select làm mất giá trị cũ khi giá trị không nằm trong danh sách. Đã bổ sung ràng buộc, trạng thái chỉ đọc phù hợp, giữ giá trị select và hiển thị lý do lỗi từ API.

Các lỗi trên là nhóm nguyên nhân; nhiều ca lỗi có thể cùng một nguyên nhân. Không diễn giải số ca bị lỗi ban đầu thành số lỗi độc lập.

## Giới hạn của kết quả

Kiểm thử tự động dùng SQLite riêng, dữ liệu tổng hợp và mô phỏng email/dịch vụ AI. Kiểm tra localhost dùng bản sao dữ liệu dự án, giữ nguyên mật khẩu cũ và không gửi thư ra ngoài. Các ca HTTP không đồng nghĩa với thao tác bấm trực tiếp trên trình duyệt.

Kết nối công cụ trình duyệt tích hợp bị lỗi; lượt rà tiếp đã dùng Chrome headless riêng và kiểm tra được 40 ca, có ảnh ở desktop và viewport 390×844. Chưa xác nhận mọi tương tác, bàn phím, thiết bị và kích thước màn hình. PostgreSQL triển khai thật, truy cập đồng thời/tải lớn, Gmail nhận thư thực tế, Power BI Desktop và nhà cung cấp AI thực tế vẫn cần nghiệm thu riêng. Chỉ mục và migration PostgreSQL có mã tương ứng nhưng không được coi là đã chạy trên DB production.

`validation-field-inventory.csv` ghi số ca trực tiếp theo trường. Dòng không có ca trực tiếp có thể dùng chung helper với đường API đã kiểm tra hoặc được kiểm tra ở bộ nghiệp vụ/tệp khác; danh mục nguồn không phải bằng chứng đã bấm thử trường đó trên giao diện. Không có kết luận hệ thống hết mọi lỗi hoặc mọi tổ hợp dữ liệu đã được thử.

Chạy lại đầy đủ: `.venv\Scripts\python.exe -X utf8 qa/run_checks.py`. Chạy riêng ma trận validate: `.venv\Scripts\python.exe -X utf8 qa/check_validation.py`.
