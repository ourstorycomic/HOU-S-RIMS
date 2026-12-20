# Báo cáo kiểm thử và rà soát HOU S-RIMS

> Đây là baseline **trước sửa**, giữ lại để đối chiếu lỗi. Kết quả sau sửa và các giới hạn nghiệm thu được cập nhật trong [FIX_REPORT.md](FIX_REPORT.md).

Kiểm tra trên mã nguồn hiện có trong workspace ngày 19/12/2026. **Chưa đủ điều kiện kết luận hệ thống ổn để dùng thật hoặc nghiệm thu toàn bộ.** Luồng chính đi được khi dữ liệu hợp lệ, nhưng có lỗi phân quyền nghiêm trọng, lỗi JavaScript, sai toàn vẹn dữ liệu và nhiều ca biên làm hỏng quy trình.

- Kiểm kê **104 file nguồn/cấu hình, 41,425 dòng**, 173 hàm route; Flask đăng ký 184 rule, gồm route framework/static.
- **412 kiểm tra: 315 qua, 97 không đạt**. Có 52 ca parse Python, 49 ca compile template; các ca còn lại gồm page/API/luồng tích hợp. Đây là số assertion, **không phải số lỗi độc lập hoặc tỷ lệ bao phủ dòng code**.
- Kiểm tra cú pháp 6 file JavaScript tĩnh đều qua; 2 khối JavaScript sinh từ template không qua. 36 trang render đã kiểm script/handler/asset cục bộ.
- Dùng SQLite giả lập trong qa/ với **foreign_keys=ON**, tài khoản và tài liệu giả, chặn SMTP và không nạp .env. Không sửa mã ứng dụng, không ghi Supabase hoặc DB đang dùng, không gửi email thật.
- SQLite instance/database.db chỉ được mở read-only để xem số lượng/schema/role. Dữ liệu này có 39 user và không có Batch/Topic; **không suy ra đó là trạng thái của Supabase**.
- Trình duyệt tích hợp không kết nối được localhost:5055; không có bằng chứng nghiệm thu giao diện bằng screenshot, responsive/cross-browser hoặc thao tác trình duyệt hoàn chỉnh. Không đánh dấu các mục đó đã đạt.

## Lỗi cần ưu tiên trước buổi báo cáo

1. A01–A07: khóa API vượt quyền, bảo vệ tài liệu/chat/đường dẫn file, thu hồi thông tin SMTP trong code.
2. A08–A11: sửa JavaScript trang Đề tài/Hội đồng, hủy lịch và hủy đề tài.
3. A12–A23: thống nhất đăng ký, xác nhận thành viên, quota, hồ sơ đủ điều kiện và chấm/chốt kết quả.
4. A24, A34–A35: bảo đảm phân tích dùng dữ liệu sau làm sạch và mô tả nghiên cứu đúng kết quả tính toán.
5. A28–A33: hoàn thiện email, cron, đồng bộ nhóm chat và các nút đang chỉ mô phỏng.

## Luồng tích hợp đã thực hiện

Đăng ký 2 SV → chờ thành viên → chấp nhận lời mời → chờ GVHD → GVHD đồng ý → Khoa duyệt → đổi tên chính thức → nộp đề cương và tổng kết → GVHD/Khoa duyệt từng bài → tạo hội đồng → 3 thành viên chấm 8/7/9 → điểm trung bình 8 → upload biên bản → SV nhận danh sách thông báo. **Ca này qua Flask test_client, không phải E2E trình duyệt.** Các chuyển trạng thái hiện có vẫn thiếu kiểm soát như bảng lỗi dưới đây.

## Các vấn đề đã phân loại

P0: có thể sửa/xóa/lộ dữ liệu vượt quyền. P1: chặn luồng chính hoặc làm sai dữ liệu nghiệp vụ. P2: chức năng thiếu/sai, vận hành hoặc tính đúng đắn chưa đủ. P3: validation phụ. Mức ưu tiên là đánh giá kỹ thuật trong phạm vi thử nghiệm này.

### A01 — P0 — API quản trị thiếu xác thực và phân quyền

**Bằng chứng:** Đã tái hiện. Người chưa đăng nhập và sinh viên tạo được đợt, hội đồng; người chưa đăng nhập sửa rubric, công bố kết quả, xóa sinh viên không có liên kết và xóa đợt. Thực tế trả 200/201 thay vì 401/403.
**Vị trí:** [API/routes/batches.py:8](D:/HOU-S-RIMS/API/routes/batches.py:8).
**Xử lý:** Áp dụng kiểm tra đăng nhập + vai trò tại blueprint và quyền trên từng đối tượng; kiểm thử ma trận anonymous/student/lecturer/faculty/admin.

### A02 — P0 — Duyệt đề tài vượt quyền và ép người đã từ chối tham gia nhóm

**Bằng chứng:** Đã tái hiện. API /topics/{id}/approve cho người chưa đăng nhập duyệt; faculty-approve cập nhật toàn bộ GroupMember thành accepted, kể cả thành viên đã rejected.
**Vị trí:** [API/routes/topics.py:1374](D:/HOU-S-RIMS/API/routes/topics.py:1374).
**Xử lý:** Ràng buộc mentor hiện tại, trạng thái chuyển tiếp hợp lệ; chỉ nhóm đã xác nhận mới được chuyển duyệt, giữ nguyên việc từ chối.

### A03 — P0 — Hồ sơ người khác sửa/xóa được; giảng viên ngoài đề tài vẫn đổi tên được

**Bằng chứng:** Đã tái hiện. PUT /api/profile/3 không cần đăng nhập; DELETE /api/profile/6 cũng trả 200. Lecturer không phụ trách đổi được tên đề tài đã phê duyệt. GET chi tiết nhóm và danh sách thành viên cũng không cần đăng nhập.
**Vị trí:** [API/routes/profile.py:46](D:/HOU-S-RIMS/API/routes/profile.py:46).
**Xử lý:** Chủ hồ sơ chỉ sửa trường cho phép; Khoa/Admin sửa theo quyền; GV chỉ thao tác đề tài được giao. Có lịch sử đổi tên sau phê duyệt.

### A04 — P0 — Chat nhóm công khai qua API, cho giả người gửi

**Bằng chứng:** Đã tái hiện. GET chat nhóm trả nội dung cho anonymous và sinh viên ngoài nhóm; POST từ ngoài nhóm thành công; anonymous gửi sender_id của người khác thành công.
**Vị trí:** [API/routes/chat.py:17](D:/HOU-S-RIMS/API/routes/chat.py:17).
**Xử lý:** Bắt buộc session; người gửi lấy từ session; kiểm tra thành viên accepted/joined hoặc mentor được giao ở cả đọc, gửi và media.

### A05 — P0 — Nộp và đọc tài liệu của đề tài khác không bị chặn

**Bằng chứng:** Đã tái hiện. Sinh viên ngoài nhóm và anonymous truyền uploader_id đều nộp thành công; danh sách bài nộp trả cho anonymous.
**Vị trí:** [API/routes/submissions.py:34](D:/HOU-S-RIMS/API/routes/submissions.py:34).
**Xử lý:** Kiểm tra vai trò, thành viên nhóm, trạng thái đề tài; bỏ tin cậy uploader_id do client gửi. File riêng tư cần đi qua route có quyền.

### A06 — P0 — Làm sạch dữ liệu cho phép đường dẫn ra ngoài uploads

**Bằng chứng:** Đã tái hiện trên file QA. Chỉ dùng file CSV giả lập trong qa/: dataset_id chứa ../ khiến API đọc và ghi đè CSV nằm ngoài thư mục uploads. Không thử trên tài liệu của người dùng.
**Vị trí:** [routes/cleaning.py:20](D:/HOU-S-RIMS/routes/cleaning.py:20).
**Xử lý:** Resolve đường dẫn và kiểm tra nằm trong upload root; dùng dataset ID do server cấp, gắn chủ sở hữu. Áp dụng cho plot/assistant/export có cùng cách ghép đường dẫn.

### A07 — P0 — Thông tin bí mật ghi trực tiếp trong mã nguồn

**Bằng chứng:** Xác nhận từ mã nguồn. email_utils có thông tin đăng nhập SMTP dạng literal; app.py đặt Flask secret và JWT secret bằng chuỗi cố định. Không chép giá trị vào báo cáo.
**Vị trí:** [email_utils.py:18](D:/HOU-S-RIMS/email_utils.py:18).
**Xử lý:** Thu hồi/đổi thông tin SMTP đã commit; chuyển bí mật sang biến môi trường; kiểm tra lịch sử Git. Dùng cấu hình riêng cho demo và production.

### A08 — P1 — JavaScript trang Khoa → Đề tài lỗi cú pháp

**Bằng chứng:** Đã tái hiện bằng Node. HTML render thành công nhưng inline script có dư một dấu } trước renderFacultyWordEditorHtml. Node báo Unexpected token; toàn bộ script chứa các hàm lọc, xem hồ sơ và xử lý duyệt không được thực thi.
**Vị trí:** [templates/faculty/topics.html:758](D:/HOU-S-RIMS/templates/faculty/topics.html:758).
**Xử lý:** Sửa cặp ngoặc; thêm kiểm tra cú pháp JavaScript sau Jinja render vào kiểm tra phát hành.

### A09 — P1 — Trang Hội đồng lỗi JavaScript nếu hội đồng thiếu giờ họp

**Bằng chứng:** Đã tái hiện bằng Node. meeting_time rỗng render thành HTML entity &#34;&#34; bên trong script. Node báo Unexpected token &. Đường tạo thủ công cho thiếu giờ và đường auto không lưu giờ đều tạo điều kiện gặp lỗi này.
**Vị trí:** [templates/faculty/council.html:497](D:/HOU-S-RIMS/templates/faculty/council.html:497).
**Xử lý:** Đưa biểu thức điều kiện vào trong bộ lọc tojson; kiểm thử có/không có giờ. Quyết định giờ họp có bắt buộc hay không.

### A10 — P1 — Hủy lịch đã đặt bị lỗi khóa ngoại

**Bằng chứng:** Đã tái hiện, FK bật. Tạo slot, đặt lịch, chặn đặt trùng đều qua; hủy lịch trả 500 khi DELETE Meeting trước khi cập nhật xóa tham chiếu AvailabilitySlot.meeting_id.
**Vị trí:** [API/routes/slots.py:126](D:/HOU-S-RIMS/API/routes/slots.py:126).
**Xử lý:** Xóa tham chiếu và flush trước khi xóa Meeting, hoặc thiết kế quan hệ/cascade đúng; thử cả SV hủy, GV hủy và đổi GV giải phóng lịch.

### A11 — P1 — Hủy đề tài vẫn lỗi khi có tiến độ phụ thuộc; ID sai có thể xóa nhầm

**Bằng chứng:** Đã tái hiện. Đề tài có Milestone/Progress trả 500 khi hủy; các exception xóa phụ thuộc bị nuốt. DELETE với topic ID không tồn tại lại tìm và hủy một đề tài pending khác của trưởng nhóm.
**Vị trí:** [API/routes/topics.py:906](D:/HOU-S-RIMS/API/routes/topics.py:906).
**Xử lý:** ID không tồn tại phải trả 404; xóa đúng thứ tự Progress/Submission/Slot/Meeting/Milestone và quan hệ liên quan trong một transaction, không nuốt lỗi.

### A12 — P1 — Đăng ký trùng và nhiều nhóm trong cùng đợt

**Bằng chứng:** Đã tái hiện. Gửi hai lần register không truyền group_id tạo hai Topic trên cùng nhóm. Một SV đã accepted trong nhóm vẫn lập/được mời vào nhóm khác. Nhóm quá 5 người vẫn được API nhận.
**Vị trí:** [API/routes/topics.py:290](D:/HOU-S-RIMS/API/routes/topics.py:290).
**Xử lý:** Kiểm tra uniqueness ở mọi nhánh, bao gồm nhóm được tìm lại; thêm unique/check phù hợp ở DB và khóa/transaction cho yêu cầu đồng thời.

### A13 — P1 — Đăng ký không kiểm tra đợt, vai trò mentor và thành viên

**Bằng chứng:** Đã tái hiện. API nhận đợt completed, sinh viên làm mentor và lecturer làm thành viên.
**Vị trí:** [API/routes/topics.py:273](D:/HOU-S-RIMS/API/routes/topics.py:273).
**Xử lý:** Chỉ nhận đợt trong cửa sổ đăng ký; mentor phải là lecturer, thành viên phải là student; kiểm tra tồn tại và số lượng trước khi ghi.

### A14 — P1 — Chấm điểm nhận giá trị ngoài rubric và đề tài ngoài hội đồng

**Bằng chứng:** Đã tái hiện. Điểm 999 và -1 được lưu; total_score=10 với tổng tiêu chí=1 vẫn nhận; thành viên hội đồng A chấm được đề tài không thuộc A.
**Vị trí:** [API/routes/evaluation.py:591](D:/HOU-S-RIMS/API/routes/evaluation.py:591).
**Xử lý:** Kiểm tra topic.council_id, rubric hợp lệ, từng tiêu chí, số hữu hạn và khoảng điểm; tự tính tổng từ dữ liệu hợp lệ trên server.

### A15 — P1 — Kết quả Đạt công bố sớm và không theo điểm hiện tại

**Bằng chứng:** Đã tái hiện. Chỉ 1/3 thành viên chấm 8 đã đặt passed; sửa điểm xuống 2 vẫn giữ passed. API cập nhật kết quả riêng cũng không giới hạn điểm.
**Vị trí:** [API/routes/evaluation.py:652](D:/HOU-S-RIMS/API/routes/evaluation.py:652).
**Xử lý:** Tách điểm tạm và kết quả đã chốt; quy định đủ phiếu/quorum, quyền Chủ tịch/Khoa chốt, thời điểm công bố và cơ chế sửa có lưu lịch sử.

### A16 — P1 — Sửa hội đồng bỏ qua điều kiện hồ sơ; báo cáo tiến độ chưa thành điều kiện

**Bằng chứng:** Đã tái hiện / thiếu quy tắc dữ liệu. Create chặn thiếu final và bản final mới nhất chưa duyệt. Update vẫn nhận sau khi final bị Khoa yêu cầu sửa. check_council_eligibility chỉ xem outline/final, không có cấu hình báo cáo tiến độ bắt buộc.
**Vị trí:** [models.py:175](D:/HOU-S-RIMS/models.py:175).
**Xử lý:** Dùng cùng một hàm kiểm tra ở create/update/auto; mô hình hóa mốc bắt buộc và bản báo cáo tương ứng được hai cấp duyệt.

### A17 — P1 — Tạo hội đồng thiếu validation dữ liệu cốt lõi

**Bằng chứng:** Đã tái hiện. Nhận ngày họp 2001, thiếu giờ, sinh viên làm Chủ tịch, không có ủy viên, đề tài thuộc đợt khác và danh sách trộn ID đúng/sai.
**Vị trí:** [API/routes/evaluation.py:32](D:/HOU-S-RIMS/API/routes/evaluation.py:32).
**Xử lý:** Kiểm tra tập ID đầy đủ, vai trò, batch, lịch tương lai và số thành viên theo quy định mà Khoa xác nhận. Số lượng tối thiểu cần được quy định rõ.

### A18 — P1 — Auto chia hội đồng có nhánh đưa GVHD trở lại hội đồng

**Bằng chứng:** Đã tái hiện. Khi mọi GV đều là người hướng dẫn các đề tài được gom, fallback chọn lại all_lecturers; auto apply vẫn tạo hội đồng có GVHD của chính các đề tài, thậm chí chỉ hai thành viên.
**Vị trí:** [API/routes/evaluation.py:858](D:/HOU-S-RIMS/API/routes/evaluation.py:858).
**Xử lý:** Nếu không đủ ứng viên hợp lệ phải dừng và giải thích; dùng cùng validation với create, không fallback vi phạm ràng buộc.

### A19 — P1 — Đường auto thành lập hội đồng không gửi thông báo/email

**Bằng chứng:** Đã tái hiện với mail giả lập. Auto apply ghi Council/CouncilMember/Topic rồi trả 201, không gọi phần thông báo như đường thủ công. Không lưu giờ họp và có thể tái dùng GV trong nhiều hội đồng trái kiểm tra thủ công.
**Vị trí:** [API/routes/evaluation.py:881](D:/HOU-S-RIMS/API/routes/evaluation.py:881).
**Xử lý:** Gom việc tạo, kiểm tra và phát sự kiện vào service chung; bổ sung lịch và thống nhất quy tắc một GV tham gia bao nhiêu hội đồng.

### A20 — P1 — GV không phụ trách vẫn duyệt bài; Khoa duyệt sai thứ tự/bản cũ

**Bằng chứng:** Đã tái hiện. Lecturer bất kỳ duyệt được Submission. Khoa duyệt được bản đã có phiên bản mới hơn, bản chưa qua GVHD và faculty_status ngoài danh mục.
**Vị trí:** [API/routes/submissions.py:238](D:/HOU-S-RIMS/API/routes/submissions.py:238).
**Xử lý:** Ràng buộc mentor_id; cùng quy tắc latest theo loại/mốc ở cả hai cấp; kiểm tra enum và chuyển trạng thái trên server.

### A21 — P1 — Bài nộp không bị chặn deadline/loại dữ liệu; file cùng tên ghi đè

**Bằng chứng:** Đã tái hiện. Nộp sau hạn vẫn 201, type bất kỳ vẫn 201. Hai file cùng tên trong cùng giây cùng URL, ghi đè phiên bản trước.
**Vị trí:** [API/routes/submissions.py:69](D:/HOU-S-RIMS/API/routes/submissions.py:69).
**Xử lý:** UUID hoặc ID phiên bản cho tên lưu; validate type, quyền, deadline và quy tắc gia hạn trước khi lưu file; bảo đảm DB/file cùng thành công hoặc dọn file lỗi.

### A22 — P1 — Quota hướng dẫn và yêu cầu phù hợp hướng nghiên cứu không nhất quán

**Bằng chứng:** Đã tái hiện + mã nguồn. Đổi mentor từ SV sang GV đã đủ tải vẫn 200; quota-info ghi 3 trong khi mentor_suggest dùng mặc định 5. API reassign không bắt buộc phù hợp hướng nghiên cứu; ô quota trên UI không gửi xuống server.
**Vị trí:** [API/routes/topics.py:1025](D:/HOU-S-RIMS/API/routes/topics.py:1025).
**Xử lý:** Lưu quota và hướng nghiên cứu có cấu trúc; thống nhất cách đếm theo năm/trạng thái; quy định trường hợp Khoa được ngoại lệ và lưu lý do.

### A23 — P1 — Đổi mentor có thể bỏ qua xác nhận thành viên

**Bằng chứng:** Đã tái hiện. Đề tài waiting_for_members đổi mentor xong thành pending dù còn thành viên pending.
**Vị trí:** [API/routes/topics.py:1628](D:/HOU-S-RIMS/API/routes/topics.py:1628).
**Xử lý:** Chỉ đổi người hướng dẫn; tính lại trạng thái từ xác nhận của nhóm, không gán pending vô điều kiện.

### A24 — P1 — Làm sạch chỉ sửa file, phân tích vẫn dùng dữ liệu cũ

**Bằng chứng:** Đã tái hiện. CSV 5 dòng có 1 dòng trùng: clean báo còn 4 dòng và sửa file, nhưng DATASETS vẫn có 5 dòng. Thống kê/PowerBI đọc RAM, biểu đồ/export đọc file nên các kết quả có thể không khớp. Có hai route POST /api/clean cùng được đăng ký.
**Vị trí:** [routes/cleaning.py:36](D:/HOU-S-RIMS/routes/cleaning.py:36).
**Xử lý:** Dùng một nguồn dữ liệu sau xử lý; loại route trùng; lưu phiên bản dữ liệu và metadata số dòng trước/sau cho mỗi phân tích.

### A25 — P1 — Các API cũ không còn tương thích mô hình

**Bằng chứng:** Đã tái hiện. GET /api/topics lỗi Topic.name không tồn tại; JWT chat GET/POST lỗi Message.user_id; POST calendar/meetings lỗi các trường cũ; auth/register thiếu password_hash; init_db lỗi User.name không có setter.
**Vị trí:** [API/routes/topics.py:55](D:/HOU-S-RIMS/API/routes/topics.py:55).
**Xử lý:** Xóa API đã bỏ hoặc chuyển sang schema hiện tại, thêm contract tests; sửa quy trình khởi tạo không phá dữ liệu.

### A26 — P2 — Đăng nhập API và session bị chia đôi; route auth chồng nhau

**Bằng chứng:** Đã tái hiện / mã nguồn. POST login trả JWT đúng nhưng không tạo session cho trang web; hai route cùng URL login/logout có hành vi khác nhau. Handler auth_api.login bị che còn chứa mock chấp nhận user mà không kiểm tra password; chưa thấy handler này được dispatch trong app hiện tại.
**Vị trí:** [routes/auth.py:103](D:/HOU-S-RIMS/routes/auth.py:103).
**Xử lý:** Chọn cơ chế xác thực rõ cho web/API, bỏ route trùng và mock. Không kết luận đường mock đang bypass đăng nhập hiện tại.

### A27 — P2 — Từ chối/yêu cầu sửa không bắt buộc lý do ở API

**Bằng chứng:** Đã tái hiện. Lời mời rejected không reason vẫn 200; action không hợp lệ được xử lý như accepted. Giảng viên từ chối đề tài và revision_required cho bài nộp cũng nhận ghi chú rỗng.
**Vị trí:** [API/routes/topics.py:591](D:/HOU-S-RIMS/API/routes/topics.py:591).
**Xử lý:** Validate action enum và nội dung lý do; tránh chỉ chặn tại frontend.

### A28 — P2 — Yêu cầu sửa báo cáo chỉ có thông báo hệ thống, thiếu email

**Bằng chứng:** Đã tái hiện với mail giả lập. Submission review thêm Notification cho nhóm nhưng không gọi hàm gửi mail; yêu cầu trong ảnh chưa được thực hiện ở đường này.
**Vị trí:** [API/routes/submissions.py:306](D:/HOU-S-RIMS/API/routes/submissions.py:306).
**Xử lý:** Phát sự kiện gửi email sau commit, dùng cùng mẫu và link triển khai. Kiểm thử người nhận, liên kết và file góp ý.

### A29 — P2 — Nhắc deadline có hàm nhưng chưa thấy lịch chạy tự động

**Bằng chứng:** Mã nguồn + tái hiện gọi tay. Gọi service nhắc hạn sinh thông báo/mail giả lập và chống trùng trong 24 giờ đã qua. Trong repo chỉ có endpoint trigger, không thấy worker/scheduler/deploy cron gọi định kỳ. Endpoint trigger hiện không xác thực.
**Vị trí:** [API/routes/notifications.py:249](D:/HOU-S-RIMS/API/routes/notifications.py:249).
**Xử lý:** Cấu hình lịch chạy ở môi trường triển khai và bảo vệ trigger; theo dõi lần chạy/lỗi. Việc có cron ngoài repo chưa được kiểm chứng.

### A30 — P2 — Đồng bộ không cập nhật đủ trạng thái

**Bằng chứng:** Đã tái hiện một phần. Đổi faculty_status của bài nộp không phải ID mới nhất không đổi system_state_hash. Client polling 4 giây cập nhật thông báo/badge/thành viên nhưng không dựng lại danh sách nhóm chat từ một danh sách nhóm mới.
**Vị trí:** [API/routes/notifications.py:201](D:/HOU-S-RIMS/API/routes/notifications.py:201).
**Xử lý:** Dùng updated_at/version theo đối tượng và trả danh sách nhóm; cập nhật từng phần trong UI. Cần kiểm tra hai phiên trình duyệt sau khi sửa.

### A31 — P2 — Tạo tiến độ tự sinh mốc đã hoàn thành khi chưa được đánh giá

**Bằng chứng:** Đã tái hiện. Lần đầu nộp progress cho đề tài chưa có mốc tự tạo 4 mốc, mốc đầu completed và mốc thứ hai in_progress. Đây không phải dữ liệu tiến độ đã được xác nhận. API percentage nhận 150 và milestone của đề tài khác.
**Vị trí:** [API/routes/submissions.py:96](D:/HOU-S-RIMS/API/routes/submissions.py:96).
**Xử lý:** Mốc do Khoa/GVHD thiết lập hoặc mẫu rõ ràng; trạng thái ban đầu pending; quyền và liên kết topic/milestone, phần trăm trong 0–100.

### A32 — P2 — Chuẩn hóa vai trò còn lỗi, ảnh hưởng AI và thống kê

**Bằng chứng:** Đã tái hiện + DB local chỉ đọc. SQLite local có Lecturer/Student lẫn student. Với 6 GV đổi sang Lecturer, /api/ai/explore-data trả danh sách mentor rỗng. Một số truy vấn student/faculty cũng so sánh trực tiếp chuỗi.
**Vị trí:** [routes/ai_ideas.py:29](D:/HOU-S-RIMS/routes/ai_ideas.py:29).
**Xử lý:** Chuẩn hóa dữ liệu một lần, enum vai trò thống nhất; mọi boundary kiểm tra role chuẩn. Không suy số liệu SQLite là dữ liệu Supabase hiện tại.

### A33 — P2 — Form sửa GV có trường không được lưu; nhiều nút là giao diện mô phỏng

**Bằng chứng:** Xác nhận từ mã nguồn. Gender, Degree, Quota trong sửa GV không nằm trong JSON submit. Nút thêm GV ở layout Khoa chỉ showToast. Tải mẫu ở student.html, tải kho tài liệu và một số nút Admin cũng chỉ showToast/đóng modal.
**Vị trí:** [templates/faculty/lecturers.html:291](D:/HOU-S-RIMS/templates/faculty/lecturers.html:291).
**Xử lý:** Hoàn thiện API và binding cho chức năng được trình bày là hoạt động; ẩn/ghi rõ phần demo, không hiện thông báo thành công khi chưa ghi dữ liệu.

### A34 — P2 — Thống kê và đầu vào phân tích chưa xử lý dữ liệu biên

**Bằng chứng:** Đã tái hiện. Cột không tồn tại gây HTTP 500; cột hằng khiến JSON chứa NaN. Mẫu số đơn giản đã kiểm chứng correlation=1, slope=2, mean=3.5, alpha≈0.889; điều này chưa đủ xác nhận độ đúng toàn bộ các kiểm định.
**Vị trí:** [API/statistics.py:46](D:/HOU-S-RIMS/API/statistics.py:46).
**Xử lý:** Validate cột/kiểu/cỡ mẫu/phương sai và số hữu hạn; trả lỗi có cấu trúc hoặc null cho giá trị không xác định; kiểm chứng bộ dữ liệu tham chiếu đầy đủ.

### A35 — P2 — Báo cáo nghiên cứu hứa tính năng thống kê chưa có trong code

**Bằng chứng:** Đối chiếu tài liệu/mã nguồn. BÀI LÀM CHÍNH.docx nói có corrected item-total correlation và đề xuất loại biến; calculate_reliability chỉ trả alpha, item_count, sample_size, status và mô tả biến. Chưa thấy phần tính tương quan biến-tổng hay alpha-if-deleted.
**Vị trí:** [API/statistics.py:8](D:/HOU-S-RIMS/API/statistics.py:8).
**Xử lý:** Triển khai và kiểm chứng tính năng, hoặc sửa nội dung báo cáo cho đúng sản phẩm. Không coi nhãn phân loại alpha là bằng chứng thang đo hợp lệ.

### A36 — P2 — AI báo success khi không có cấu hình hoạt động

**Bằng chứng:** Đã tái hiện offline. Không có provider key vẫn HTTP 200, success:true với câu cảnh báo trong reply. Danh sách mentor AI còn bị lỗi role như A32. Chưa gọi API AI thật trong đợt kiểm thử này.
**Vị trí:** [routes/ai_ideas.py:120](D:/HOU-S-RIMS/routes/ai_ideas.py:120).
**Xử lý:** Trả lỗi dịch vụ rõ ràng, timeout và trạng thái khả dụng; kiểm thử chất lượng gợi ý riêng bằng dữ liệu/baseline, không chỉ kiểm tra API trả text.

### A37 — P2 — Thiếu kiểm soát hiển thị HTML và file chat

**Bằng chứng:** Mã nguồn + upload QA. Chat upload nhận file HTML từ anonymous. msg.content được đưa thẳng vào innerHTML; nhiều mô tả/phản hồi dùng Jinja safe hoặc HTML từ server. Chưa chạy payload script trong trình duyệt nên đây là rủi ro cần xác minh/sửa, không tuyên bố đã khai thác XSS.
**Vị trí:** [static/assets/js/chat.js:130](D:/HOU-S-RIMS/static/assets/js/chat.js:130).
**Xử lý:** Escape văn bản thường; sanitize rich text bằng allowlist; kiểm tra loại/nội dung file và quyền tải file, tách storage riêng tư khỏi static.

### A38 — P2 — File thiếu trả 500; đường lưu khó dùng trên serverless

**Bằng chứng:** Đã tái hiện / mã nguồn. Tải bài nộp có record nhưng file không còn trả 500 thay vì 404. Trong serverless file nằm /tmp, URL tạo từ đường đĩa; fallback static không bao phủ avatars/transcripts/decisions đầy đủ và /tmp không phải lưu trữ bền vững.
**Vị trí:** [API/routes/submissions.py:225](D:/HOU-S-RIMS/API/routes/submissions.py:225).
**Xử lý:** Tách storage key/đường đĩa/URL; storage bền vững cho file và quyền tải; trả 404 khi không còn file. Cần test môi trường triển khai thật.

### A39 — P2 — Thiếu ràng buộc DB, migration và lịch sử thay đổi

**Bằng chứng:** Xác nhận từ schema/repo. Không có unique composite cho topic/group/batch, group/student, council/topic/evaluator; status là String tự do. Không thấy migration và audit-log nghiệp vụ. SQLite mặc định không bật FK trong app nên dễ che lỗi khi so với PostgreSQL.
**Vị trí:** [models.py:143](D:/HOU-S-RIMS/models.py:143).
**Xử lý:** Thêm constraint/index/migration, audit trail theo người/thời gian/giá trị cũ-mới và test PostgreSQL; bật FK SQLite trong dev.

### A40 — P2 — Gửi mail trong request và lỗi bị nuốt làm khó vận hành

**Bằng chứng:** Xác nhận từ mã nguồn. Một số đường progress/council update/minutes gửi SMTP đồng bộ, không timeout; nhiều except pass và trả thẳng str(e). Có URL email gắn cứng localhost; thông báo gửi thành công không phản ánh SMTP giao thư.
**Vị trí:** [email_utils.py:58](D:/HOU-S-RIMS/email_utils.py:58).
**Xử lý:** Dùng hàng đợi/outbox và retry có giới hạn; timeout, log có mã tương quan; APP_BASE_URL cấu hình chung; thông báo chính xác trạng thái ghi dữ liệu và gửi thư.

### A41 — P2 — Dữ liệu phân tích lưu RAM theo tiến trình, không có vòng đời dataset

**Bằng chứng:** Xác nhận từ mã nguồn. DATASETS là dict toàn cục, không chủ sở hữu, TTL hay persistence. Restart/đổi worker mất dataset trong khi file còn; nhiều worker có thể trả dataset not found hoặc dùng trạng thái khác nhau.
**Vị trí:** [data_store.py:1](D:/HOU-S-RIMS/data_store.py:1).
**Xử lý:** Kho dataset có owner/version, trạng thái xử lý và thời hạn; giới hạn kích thước/tần suất, lưu lại đủ metadata để tái lập phân tích.

### A42 — P2 — Thống kê tiến độ và báo cáo tổng hợp có nhãn dễ hiểu sai

**Bằng chứng:** Xác nhận từ mã nguồn. Dashboard coi tỷ lệ topic approved là overall_progress/topics_on_track; trang stats chỉ liệt kê approved/faculty_pending/pending, bỏ waiting_for_members và rejected. faculty dashboard total_submissions lấy độ dài danh sách recent đã limit 10.
**Vị trí:** [routes/faculty_bp.py:86](D:/HOU-S-RIMS/routes/faculty_bp.py:86).
**Xử lý:** Tách tiến độ phê duyệt, thực hiện và nghiệm thu; tổng số lấy count riêng; mọi trạng thái phải có nhóm hiển thị và cùng bộ lọc năm/đợt.

### A43 — P2 — Khởi tạo/demo và cấu hình phát hành chưa đủ an toàn, tái lập

**Bằng chứng:** Xác nhận từ mã nguồn. setup_db dùng drop_all; script reset nói reset một đợt nhưng xóa các bảng không lọc batch, bỏ một số phụ thuộc mới. app.run bật debug; requirements nhiều gói không khóa phiên bản; chưa có README/CI/test sẵn trong repo trước kiểm thử.
**Vị trí:** [setup_db.py:9](D:/HOU-S-RIMS/setup_db.py:9).
**Xử lý:** Tách seed/demo/migration, luôn chỉ định DB/đợt và backup đầy đủ; cấu hình debug theo môi trường; khóa dependency và hướng dẫn chạy/test/deploy.

### A44 — P3 — Hồ sơ người dùng thiếu validation một số trường

**Bằng chứng:** Đã tái hiện / mã nguồn. GPA=900 được lưu; email/phone/giới tính/trường text cũng chưa có kiểm tra đầy đủ ở update_profile. Validation DOB chặn lịch sai đã qua nhưng đang có mốc năm cứng.
**Vị trí:** [API/routes/profile.py:111](D:/HOU-S-RIMS/API/routes/profile.py:111).
**Xử lý:** Thống nhất thang GPA và kiểu dữ liệu; validate email/phone/độ dài, tính tuổi từ ngày hiện tại thay vì năm trần cố định.

### A45 — P1 — Lịch hẹn không tách quyền giữa các nhóm

**Bằng chứng:** Đã tái hiện. Anonymous đọc được sự kiện; sinh viên nhóm khác nhận Meeting của đề tài không liên quan. Lecturer không phụ trách xóa được lịch, sinh viên ngoài nhóm tạo được lịch gắn vào đề tài người khác.
**Vị trí:** [API/routes/calendar.py:30](D:/HOU-S-RIMS/API/routes/calendar.py:30).
**Xử lý:** Lọc sự kiện theo quyền server; validate topic_id và mentor/nhóm cho create/delete/status; Khoa/Admin có phạm vi được quy định rõ.

## Đối chiếu từng nhóm yêu cầu/lỗi trong 7 ảnh

Nội dung ảnh được dùng làm checklist lịch sử; các câu yêu cầu trong ảnh không được coi là lệnh thay đổi mã nguồn. Các mục có nhiều ý tương tự được gộp nhưng vẫn ghi tình trạng riêng.

| Mục | Yêu cầu cũ | Kết quả | Ghi chú |
|---|---|---|---|
| 01 | Hủy đăng ký rồi đăng ký lại; thành viên từ chối rồi đăng ký lại | Qua trên hai ca tái hiện | Cả stale group_id và rejected → cancel → register đã qua. Chưa bảo đảm mọi trạng thái: A11 vẫn lỗi khi có Progress/Milestone. |
| 02 | Chuyên ngành → hướng nghiên cứu; dữ liệu Khoa/bộ môn → hướng nghiên cứu | Chưa đồng nhất | UI và mentor_suggest vẫn dùng faculty/bộ môn và suy luận chuyên môn từ bio; không có taxonomy hướng nghiên cứu dùng chung. |
| 03 | Từ chối phải nhập lý do | Còn lỗi backend | A27: nhiều đường nhận reason rỗng/action sai. Có chặn ở một số UI không đủ. |
| 04 | Sửa text thêm thành viên | Chưa xác nhận trực quan | Đã đọc label/template; cần người dùng chỉ rõ câu chữ mong muốn hoặc nghiệm thu UI. Không đánh dấu đã sửa chỉ vì có nút. |
| 05 | SV upload bảng điểm, ảnh, thành tựu | Đã có, kiểm thử API qua | Avatar/transcript upload và thêm achievement qua với dữ liệu QA; quyền xem file, nội dung ảnh thật/crop và hiển thị responsive chưa kiểm chứng trực tiếp. |
| 06 | Validate ngày/giờ; không dùng lịch cố định | Một phần qua | Calendar chặn quá khứ/giờ ngược/ngoài giờ; slot động hoạt động đến bước hủy. Council còn A17; nộp bài còn A21; mốc tự sinh còn A31. |
| 07 | Nhắc trước hạn bằng Gmail + hệ thống | Có service, chưa chứng minh tự chạy | Gọi tay service và chống trùng 24h qua với mail giả; không thấy scheduler/cron cấu hình trong repo, SMTP thật chưa test. |
| 08 | Khoa tạo lịch báo cáo tiến độ và thông báo các nhóm | Chưa đầy đủ | Có Milestone từng đề tài nhưng chưa có thực thể đợt báo cáo bắt buộc áp cho nhiều nhóm cùng bộ điều kiện và nhắc việc thống nhất. |
| 09 | Tự chia hội đồng theo tổng số nhóm/hướng nghiên cứu | Có nhưng còn lỗi | Preview/apply đã có; A18/A19: fallback vi phạm GVHD, thiếu giờ và notification, khác validation đường thủ công. |
| 10 | SV chỉ thấy số hội đồng và deadline; bỏ giờ theo từng nhóm | Chưa đồng nhất | Thông báo tạo thủ công đã dùng số/ngày. Form Khoa vẫn có giờ từng đề tài và Topic.presentation_time; cần nghiệm thu toàn bộ màn SV/calendar, không kết luận đã bỏ hoàn toàn. |
| 11 | Tick chặn GVHD tham gia hội đồng: tắt phải cho phép | Qua create/update kiểm tra chặn | Create bật chặn từ chối, tắt nhận thành công; update bật chặn cũng từ chối đúng. Nhánh auto vẫn có A18; UI có thể bị A09. |
| 12 | Đếm số GVHD bị loại trừ | Có code cập nhật | getBlockedMentorIds/updateCouncilEligibleMentors tính và đổi badge theo checkbox. Chưa bấm thử UI do localhost không vào được; A09 có thể chặn cả script. |
| 13 | Hai nút Thành lập hội đồng trùng | Không còn trùng nhãn trong đoạn header | Header hiện có hai hành động khác nhau: Tự động chia và Thành lập. Chưa xác nhận pixel/layout. |
| 14 | Tạo xong đóng form và danh sách có ngay | Có xử lý, chưa nghiệm thu UI | Thành công gọi modal.hide, SweetAlert rồi location.reload. Vẫn dùng reload, chưa cập nhật danh sách tại chỗ; A09 có thể làm nút mất chức năng. |
| 15 | Cải thiện thời gian lập hội đồng | Chưa đủ bằng chứng hiệu năng | Đường create dùng email async; update/minutes vẫn có SMTP đồng bộ. Chưa đo tải nhiều người/độ trễ SMTP/PostgreSQL. |
| 16 | Đủ đề cương, tiến độ khi được yêu cầu, tổng kết được Khoa duyệt mới vào hội đồng | Mới đủ một phần | Create kiểm tra outline/final bản mới nhất được hai cấp duyệt đã qua. Chưa kiểm tra progress bắt buộc; update bỏ eligibility: A16. |
| 17 | Ngày ngược, bỏ chữ chuẩn/loại hình | Một phần | Batch create có kiểm tra ngày ngược; council còn nhận quá khứ. Batch.type/model và response vẫn chứa NCKH Standard. Câu chữ cụ thể cần nghiệm thu trực quan. |
| 18 | Đăng nhập lâu | Chưa kết luận | Đăng nhập form đúng/sai đã qua, chưa có phép đo production. Query DB từ context processor, SMTP đồng bộ và mạng PostgreSQL có thể cần đo riêng; không suy tốc độ từ localhost test_client. |
| 19 | Đổi GV còn slot và đúng hướng nghiên cứu | Còn lỗi | A22/A23: vượt quota, khác hướng vẫn được chuyển, pending invitation bị bỏ qua. Quota còn cả 3 và 5. |
| 20 | Nhóm chat cập nhật ngay không chờ tải trang | Chưa hoàn thiện | Polling cập nhật messages/notifications, nhưng danh sách nhóm chủ yếu render từ server và không được dựng lại trong syncNotificationsLive. Cần ca hai phiên sau phê duyệt/đổi mentor. |
| 21 | Thêm Word editor khi nhập tên/ý tưởng đề tài | Có editor, chưa kiểm tra trải nghiệm | Có contenteditable/toolbar ở đăng ký và mô tả; backend nhận HTML chưa sanitize, tên vẫn String(200). Kiểm tra paste Word/crop/mobile còn thiếu. |
| 22 | Email khi nộp đề cương/báo cáo | Có phát mail tại API upload | Mail giả lập ghi nhận sau nộp bài; chưa kiểm chứng SMTP thật/đến inbox và URL triển khai. |
| 23 | Email khi GVHD yêu cầu sửa | Còn thiếu | A28: đường review chỉ có Notification, không phát mail. |
| 24 | Đổi text thành GVHD yêu cầu chỉnh sửa | Có trong API/UI một phần | status_label hiện là GVHD YÊU CẦU CHỈNH SỬA; chưa nghiệm thu tất cả màn. |
| 25 | Tạo đợt báo cáo tiến độ toàn hệ thống | Chưa có mô hình đầy đủ | Batch là đợt NCKH, Milestone gắn từng Topic; chưa có báo cáo tiến độ đợt Khoa kèm danh sách nhóm/loại bắt buộc rõ ràng. |
| 26 | Hội đồng theo hướng nghiên cứu, ưu tiên GV phù hợp | Có heuristic, chưa bảo đảm | Gom field và xếp ứng viên theo từ trong bio/faculty. Thiếu chuẩn hóa; thuật toán bỏ từ dài ≤2 nên field AI không được chấm theo từ AI; cần đánh giá tập tham chiếu. |
| 27 | Hội đồng upload ảnh/PDF quyết định | API qua | Đã upload quyết định giả lập thành công; preview ảnh thật và quyền tải chưa kiểm chứng trực quan. |
| 28 | File kết quả hội đồng vào thông báo và mail | Qua đường biên bản thủ công | Upload minutes phát link vào Notification/mail giả lập. Đường auto tạo hội đồng không thông báo; công bố điểm riêng không gửi email; đính kèm file vật lý chưa có ở minutes. |
| 29 | AI chatbot khám phá ý tưởng, bỏ gợi ý cố định | Có tích hợp, chưa đủ đánh giá | Có lấy DB và provider; còn A32/A36. Không gọi provider thật; chưa đánh giá độ phù hợp, tính mới, trùng lặp, nguồn và độ đúng. |

## Phạm vi theo phân hệ

| Phân hệ | Đã thực hiện | Giới hạn/kết quả |
|---|---|---|
| Khởi tạo/cấu hình/schema | 52 file Python parse; schema và index SQLite đọc riêng | init_db/API cũ lỗi; chưa chạy setup/reset vào DB thật |
| Trang HTML/Jinja | 49 template compile; 46 ca route page; 36 trang render kiểm inline JS/handler | HTTP 200 không đồng nghĩa mọi nút chạy; phát hiện 2 inline script lỗi |
| JavaScript/CSS | 6 file JS tĩnh parse; asset local của trang render không thấy 404 | Chưa có runtime browser/mobile/cross-browser; CSS được rà nguồn, chưa nghiệm thu hình ảnh |
| Auth và vai trò | Form login/JWT, sai mật khẩu, role boundary và ownership | API web/session chồng nhau; quyền API thiếu nghiêm trọng |
| Nhóm/đề tài/lời mời | Luồng tích hợp + đăng ký lại/từ chối/trùng/role/quota | Nhiều ràng buộc chỉ ở UI hoặc thiếu ở DB |
| Đợt NCKH/phân công | API list/create/update input smoke; quota, quyền, reassign | Chưa có kiểm thử tải/race và nhiều năm học thực tế |
| Hồ sơ/portfolio | Avatar/transcript/achievement, DOB/GPA, quyền | File QA chỉ thử contract/đường đi; chưa thử ảnh thật/crop/virus scan |
| Nộp bài/duyệt/version | Upload hai loại trong luồng tích hợp, review/revision, latest/faculty | Deadline, ownership, overwrite và thứ tự duyệt lỗi |
| Hội đồng/rubric/kết quả | Create/update/auto/toggle/eligibility/grade/minutes/decision | Chưa kiểm thử đồng thời nhiều người; quy chế số lượng/quorum cần chủ nhiệm xác nhận |
| Calendar/slot | Validation giờ, create-book-doublebook-cancel, quyền giữa các nhóm | Hủy slot lỗi FK; calendar đọc/sửa ngoài nhóm: A45 |
| Chat/thông báo/email | Gửi/read group/private API smoke, notification owner, sync, reminders | SMTP bị thay bằng mail giả; không phát tin/email ra ngoài |
| Phân tích/PowerBI/biểu đồ/export | 6 API thống kê; phép tính tham chiếu; clean; export Word; API GET smoke | Không có phiên PowerBI desktop; chưa đối chiếu SPSS/R đầy đủ, chưa test toàn bộ dạng biểu đồ bằng hình |
| AI | Context data, empty input, missing-key fallback, đọc prompt/provider code | Không gọi Groq thật, chưa đánh giá chất lượng đầu ra |
| Deploy/vận hành | Đọc serverless/storage/email/debug/dependency/reset | Không deploy, không sửa DB Supabase; chưa kiểm chứng backup/restore/uptime/tải |

## Tính hợp lý đối với một dự án NCKH

**Có hướng triển khai phù hợp một hệ thống hỗ trợ NCKH, nhưng bản hiện tại còn mang tính prototype và chưa chứng minh được chất lượng nghiên cứu.** Có các vai trò, vòng đời đề tài, hồ sơ hai cấp duyệt, hội đồng, rubric, chat và phân tích dữ liệu. Những thành phần này tạo nền cho thử nghiệm; số lượng chức năng tự nó không chứng minh tính mới hoặc hiệu quả.

Tài liệu NEEDTOREAD/BÀI LÀM CHÍNH.docx định nghĩa đề tài chính là **phân tích khảo sát nhận thức/hành vi NCKH của SV CNTT**, xây dựng HOU DATA ANALYTICS và đề xuất giải pháp từ khảo sát. Code hiện phát triển thêm phạm vi RIMS quản lý quy trình. Cần thống nhất tên, mục tiêu, câu hỏi nghiên cứu, đối tượng sử dụng và phần đóng góp: hệ thống quản lý là sản phẩm hỗ trợ hay là đối tượng nghiên cứu chính. Đây là đối chiếu tài liệu nội bộ, không phải nhận xét dựa trên tiêu chuẩn nghiệm thu của trường.

Các bằng chứng nên có trước khi khẳng định đạt mục tiêu:

- **Tính đúng thống kê:** tập tham chiếu có kết quả đối chiếu độc lập; clean/plot/statistics/export dùng cùng phiên bản dữ liệu; có kiểm tra giả định, dữ liệu thiếu/cột hằng/cỡ mẫu và ý nghĩa diễn giải. Đối chiếu A24/A34/A35 trước khi dùng kết quả trong báo cáo.
- **Hiệu quả quản lý:** thử nghiệm người dùng đại diện SV/GV/Khoa; đo thời gian hoàn thành việc, tỷ lệ hoàn thành/lỗi và đánh giá khả dụng so với quy trình hiện tại. Chưa có bộ bằng chứng này trong phần kiểm thử vừa thực hiện.
- **Gợi ý GV/chia hội đồng/AI:** tập đề tài có nhãn chuyên gia, so sánh với baseline và báo cáo vi phạm ràng buộc/độ phù hợp/cân bằng tải. Thuật toán hiện chủ yếu là ghép từ khóa; chưa có bằng chứng kiểm chứng chất lượng đủ để gọi là đóng góp thuật toán mới.
- **Quy trình NCKH:** xác nhận bằng văn bản của người phụ trách về quota, số thành viên tối thiểu, GVHD có được vào hội đồng hay ngoại lệ, yêu cầu báo cáo tiến độ, quorum chấm, người chốt điểm và quyền sửa hồ sơ sau duyệt. Các ngưỡng trong code không phải quy chế pháp lý đã được xác minh.
- **Tái lập và dữ liệu:** mô tả mẫu khảo sát, cách mã hóa/lọc, phiên bản dữ liệu, mã phân tích và giới hạn suy luận; phân biệt nội dung do AI gợi ý với kết quả thống kê/chuyên gia xác nhận. Báo cáo corrected item-total phải khớp code hoặc được sửa lại.
- **Tin cậy vận hành:** role/ownership, nhật ký duyệt và sửa điểm, backup/restore, storage file bền vững, lịch nhắc tự động và môi trường staging PostgreSQL trước triển khai. Các mục này liên quan trực tiếp tới độ tin cậy của số liệu và kết quả nghiệm thu.

Không thể chấm điểm NCKH chính thức từ code hoặc kết luận tuân thủ quy chế trường khi chưa có bản yêu cầu đã được xác nhận. Đánh giá hiện tại: **luồng mẫu chạy được; độ hoàn thiện kỹ thuật và bằng chứng thực nghiệm chưa đủ cho tuyên bố “full hệ thống không lỗi”.**

## Chưa thể chứng nhận trong lượt này

- Hiển thị desktop/mobile, bàn phím, contrast, focus/modal/crop và mọi nút trong trình duyệt; font/dấu tiếng Việt trên nhiều thiết bị.
- SMTP đến Gmail/inbox, file đính kèm thực tế, cron ở nền tảng triển khai, API Groq hoạt động và chất lượng gợi ý thật.
- PostgreSQL/Supabase thực tế, thay đổi đồng thời/race, tải nhiều người, timeout pool và cold start/serverless, kiểm tra backup/restore.
- Độ đúng mọi biểu đồ/kiểm định với dữ liệu survey thật, tích hợp Power BI trên máy người dùng, tính đầy đủ toàn văn báo cáo/PDF và bộ quy chế chính thức.

## Cách chạy lại và bằng chứng

Chạy tuần tự, không chạy đồng thời vì các script cùng dùng DB QA và reset seed trước mỗi ca:

```powershell
.\.venv\Scripts\python.exe -X utf8 qa\audit_system.py
.\.venv\Scripts\python.exe -X utf8 qa\audit_extended.py
.\.venv\Scripts\python.exe -X utf8 qa\audit_workflow.py
.\.venv\Scripts\python.exe -X utf8 qa\audit_source.py
.\.venv\Scripts\python.exe -X utf8 qa\build_audit_report.py
```

audit_runtime.py không nạp .env, dùng DB/SMTP giả riêng. Script kiểm thử không được dùng làm cấu hình chạy ứng dụng thật. Cần Python environment hiện có và Node cho kiểm tra JavaScript. PASS của smoke chỉ có nghĩa route trả trạng thái đã kiểm tra, không xác nhận mọi nghiệp vụ.

- [Toàn bộ ca kiểm thử CSV](D:/HOU-S-RIMS/qa/test-cases.csv)
- [Danh sách vấn đề CSV](D:/HOU-S-RIMS/qa/issues.csv)
- [Kết quả core JSON](D:/HOU-S-RIMS/qa/audit-results.json)
- [Kết quả mở rộng và lỗi script render](D:/HOU-S-RIMS/qa/audit-extended-results.json)
- [Luồng tích hợp và probe bổ sung](D:/HOU-S-RIMS/qa/audit-workflow-results.json)
- [Kiểm kê nguồn/schema local](D:/HOU-S-RIMS/qa/source-inventory.json)

Thay đổi duy nhất trong workspace của lượt này là thư mục qa/ chứa công cụ kiểm thử và báo cáo. Các file uploads chưa tracked có sẵn trước lượt kiểm tra được giữ nguyên. Chưa sửa lỗi ứng dụng; báo cáo dành cho bạn quyết định thứ tự xử lý.
