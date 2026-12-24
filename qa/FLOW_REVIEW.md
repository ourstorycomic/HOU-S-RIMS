# Rà soát lại theo luồng nghiệp vụ

**Kết quả cuối: 3.022/3.022 ca backend trong tám bộ kiểm thử; 60 kịch bản luồng mới với 203 bước HTTP; 40/40 kiểm tra Chrome thực tế đạt.** Luồng mới đã nằm trong tổng backend, không cộng hai lần. Chrome kiểm tra ở viewport desktop và 390×844, dùng dữ liệu riêng. Kiểm tra HTTP sau khi nạp bản sửa vào localhost đạt 9/9 ca.

Lượt này kiểm tra chuỗi thao tác và trạng thái sau từng bước, gồm cả gửi lại yêu cầu, thao tác sau phê duyệt, sai quyền và lỗi lưu giữa chừng. Kết quả từng bước nằm trong [flow-path-cases.csv](flow-path-cases.csv), chi tiết và lỗi nếu có nằm trong [flow-path-results.json](flow-path-results.json).

## Các lỗi mới đã tái hiện và sửa

| Luồng | Lỗi đã xác nhận | Hành vi sau sửa |
|---|---|---|
| Từ chối lời mời → tiếp tục gửi → duyệt | Gọi lại “tiếp tục gửi” có thể kéo đề tài đã duyệt về `pending`; gửi lại làm phát thông báo trùng. | Chỉ chuyển từ trạng thái chờ thành viên. Gửi lại hồ sơ đã gửi không thay đổi dữ liệu hoặc phát lại thông báo. |
| Mời, thêm, xóa thành viên | Có thể thay danh sách sau phê duyệt; xóa người cuối đang chờ làm hồ sơ kẹt; ID sinh viên và ID dòng thành viên có thể trùng và xóa nhầm người. | Chặn sửa danh sách đã chuyển phê duyệt. Đồng bộ lại trạng thái khi thay danh sách nháp; tách rõ endpoint xóa theo dòng thành viên và theo mã người dùng. |
| Chọn/đổi giảng viên khi chờ thành viên | Nhóm đổi mentor nhưng đề tài/đăng ký vẫn trỏ giảng viên cũ; phản hồi API luôn báo đã gửi dù còn người chưa xác nhận. | Cập nhật đồng nhất nhóm, đề tài và đăng ký; phản hồi đúng trạng thái; chỉ gửi giảng viên khi danh sách đã xác nhận. |
| GVHD → Khoa → hồ sơ chính thức | Trạng thái `TopicRegistration` không theo quyết định; nhóm rỗng có thể được duyệt; phân công có thể duyệt cả nhóm chưa xác nhận; gọi lại quyết định phát thông báo trùng. | Kiểm tra trưởng nhóm và 1–5 thành viên đã xác nhận, chặn điều chuyển chưa đủ điều kiện, đồng bộ trạng thái đăng ký và xử lý gửi lại. |
| Duyệt chính thức → từ chối | API từ chối đăng ký có thể hạ hồ sơ đã phê duyệt. | Không dùng thao tác từ chối đăng ký để hủy hồ sơ đã được phê duyệt hoặc đưa vào hội đồng. |
| Nhận xét cũ → yêu cầu sửa → duyệt lại | API nhận xét tương thích cũ giữ lại phê duyệt Khoa khi GV yêu cầu sửa; sau đó có thể quay lại đủ điều kiện hội đồng mà chưa được Khoa duyệt lại. | Thay quyết định GVHD hủy hiệu lực duyệt Khoa; cần duyệt lại theo đúng thứ tự. |
| Báo cáo → hội đồng → phiếu chấm → công bố | Vẫn đổi được căn cứ hồ sơ sau khi đã chấm/công bố; chấm/công bố không kiểm tra lại điều kiện báo cáo; công bố lại gửi thông báo trùng. | Khóa sửa căn cứ khi đã có phiếu chấm; kiểm tra lại hồ sơ trước chấm/công bố; giữ quy trình Khoa mở lại kết quả để chỉnh phiếu; công bố cùng kết quả không phát lại. |
| Đặt khung giờ → lịch chung → hủy/từ chối | Xóa lịch có thể vướng khóa ngoại; từ chối lịch vẫn giữ slot đã đặt; đợt mới làm ẩn booking cũ; không có đợt active vẫn có thể đặt vào đợt đã đóng. | Hủy/từ chối lịch đặt giải phóng slot và thông báo đúng người. Booking cũ còn xem/hủy được; chỉ tạo booking mới cho nhóm ở đợt hoạt động. |
| Nhóm chat → đổi tên đề tài | Giao diện gửi `/api/topics/0/update-title` kèm `group_id` nhưng boundary từ chối 404 trước khi tìm đề tài. | Giải quyết đề tài từ nhóm trước khi kiểm tra quyền; vẫn chặn người ngoài và sửa hồ sơ đã có phiếu chấm. |
| Tải dữ liệu → làm sạch → lưu/đọc lại | Lưu thất bại vẫn đổi cache; snapshot đã đổi nhưng metadata cũ; hai worker có cùng số phiên bản che mất thay đổi của nhau. | Làm việc trên bản sao; ghi snapshot bất biến riêng, công bố bằng thay metadata nguyên tử; dùng revision riêng để phát hiện thay đổi giữa worker; dọn file tạm khi thất bại. |
| Hết hạn dữ liệu → bảo trì | Cache có thể giữ dữ liệu đã xóa; phiên bản snapshot mới cần được dọn cùng bộ dữ liệu. | Dọn nguyên bộ snapshot/cache của dữ liệu hết hạn; giữ tương thích snapshot cũ; metadata hỏng của một bộ không làm dừng việc dọn các bộ khác. |
| Ghi hồ sơ → tạo thông báo | Một số lệnh commit hồ sơ trước khi tạo thông báo, nên báo lỗi 500 nhưng dữ liệu/tệp đã được lưu. | Gom thay đổi hồ sơ và thông báo trong một transaction ở các đường đã kiểm tra; khi lỗi hoàn tác và dọn tệp mới. Các ca thử chủ động gây lỗi ở đăng ký, quyết định, nộp/duyệt báo cáo, nhận xét, biên bản và đợt tiến độ. |
| Trang đề tài Khoa chạy trên Chrome | Biến `currentTopicFilterStatus` bị khai báo hai lần giữa script dùng chung và inline, làm một đoạn mã bị lỗi; mã phê duyệt trùng dùng cấu trúc quota cũ. | Dùng một bộ lọc và một hàm phê duyệt chung; đọc đúng quota/người hướng dẫn; có xác nhận/hủy và yêu cầu chọn người phù hợp còn chỉ tiêu khi cần điều chuyển. |

## Phạm vi kiểm tra

- Luồng đầy đủ: đăng ký → chờ thành viên → GVHD → Khoa → đề cương → báo cáo tiến độ bắt buộc → tổng kết → hội đồng → ba phiếu → điểm trung bình → công bố → biên bản/thông báo.
- Nhánh từ chối, xóa người chờ, đổi giảng viên, gửi lại quyết định, sai quyền, chấm không đủ hồ sơ, Đạt/Không đạt và mở lại kết quả.
- Hồ sơ: cung cấp nguồn → yêu cầu xác minh → xác minh đúng phạm vi → sửa thông tin → mất hiệu lực xác minh → xem bản in; giữ các bộ kiểm thử hồ sơ, tệp, quyền và lịch sử đã có.
- Chat: chưa chấp nhận không được gửi nhóm; chấp nhận rồi gửi/đọc được; chat riêng; đổi tên qua đường giao diện đang dùng.
- Dữ liệu: tải CSV → làm sạch → xóa cache → thống kê → biểu đồ → xuất Word → Power BI; người khác không được truy cập; lưu lỗi, metadata lỗi, phiên bản cũ và worker khác.
- Tám bộ kiểm thử chạy tuần tự, dữ liệu tổng hợp và thư mục riêng. Không dùng DB thật để thử chuyển trạng thái hoặc tạo lỗi.
- [Đối chiếu dữ liệu đang dùng thử](local-data-flow-audit.json) thực hiện ở chế độ chỉ đọc: khóa ngoại, giảng viên nhóm/đề tài/đăng ký, trạng thái đăng ký, danh sách đã duyệt, liên kết booking/lịch và số phiếu cho kết quả công bố.

## Nghiệm thu trình duyệt

Công cụ trình duyệt tích hợp bị lỗi kết nối. Đã bổ sung Chrome headless thật với profile riêng, máy chủ QA riêng ở 5056, tài khoản tổng hợp và SMTP bị chặn. Không điều khiển cửa sổ hoặc phiên đăng nhập riêng của người dùng.

[browser-flow-results.json](browser-flow-results.json) ghi kết quả thao tác modal, thanh soạn thảo, thêm nhiều nguồn, lưu/đọc lại, giới hạn ngày, hồ sơ giảng viên, bộ lọc đề tài, hộp xác nhận phê duyệt và tải các trang theo vai trò. Có thu thập exception JavaScript và HTTP lỗi nội bộ. [Ảnh hồ sơ desktop](browser-student-portfolio.png), [ảnh hộp thoại ở viewport 390×844](browser-mobile-profile-dialog.png) sử dụng toàn bộ dữ liệu giả.

Đây không phải kết luận mọi nút ở mọi màn hình đã được bấm trên mọi thiết bị. Chưa nghiệm thu PostgreSQL production/concurrency tải lớn, Gmail nhận thư thật, chất lượng phản hồi nhà cung cấp AI, Power BI Desktop hoặc hộp thoại in PDF của hệ điều hành. Công bố outbox và giao SMTP vẫn có các giới hạn được ghi ở [FIX_REPORT.md](FIX_REPORT.md).

## Chạy lại

- Toàn bộ backend: `.venv\Scripts\python.exe -X utf8 qa/run_checks.py`.
- Riêng các nhánh luồng: `.venv\Scripts\python.exe -X utf8 qa/check_flow_paths.py`.
- Chrome: khởi chạy `qa/serve_browser_review.py` trên 5056, Chrome headless với profile QA riêng và CDP tại 127.0.0.1:9227; sau đó `node --experimental-websocket qa/check_browser_flows.mjs`. Script đóng browser context/profile thử sau khi kết thúc.

Không chạy đồng thời các script backend dùng `audit.sqlite.db`. Máy chủ kiểm tra Chrome sử dụng DB riêng `browser-review.sqlite.db`.
