# Báo cáo sửa và kiểm thử HOU S-RIMS

Bản hiện tại đạt **3.022/3.022 ca backend** trong tám bộ kiểm thử, **40/40 kiểm tra Chrome headless** và **9/9 kiểm tra HTTP trên localhost**. Lượt rà mới bổ sung 60 kịch bản nghiệp vụ với 203 bước; xem [báo cáo theo từng luồng](FLOW_REVIEW.md), [từng bước kiểm tra](flow-path-cases.csv), [kết quả Chrome](browser-flow-results.json) và [tổng hợp kết quả](fix-summary.json). Các bộ dùng dữ liệu QA riêng; đây không phải xác nhận mọi thao tác trên mọi thiết bị hoặc tích hợp production.

## Cập nhật soạn thảo và hiển thị mô tả

- Sửa ký tự `&amp;` hiển thị trực tiếp ở giới thiệu và mô tả. Nội dung chi tiết dùng HTML đã lọc. Thẻ định dạng được chuyển thành văn bản khi xuất hiện trong thẻ giảng viên, từ khóa tìm kiếm và danh sách chọn.
- Thêm bộ soạn thảo dùng chung với phông chữ, cỡ chữ, tiêu đề, in đậm/nghiêng/gạch chân, màu chữ, tô nền, danh sách, căn lề và liên kết. Áp dụng cho giới thiệu, thành tích, kinh nghiệm, mô tả đề tài, lịch họp, hồ sơ giảng viên và nhận xét hội đồng. Những phần đã có thanh soạn thảo tiếp tục sử dụng bộ soạn thảo hiện có.
- Đồng bộ nội dung định dạng vào trường gửi API, khi mở lại modal và khi đặt lại form. Mô tả, giới thiệu, lịch họp, mốc/đợt báo cáo và nhận xét hội đồng đều được lọc HTML khi ghi và đọc dữ liệu. Phần xem minh chứng hiển thị cả mô tả của phiên bản hồ sơ.
- Sửa dữ liệu kiểm thử của ca báo cáo tiến độ để dùng đề tài hợp lệ, giữ kiểm tra việc tải lên đầu tiên không tự tạo mốc hoàn thành.
- Theo quyền lựa chọn ngày người dùng đã giao, đợt kiểm thử “NCKH sinh viên đợt 2” được cập nhật qua API với hạn nộp **15/06/2027** và kết thúc **30/06/2027**. Kiểm tra cơ sở dữ liệu đang chạy ghi nhận 0 lỗi khóa ngoại và 0 nhóm/thành viên hoặc đề tài đăng ký trùng.

Hai ca hồi quy mới kiểm tra giới thiệu, mô tả có định dạng, ký tự `&`, lưu/đọc lại, giữ trạng thái xác minh khi nội dung không đổi, và việc lọc nội dung lịch/mốc/đợt báo cáo. Kiểm tra HTTP trên bản localhost xác nhận trang hồ sơ và tài nguyên soạn thảo đang phục vụ bản sửa.

Lượt rà mới đã kiểm tra thanh soạn thảo, lưu nội dung có định dạng, nguồn minh chứng và hộp thoại bằng Chrome headless riêng; xem [báo cáo nghiệm thu luồng](FLOW_REVIEW.md). Việc hiển thị trên thiết bị thật, Portfolio PDF qua hộp thoại in, gửi Gmail qua SMTP thật và phản hồi của dịch vụ AI bên ngoài cần được nghiệm thu ở môi trường sử dụng tương ứng. Các ca cục bộ sử dụng dữ liệu kiểm thử và bộ mô phỏng dịch vụ.

## Bằng chứng cuối lượt

| Bộ kiểm tra | Qua | Không đạt |
|---|---:|---:|
| audit_system.py | 254 | 0 |
| audit_extended.py | 183 | 0 |
| audit_workflow.py | 11 | 0 |
| regression_fixes.py | 40 | 0 |
| check_communications.py | 24 | 0 |
| check_profile_evidence.py | 40 | 0 |
| check_validation.py | 2410 | 0 |
| check_flow_paths.py | 60 | 0 |

- Core kiểm tra cú pháp Python/template, các route trang, phân quyền và nghiệp vụ.
- Kiểm JavaScript/handler trên các trang render và tệp JavaScript tĩnh. Có thêm test renderer chat/hồ sơ trong DOM giả với tên chứa dấu nháy/HTML; chưa có ảnh chụp nghiệm thu trình duyệt.
- [Xác minh hồ sơ theo từng mục](PROFILE_VERIFICATION_UPDATE.md): ảnh/PDF và thông tin nguồn, năm trạng thái độc lập, quyền Giảng viên/Khoa theo phạm vi, Admin xử lý gian lận, lịch sử/phiên bản và hủy hiệu lực sau chỉnh sửa. Portfolio giữ nguyên nhãn khi in/lưu PDF; chưa kiểm tra tệp PDF đầu ra bằng trình duyệt thật.
- Luồng tích hợp: đăng ký → thành viên xác nhận → GVHD → Khoa → nộp/duyệt đề cương & tổng kết → lập hội đồng → 3 phiếu 8/7/9 → điểm trung bình 8 → Khoa công bố Đạt → biên bản/thông báo.
- Có hồi quy hủy/đăng ký lại với FK bật, quota/nghiên cứu phù hợp, hồ sơ bắt buộc, điểm biên, quyền chat/file/lịch, snapshot giữa worker, outbox retry, migration bản sao và tên có dấu nháy.
- [Chuẩn hóa trình bày](PRESENTATION_REVIEW.md): dọn ghi chú phát triển, log debug và script tạm; dùng dữ liệu thực ở trang khám phá/phân tích, sửa liên kết lịch giảng viên và kiểm tra trực tiếp đủ bốn vai trò.
- `git diff --check` sạch; `pip check` không báo dependency hỏng. Đã cài driver PostgreSQL vào `.venv`; compile schema PostgreSQL không kết nối. Driver được khóa theo [bản phát hành PyPI](https://pypi.org/project/psycopg2-binary/2.9.13/).

Chạy lại bằng `.venv\Scripts\python.exe -X utf8 qa\run_checks.py`. Runner chạy tuần tự và trả exit code 1 nếu có lỗi, kể cả lỗi script render/asset/route. [Kết quả máy đọc](fix-summary.json), [danh sách ca](fix-test-cases.csv), [core](audit-results.json), [mở rộng](audit-extended-results.json), [luồng](audit-workflow-results.json), [hồi quy](fix-regression-results.json). Số ca là assertion/check, không phải độ bao phủ dòng code hay số lỗi độc lập. Số baseline trước sửa là 412/97 không đạt; bộ mới có thêm ca và cập nhật hợp đồng nghiệp vụ, không so sánh như cùng một bộ test bất biến.

## Đối chiếu các nhóm lỗi

“Đã sửa” trong bảng mô tả thay đổi mã; điều kiện vận hành và bằng chứng chưa thực hiện vẫn được giữ rõ ở từng dòng.

| Mã | Phân hệ | Thay đổi và giới hạn | Mã liên quan |
|---|---|---|---|
| A01 | API quản trị | Đăng nhập, vai trò và quyền đối tượng được kiểm tra ở boundary chung. | [security.py](../security.py) |
| A02 | Duyệt đề tài | Chỉ GVHD/Khoa đúng quyền; không ép thành viên từ chối thành accepted. | [API/routes/topics.py](../API/routes/topics.py) |
| A03 | Hồ sơ và đổi tên đề tài | Sửa hồ sơ theo chủ thể; xóa tài khoản có lịch sử bị chặn; đổi tên có quyền và audit. | [API/routes/profile.py](../API/routes/profile.py) |
| A04 | Chat và giả người gửi | Đọc/gửi/media theo thành viên; sender lấy từ phiên; kiểm tra loại và file đính kèm. | [API/routes/chat.py](../API/routes/chat.py) |
| A05 | Tài liệu đề tài | Nộp/đọc/tải theo quyền; uploader từ phiên; URL tải được bảo vệ. | [API/routes/submissions.py](../API/routes/submissions.py) |
| A06 | Đường dẫn dataset | Một route clean; dataset ID không nhận đường dẫn; snapshot gắn chủ sở hữu. | [datasets.py](../datasets.py) |
| A07 | Thông tin bí mật | Bỏ SMTP literal, khóa dev riêng, production bắt buộc env. Chủ tài khoản vẫn cần thu hồi SMTP cũ. | [app.py](../app.py) |
| A08 | JavaScript trang Đề tài | Sửa dấu ngoặc làm hỏng toàn script; kiểm tra script sau Jinja render. | [templates/faculty/topics.html](../templates/faculty/topics.html) |
| A09 | Giờ hội đồng rỗng | JSON đúng khi thiếu giờ legacy; hội đồng mới bắt buộc giờ hợp lệ. | [templates/faculty/council.html](../templates/faculty/council.html) |
| A10 | Hủy lịch khóa ngoại | Giải phóng tham chiếu slot và flush trước khi xóa Meeting. | [API/routes/slots.py](../API/routes/slots.py) |
| A11 | Hủy/đăng ký lại | Xóa phụ thuộc đúng thứ tự, đúng ID; ID sai trả 404, không hủy đề tài khác. | [business_rules.py](../business_rules.py) |
| A12 | Nhóm/đăng ký trùng | Giới hạn 5 người, kiểm tra membership/lời mời và uniqueness; khóa khi cấp chỗ. | [business_rules.py](../business_rules.py) |
| A13 | Đợt và vai trò | Kiểm tra đợt đang mở, lịch đăng ký, mentor là GV, thành viên là SV. | [API/routes/topics.py](../API/routes/topics.py) |
| A14 | Điểm không hợp lệ | Đúng hội đồng, đúng người chấm, tiêu chí đầy đủ, số hữu hạn trong thang, tổng server tính. | [API/routes/evaluation.py](../API/routes/evaluation.py) |
| A15 | Công bố kết quả sớm | Điểm tạm giữ pending; đủ tất cả phiếu rồi Khoa công bố theo trung bình, ngưỡng 5/10. | [API/routes/evaluation.py](../API/routes/evaluation.py) |
| A16 | Điều kiện hồ sơ | Create/update/auto cùng kiểm bản mới nhất đề cương/tổng kết và tiến độ bắt buộc qua hai cấp. | [models.py](../models.py) |
| A17 | Dữ liệu hội đồng | Ngày giờ tương lai; đúng đợt; GV hợp lệ, không trùng vai trò; ít nhất 3 người. | [council_service.py](../council_service.py) |
| A18 | Auto đưa lại GVHD | Bỏ fallback vi phạm độc lập; thiếu ứng viên hợp lệ thì dừng và giải thích. | [API/routes/evaluation.py](../API/routes/evaluation.py) |
| A19 | Thông báo đường auto | Thủ công/auto cùng service, kiểm lịch và phát thông báo/email; auto áp dụng nguyên lô. | [council_service.py](../council_service.py) |
| A20 | Duyệt bài sai người/bản | Ràng buộc GVHD, phiên bản mới nhất, enum và thứ tự duyệt Khoa. | [API/routes/submissions.py](../API/routes/submissions.py) |
| A21 | Deadline/ghi đè file | Kiểm loại/hạn/mốc/link trước lưu, UUID tên lưu; không ghi đè các phiên bản. | [API/routes/submissions.py](../API/routes/submissions.py) |
| A22 | Quota/chuyển GV | Quota cá nhân được lưu và dùng chung; kiểm hướng nghiên cứu từ hồ sơ. Đây vẫn là heuristic cần đánh giá chuyên môn. | [mentor_suggest.py](../mentor_suggest.py) |
| A23 | Chuyển GV bỏ xác nhận nhóm | Tính trạng thái từ xác nhận thành viên, giữ waiting_for_members khi còn chờ. | [API/routes/topics.py](../API/routes/topics.py) |
| A24 | Dữ liệu sau làm sạch | Clean/plot/thống kê/export/PowerBI dùng cùng snapshot có version. | [datasets.py](../datasets.py) |
| A25 | API/schema cũ | Sửa Topic.title, JWT chat, calendar legacy, đăng ký hash và init_db không xóa dữ liệu. | [routes/chat.py](../routes/chat.py) |
| A26 | JWT và session | Một login/logout, tạo phiên đúng, bỏ mock trùng; JWT gửi khi logout được thu hồi. | [routes/auth.py](../routes/auth.py) |
| A27 | Từ chối thiếu lý do | Action/status theo enum; từ chối/yêu cầu sửa có lý do ở backend. | [API/routes/topics.py](../API/routes/topics.py) |
| A28 | Mail khi yêu cầu sửa | Review gửi Notification và xếp email cho nhóm; kiểm thử adapter giả. | [API/routes/submissions.py](../API/routes/submissions.py) |
| A29 | Nhắc việc định kỳ | Có worker bảo trì, bảo vệ cron trigger; lịch chạy trên host chưa được cài trong lượt sửa. | [scripts/run_maintenance.py](../scripts/run_maintenance.py) |
| A30 | Đồng bộ trạng thái/chat | Fingerprint tính đủ dữ liệu; trả nhóm chat và cập nhật danh sách qua polling. Chưa nghiệm thu hai trình duyệt. | [API/routes/notifications.py](../API/routes/notifications.py) |
| A31 | Tiến độ giả | Không tự sinh mốc completed khi upload; Khoa/GV tạo mốc/đợt, % và topic được kiểm tra. | [API/routes/progress_rounds.py](../API/routes/progress_rounds.py) |
| A32 | Role viết hoa/thường | Chuẩn hóa khi tạo/nâng cấp, boundary dùng role DB, truy vấn tương thích dữ liệu cũ. | [models.py](../models.py) |
| A33 | Nút chỉ mô phỏng | Nối thêm GV, quota/giới tính/học vị, tài liệu, auto council; Admin về portal thật, kho dùng dữ liệu thật. | [static/assets/js/portal.js](../static/assets/js/portal.js) |
| A34 | Thống kê dữ liệu biên | Kiểm cột/kiểu/cỡ mẫu/phương sai; JSON không NaN; mẫu tham chiếu có mean/correlation/slope/alpha. | [API/statistics.py](../API/statistics.py) |
| A35 | Chẩn đoán thang đo | Có corrected item-total correlation/alpha-if-deleted, bảng UI và Word; không tự tuyên bố thang đo hợp lệ. | [API/statistics.py](../API/statistics.py) |
| A36 | AI báo thành công giả | Thiếu key/provider lỗi trả 503, timeout hữu hạn; context không gửi đề tài chưa duyệt/email GV; chất lượng provider thật chưa đo. | [routes/ai_ideas.py](../routes/ai_ideas.py) |
| A37 | HTML/file không an toàn | Allowlist rich text, escape tên/file/handler động, chặn media URL và đuôi nguy hiểm; avatar giải mã pixel. | [html_safety.py](../html_safety.py) |
| A38 | File/môi trường serverless | File thiếu trả 404; root storage cấu hình chung, quyền tải legacy; không chấp nhận DB/storage tạm trong serverless. Cần storage bền vững ở host. | [storage.py](../storage.py) |
| A39 | Constraint/migration/audit | Thêm bảng policy/settings/outbox/audit/revocation và unique composite; migration từ chối dữ liệu trùng; SQLite bật FK. | [scripts/migrate_schema.py](../scripts/migrate_schema.py) |
| A40 | SMTP làm chậm request | Request xếp outbox, worker giao/retry có timeout; APP_BASE_URL có cấu hình; không coi queue là thư đã tới inbox. | [email_utils.py](../email_utils.py) |
| A41 | Dataset chỉ RAM | Snapshot+owner+version; tải lại sau mất cache, nhận version worker khác; cache giới hạn, worker dọn 30 ngày. Ghi đồng thời vẫn cần load test. | [datasets.py](../datasets.py) |
| A42 | Thống kê/nhãn tiến độ | Tổng số query riêng; hiện chờ thành viên/từ chối; tách approval% khỏi tiến độ nghiên cứu. | [API/routes/dashboard.py](../API/routes/dashboard.py) |
| A43 | Khởi tạo/phát hành | Init không drop; reset demo có guard, backup và phạm vi batch; debug env, lock, README, runner fail đúng và workflow CI. | [README.md](../README.md) |
| A44 | Validation hồ sơ | Kiểm email/phone/DOB/GPA/text/settings; lưu quota/học vị/giới tính thật. | [API/routes/profile.py](../API/routes/profile.py) |
| A45 | Lịch vượt quyền nhóm | Lọc lịch theo người/nhóm; sửa/xóa theo organizer/GVHD/Khoa; bảo vệ status và booking. | [API/routes/calendar.py](../API/routes/calendar.py) |

## Lỗi cũ trong ảnh

- Hủy rồi đăng ký lại, thành viên từ chối và lỗi foreign key: có ca hồi quy; không dùng group đã xóa hoặc ID topic khác để tiếp tục ghi.
- Tick chặn GVHD: tạo/sửa kiểm cùng quy tắc, tắt cho phép thủ công; auto thiếu GV độc lập thì dừng. Badge lọc và JS thiếu giờ đã sửa, còn cần bấm thử trên trình duyệt thật.
- Thành lập hội đồng: một hành động thủ công và một tự chia; đóng modal rồi reload để có dữ liệu mới. Đây vẫn là reload trang sau thành công, chưa chuyển toàn bộ màn hội đồng sang cập nhật tại chỗ.
- Điều kiện hồ sơ: đề cương/tổng kết mới nhất qua hai cấp; các mốc Khoa yêu cầu bắt buộc phải có báo cáo và duyệt. Đợt tiến độ có thông báo/queue mail.
- Quota, chuyển GV, hướng nghiên cứu và danh sách chat: backend dùng quy tắc chung; bỏ ưu tiên tên giảng viên viết cứng, chat list đồng bộ qua polling. Chưa đo độ trễ mạng nhiều phiên.
- Email nộp bài/yêu cầu sửa/kết quả/nhắc việc: có đường phát queue và Notification. Giao Gmail thật, inbox/Spam và scheduler chưa được nghiệm thu.
- Word editor: giữ định dạng văn bản theo allowlist, không giữ HTML tùy ý. Tải mẫu tạo DOCX thật và ghi rõ là tham khảo; tài liệu Khoa tải lên là nguồn chính thức.
- Quyết định/biên bản: API và nút upload/tải được nối; quyền tệp được kiểm tra. Bỏ loại hình “Chuẩn” khỏi form và nhãn nhóm; năm học chính lấy từ dữ liệu.

## Cần làm trên môi trường triển khai

1. Sao lưu DB/file, chạy preflight `python scripts/migrate_schema.py`, xử lý bản ghi trùng nếu có; sau đó mới `--apply`. `run.bat` thực hiện preflight/apply trước khi mở app. Chưa chạy migration vào Supabase thật; bản sao SQLite được thử giữ nguyên dữ liệu và chạy lại không lỗi.
2. Chủ tài khoản phải thu hồi/đổi SMTP từng có trong lịch sử Git. Bản sửa không tự thu hồi được thông tin đã lộ. Cấu hình khóa production độc lập, `APP_BASE_URL`, SMTP và model Groq theo [README](../README.md).
3. Dùng PostgreSQL và storage bền vững trên host. Vercel chỉ có filesystem tạm không đáp ứng thiết kế file hiện tại; cần nền tảng có volume bền vững hoặc tích hợp object storage trước khi đưa bản này lên serverless. Không có bước triển khai thật trong lượt này.
4. Cài lịch chạy `scripts/run_maintenance.py` mỗi 5 phút; theo dõi outbox `failed`, backup và nhật ký. Worker có retry và có thể giao trùng nếu dừng giữa SMTP và ghi trạng thái; queue không phải cam kết exactly-once. Business commit và outbox sau request vẫn có khoảng ngắt nếu process chết trước khi lưu queue.
5. Chạy nghiệm thu trình duyệt desktop/mobile với hai tài khoản đồng thời, PostgreSQL concurrent/load, Gmail và Groq thật. Đã có kiểm tra Chrome headless và ảnh ở hai viewport trong lượt rà mới; nghiệm thu đa trình duyệt và thiết bị thật vẫn chưa hoàn tất. CI workflow đã thêm nhưng chưa được chạy trên GitHub trong lượt này.

Không ghi vào DB/tài khoản thật trong kiểm thử, không sửa báo cáo Word gốc, không gửi email ra ngoài và không đẩy/commit/deploy. Các file upload sẵn có được giữ trên đĩa; `.gitignore` bổ sung loại trừ dữ liệu riêng tư.

## Mức phù hợp cho NCKH

Quy trình phần mềm đã chặt hơn để tiếp tục nghiệm thu và làm thực nghiệm. Chưa đủ bằng chứng kết luận đề tài NCKH đã đạt: tài liệu `NEEDTOREAD/` còn mô tả HOU DATA ANALYTICS và bài toán khảo sát, trong khi sản phẩm bao gồm quản lý quy trình NCKH. Cần thống nhất tên đề tài, mục tiêu/câu hỏi, đối tượng, đóng góp và phạm vi.

Nhóm cần bổ sung thực nghiệm có thể tái lập: dữ liệu tham chiếu thống kê, đối chiếu kết quả công cụ chuẩn và sai số; baseline/tiêu chí cho ghép GV/chia hội đồng; đánh giá người dùng (tỷ lệ hoàn thành thao tác, lỗi, thời gian) và chất lượng gợi ý AI. Không coi số chức năng, alpha cao hoặc một câu trả lời AI là bằng chứng tính mới và hiệu quả. Không tạo số liệu khảo sát hay kết luận thực nghiệm thay cho nhóm.
