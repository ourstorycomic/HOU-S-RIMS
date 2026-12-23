# Triển khai đợt nộp báo cáo

Trang dùng chung cho Khoa và Admin: `/faculty/report-rounds`. Liên kết nằm ở thanh bên và trang Đợt NCKH.

## Sử dụng

1. Chọn **Tạo đợt nộp**, chọn loại báo cáo và đợt NCKH.
2. Điền mô tả, nội dung cần báo cáo, đầu mối hỗ trợ, thời gian nhận/nộp/xét duyệt. Hai ô **Thông báo triển khai** và **Nội dung cần báo cáo** có thanh công cụ soạn thảo: phông/cỡ chữ, đậm/nghiêng/gạch chân, tiêu đề, danh sách, căn lề, màu chữ/nền, liên kết và xóa định dạng. Định dạng được giữ khi xem trước, mở lại, hiển thị cho sinh viên/GVHD và trong lịch sử yêu cầu. Hạn nộp của đợt mới để trống để thầy cô tự nhập. Thời gian nhập theo `dd/mm/yyyy HH:mm`, giờ Việt Nam.
3. Chọn cấu trúc hồ sơ (tối đa 8 mục), tick các định dạng được nhận. Tick **Khác** để nhập thêm phần mở rộng như `csv`, `odt`, `tar.gz`. Có thể bỏ trống **Tối đa MB** để không đặt giới hạn riêng; nếu nhập thì từ 1 đến 45 MB. Báo cáo chính luôn bắt buộc; tổng hồ sơ tối đa 45 MB.
4. Chọn tệp tại **Mẫu báo cáo đính kèm** ngay trong biểu mẫu và chọn danh sách đề tài áp dụng. Có thể bổ sung văn bản triển khai, biểu mẫu và tài liệu tham khảo ở phần chi tiết sau khi ban hành.
5. Chọn **Xem trước** để kiểm tra, sau đó **Lưu và ban hành**. Hộp xác nhận có **Xác nhận ban hành** và **Kiểm tra lại**. Kiểm tra lại giữ nguyên nội dung/tệp đã nhập và chưa lưu dữ liệu. Xác nhận sẽ lưu cấu hình, tệp mẫu, ban hành, tạo thông báo tài khoản và hàng đợi email trong cùng một giao dịch; nếu lỗi thì thu hồi dữ liệu/tệp vừa tạo, không lưu dở dang.
6. Theo dõi từng nhóm, xem hồ sơ, duyệt cấp Khoa, gia hạn riêng, bổ sung đề tài và xuất CSV mở bằng Excel.

Khoa chỉ quản lý đơn vị của mình; Admin được chọn phạm vi cấp trường. Tên `CNTT`, `Khoa CNTT` và `Khoa Công nghệ thông tin` được đối chiếu cùng một đơn vị. Không áp dụng so khớp gần đúng giữa các Khoa.

Sinh viên tiếp tục dùng bốn tab tại `/student/submit`. Phần chọn đợt chỉ hiển thị trạng thái, thời hạn và nút **Xem thông báo chi tiết**; mô tả dài, nội dung cần báo cáo và liên kết biểu mẫu nằm trong cửa sổ thông báo. Đợt chưa mở/hết hạn/không đủ quyền đều có lý do cụ thể. Đề tài chưa có đợt được triển khai chỉ xem lịch sử cũ ở giao diện này.

Khi công bố, hệ thống gửi thông báo tài khoản và email đến trưởng nhóm, các thành viên đã xác nhận và GVHD của các đề tài được chọn. Người tham gia nhiều nhóm chỉ nhận một thư cho cùng sự kiện. Giao diện tạo mới ban hành ngay sau xác nhận, không có bước lưu bản nháp. Những bản nháp cũ vẫn có thể mở chỉnh sửa rồi ban hành. Thông báo và email giữ nội dung/định dạng đã soạn, thời hạn, cấu trúc hồ sơ, đầu mối hỗ trợ và liên kết tải tài liệu; liên kết tải vẫn yêu cầu đăng nhập đúng quyền. **Xem trước email** ở phần chi tiết dùng chính mẫu dựng email khi gửi. Khoa có thể xem số thư chờ/đang gửi/đã gửi/gửi lỗi; “Đã gửi” là máy chủ SMTP đã tiếp nhận, không phải xác nhận người nhận đã đọc.

Email dùng đầu thư xanh HOU, ô hạn nộp nổi bật, nội dung 16px, thẻ tài liệu và chân thư theo nhận diện hệ thống; bố cục co theo màn hình, không tải ảnh theo dõi từ bên ngoài. Nền tối và màu chữ khó đọc do dán văn bản được loại bỏ ở lúc dán, lưu và hiển thị; tiêu đề, danh sách, màu chữ dễ đọc và tô sáng vẫn được giữ.

Tên tệp có chuỗi mã kho hoặc quá dài được thay bằng tên nghiệp vụ ở giao diện và tên tải xuống, ví dụ **Mẫu đề cương chi tiết.xlsx** hoặc **Hướng dẫn nộp báo cáo tiến độ.pdf**. Các tệp cùng loại được đánh số để phân biệt. Tên gốc và mã lưu trữ vẫn được giữ trong dữ liệu; nội dung tệp và quyền tải không thay đổi. Thiết kế mới áp dụng cho email gửi tiếp theo và phần xem trước.

Hộp thư có **Tất cả**, **Chưa đọc** và **Đã đọc**. Đọc thông báo chỉ cập nhật trạng thái, không xóa bản ghi. Danh sách nhanh ở chuông giới hạn 30 mục và ưu tiên chưa đọc; hộp thư đầy đủ giữ cả lịch sử đã đọc.

GVHD xem yêu cầu và tệp bổ sung tại `/lecturer/progress`. Các bản mới nhất được xác định theo từng đợt; phiên bản của đợt khác không khóa nhầm bài cần duyệt. Khi yêu cầu sửa, có thể nhập hạn nộp lại; mặc định 7 ngày cho bài thuộc đợt triển khai. Bản mới phải được duyệt lại.

## Duyệt báo cáo và lịch sử của Khoa

Mỗi nút hồ sơ trên trang **Đề tài & Nhóm** mở đúng đợt của tài liệu đó; các đợt cùng loại vẫn có biểu mẫu riêng. Nút **Hồ sơ** cho chọn một đợt, không trộn bài nộp của nhiều đợt. Trong trang đợt báo cáo, **Duyệt báo cáo & lịch sử** mở cùng giao diện cho tất cả nhóm thuộc phạm vi Khoa.

Hai cột **Cần Khoa phê duyệt** và **Lịch sử duyệt** độc lập. Hàng chờ chỉ lấy phiên bản mới nhất theo từng nhóm/đợt, đã được GVHD duyệt và chưa có quyết định của Khoa. Sau khi lưu, bài chuyển sang lịch sử ngay trong biểu mẫu. Yêu cầu sửa chuyển sang trạng thái chờ nhóm nộp lại; bản nộp lại chỉ trở về hàng chờ Khoa sau khi GVHD phê duyệt. Những bản đã duyệt không nằm lại trong hàng chờ. Các trạng thái chờ GVHD, chờ nộp lại và chưa nộp được ghi riêng.

Mỗi quyết định mới lưu phiên bản, nhận xét định dạng, người duyệt và thời gian trong `audit_events`. Nhận xét của lần sau không ghi đè ảnh chụp của lần trước. Hồ sơ cũ vẫn đọc được quyết định đã lưu; nhật ký cũ chưa có ảnh chụp nhận xét được ghi chú rõ, không suy đoán nhận xét từng lần. Khoa chỉ xem/duyệt đúng phạm vi của mình, Admin xem toàn bộ. Token trạng thái giúp từ chối lưu từ biểu mẫu đã cũ hoặc đã được người khác xử lý.

API `GET /api/submission-rounds/review-options` trả các đợt được xem; `GET /api/submission-rounds/review-workbench?key=round:<id>` trả hàng chờ, lịch sử và nhóm chưa sẵn sàng. Thêm `topic_id` để giới hạn một nhóm; thêm `report_type` cho danh sách lựa chọn. Hồ sơ trước triển khai dùng khóa riêng theo loại báo cáo/cột mốc. Các quyết định vẫn lưu qua API duyệt Khoa hiện có, kèm `review_token`.

## Nhận diện trường trong email

Phần đầu thư dùng biểu trưng HOU, gồm logo chính và logo mờ làm nền bên phải. Tiêu đề trắng trên nền xanh đậm, nội dung và tài liệu ở nền trắng; tên đơn vị ban hành được hiển thị cùng loại đợt. Logo dùng URL HTTPS công khai trong cả xem trước và thư gửi, không có MIME ảnh/Content-ID/tệp `hou-logo.png` nên không tạo thêm tệp ảnh ở danh sách đính kèm của Gmail. Nội dung thuần văn bản, HTML và tệp tài liệu thực sự đính kèm vẫn được giữ. Thư không có tài liệu dùng `multipart/alternative`; thư có tài liệu dùng `multipart/mixed` với chính những tệp được chỉ định.

Có thể cấu hình `MAIL_LOGO_URL` trỏ tới ảnh PNG công khai của đơn vị (không yêu cầu đăng nhập). Nếu để trống và `APP_BASE_URL` là HTTPS công khai, dùng logo tĩnh của hệ thống. Với localhost, dùng PNG HOU nền trong suốt từ `https://cdn.jsdelivr.net/npm/vnlogos@0.10.0/logos/brands/hou.png` đã cố định phiên bản; có thể thay bằng URL kho ảnh do trường quản lý khi triển khai. URL không hợp lệ hoặc nội bộ sẽ không được chọn. Chỉ dùng một URL cố định cho mọi người nhận, không chèn tham số theo dõi. Nếu người nhận chặn tải ảnh ngoài, tên trường và toàn bộ nội dung dạng chữ vẫn đọc được. Mẫu mới áp dụng cho thư gửi tiếp theo; không tự gửi lại hoặc sửa thư đã gửi.

## Dữ liệu và chính sách

Trang sinh viên dùng chung một bố cục cho `/student/submit` và phần chuyển tab trong cổng sinh viên. Thông tin đợt nằm phía trên, tệp và nút xác nhận ở khu vực chính; lịch sử có chiều cao theo nội dung và vùng cuộn riêng khi có nhiều phiên bản. Ghi chú cùng liên kết bổ trợ được mở theo nhu cầu, giữ đầy đủ trình soạn thảo văn bản. Nút nộp bám đáy vùng thao tác khi nội dung dài; trên điện thoại các phần xếp thành một cột.

- Một đợt nộp thuộc một đợt NCKH và một loại báo cáo; danh sách đề tài áp dụng được lưu cụ thể.
- Các bảng mới: `submission_rounds`, `submission_round_targets`, `submission_round_documents`, `round_submissions`, `submission_files`, `submission_round_notices`.
- Bảng `submissions` cũ được giữ nguyên cấu trúc. Liên kết đợt, phiên bản độc lập, thời điểm nộp muộn và ảnh chụp yêu cầu được lưu ở `round_submissions`.
- Tệp mới dùng mã kho tương đối, được tải qua endpoint kiểm tra quyền. Hướng dẫn ngừng áp dụng vẫn giữ để tra cứu lịch sử.
- Đợt đã công bố cần lý do khi chỉnh sửa; loại báo cáo, phạm vi và luồng duyệt được cố định. Khi đã có bài nộp, không đổi cấu trúc hồ sơ; cập nhật hướng dẫn bằng văn bản hoặc tạo đợt mới.
- Hạn đăng ký NCKH không ghi đè hạn nhận của đợt báo cáo. Ngoại lệ gia hạn/chỉnh sửa áp dụng riêng từng nhóm.
- “Đã nộp” và “Hoàn thành xét duyệt” là hai trạng thái khác nhau. Điều kiện vào hội đồng kiểm tra bản nộp mới nhất được GVHD và Khoa phê duyệt ở tất cả đợt đã công bố áp dụng cho nhóm, bỏ qua đợt hủy.
- Dữ liệu `progress_rounds` cũ được chuyển sang mô hình mới bằng liên kết, không sao chép hoặc xóa bài nộp. Quá trình chuyển không gửi lại thông báo công bố cũ.

## Cập nhật cơ sở dữ liệu

Sao lưu trước khi cập nhật. Với môi trường cục bộ đã chọn đúng `DATABASE_URL`, chạy:

```powershell
.\.venv\Scripts\python.exe scripts/migrate_schema.py --apply
```

Lệnh tạo bảng/chỉ mục và chuyển các đợt tiến độ cũ. Có thể chạy lại. Đối với Supabase, cần duyệt và áp dụng các cập nhật cấu trúc nền còn thiếu trước, sau đó tệp `scripts/migrations/20261221_submission_rounds.sql`; tệp mới bật RLS và thu hồi quyền Data API công khai trên sáu bảng nội bộ. Việc chuyển dữ liệu cũ chạy trong ngữ cảnh ứng dụng sau khi cấu trúc đã sẵn sàng. Máy chủ không tự tạo bảng PostgreSQL khi khởi động.

## Công bố theo lịch và nhắc hạn

Worker sau kiểm tra lịch mỗi 60 giây, tạo thông báo trong hệ thống và hàng đợi email; thêm `--send-mail` để gửi các thư thuộc đợt nộp báo cáo:

```powershell
.\.venv\Scripts\python.exe scripts/run_report_round_worker.py --send-mail
```

Kiểm tra một lần bằng `--once`. Tiến trình dùng cùng `DATABASE_URL` và `UPLOAD_ROOT` với máy chủ. Chỉ chạy một worker cho mỗi môi trường. Các thông báo có khóa chống trùng theo đợt/người nhận/sự kiện. Nhắc hạn mặc định trước 3 ngày và 1 ngày; không nhắc nhóm đang chờ xét duyệt. Các cột mốc do đợt báo cáo quản lý được loại khỏi luồng nhắc cũ để tránh gửi trùng.

Gửi email cần `MAIL_USERNAME`, `MAIL_PASSWORD` hợp lệ và `APP_BASE_URL` là URL hệ thống mà người nhận truy cập được. Worker này chỉ gửi hàng đợi có nhãn `report_round`, không gửi các thư lịch sử khác. Bỏ `--send-mail` để chỉ tạo thông báo/xếp hàng. Gửi lỗi được thử lại tối đa 5 lần, với khoảng chờ tăng dần; thiếu cấu hình thì giữ nguyên hàng đợi. Worker bảo trì chung (`scripts/run_maintenance.py`) vẫn có thể gửi toàn bộ hàng đợi khi được vận hành riêng. Khi triển khai máy chủ lâu dài, cấu hình dịch vụ hoặc lịch tác vụ để worker tự chạy lại sau khi máy khởi động. `UPLOAD_ROOT` phải là kho lưu trữ bền vững.

Để nâng cấp đúng những email công bố cũ còn chưa gửi sang mẫu đầy đủ, chạy `python scripts/upgrade_report_round_notices.py` để xem số lượng; thêm `--apply` để áp dụng sau sao lưu. Lệnh chỉ đối chiếu chính xác thư công bố cũ đang chờ và thông báo tương ứng, không tạo thêm thư hay gửi lại thư đã gửi.

## Điều kiện đưa nhóm vào hội đồng

Danh sách xét hội đồng lấy từ các đợt báo cáo đã công bố và áp dụng cho đúng đề tài/nhóm. Mọi đợt trong danh sách này đều phải có phiên bản bài nộp mới nhất được GVHD và Khoa phê duyệt (`status=approved`, `faculty_status=approved`), kể cả đợt bổ sung không đánh dấu bắt buộc. Không dùng bài nộp cũ, bài của nhóm khác hoặc trạng thái `not_required` để thay cho quyết định cấp Khoa. Không có đợt đã công bố áp dụng thì chưa đủ điều kiện; không cố định phải có riêng loại đề cương và tổng kết khi kế hoạch chưa triển khai các loại đó.

Đợt nháp, lịch chưa đến thời điểm công bố và đợt hủy không được tính. Hồ sơ đã lưu trữ, kể cả đợt lưu trữ đã gỡ khỏi danh sách, vẫn giữ kết quả khi xét. Đợt chỉ có GVHD duyệt vẫn cần Khoa xác nhận riêng trước khi vào hội đồng; với đợt loại này đã lưu trữ và còn trạng thái `not_required`, Khoa chỉ được bổ sung quyết định phê duyệt, không sửa hoặc yêu cầu nộp lại hồ sơ đã khóa. Đợt đã xóa giữ nguyên chế độ chỉ tra cứu.

Tạo mới, sửa thành phần đề tài và gom nhóm tự động đều dùng chung phép kiểm tra trên máy chủ. Lúc lưu hội đồng, máy chủ khóa và đọc lại các đợt liên quan trước khi kiểm tra để không dựa vào trạng thái cũ từ giao diện. Form hội đồng hiển thị số đợt đã được Khoa duyệt và danh sách nhóm chưa đủ điều kiện kèm lý do.

## Lưu và tra cứu đợt đã xóa

Khoa chỉ được xóa đợt thuộc đơn vị mình; Admin được quản lý toàn hệ thống. Biểu tượng thùng rác đỏ trên thẻ mở bản kiểm tra tác động: số nhóm, phiên bản bài nộp, tệp và hồ sơ còn chờ duyệt. Người thực hiện phải nhập lý do và gõ lại chính xác tên đợt. Nếu dữ liệu thay đổi sau khi mở hộp xác nhận, máy chủ yêu cầu kiểm tra lại.

Xóa là gỡ khỏi danh sách làm việc, giữ dữ liệu phục vụ tra cứu. Đợt đang công bố phải được xác nhận hủy cùng lúc: dừng nhận/xét duyệt bài, dừng lịch nhắc; thông báo tài khoản và email hủy được xếp hàng cho sinh viên, GVHD liên quan. Thư triển khai/nhắc hạn còn chờ được ngừng gửi; thư đã gửi không bị thu hồi. Đợt nháp/chưa đến lịch công bố không phát thông báo; đợt đã hủy/lưu trữ không gửi lại thông báo hủy.

Các trạng thái `deleted_draft`, `deleted_cancelled`, `deleted_archived` dùng cột trạng thái hiện có, không cần thêm cột. `lifecycle_status` giữ ý nghĩa hủy/lưu trữ: đợt hủy không ràng buộc nghiệm thu; kết quả và nghĩa vụ đã ghi nhận ở đợt lưu trữ vẫn được giữ nguyên. Tệp, phiên bản, yêu cầu tại thời điểm nộp, thông báo và audit được giữ; mọi cập nhật vào đợt đã xóa đều bị chặn. Không có thao tác xóa vật lý qua giao diện.

`GET /api/submission-rounds/<id>/deletion-preview` trả thông tin tác động và token phiên kiểm tra; `DELETE /api/submission-rounds/<id>` yêu cầu `reason`, `confirm_name`, `token` và `confirm_cancel=true` nếu đợt còn công bố. Khóa đợt được dùng chung với luồng nộp/xét duyệt để tuần tự hóa thay đổi. Ghi trạng thái, audit và thông báo trong cùng giao dịch. Mục **Xem đợt đã xóa** dùng `include_deleted=1` cho người quản lý đúng phạm vi; sinh viên vẫn có thể chọn đợt đã có bài nộp để xem lại lịch sử.

## Kiểm thử chức năng

```powershell
.\.venv\Scripts\python.exe qa/check_submission_rounds.py
.\.venv\Scripts\python.exe qa/check_report_mail.py
.\.venv\Scripts\python.exe qa/check_report_issuance.py
.\.venv\Scripts\python.exe qa/check_report_deletion.py
.\.venv\Scripts\python.exe qa/check_council_reports.py
.\.venv\Scripts\python.exe qa/check_faculty_report_reviews.py
.\.venv\Scripts\python.exe qa/check_communications.py
```

Bộ kiểm thử dùng dữ liệu giả và chặn SMTP. Không chạy đồng thời các bộ audit cùng dùng `qa/audit.sqlite.db`.

Kiểm tra giao diện riêng bằng `qa/serve_submission_rounds.py`, cổng 5055. Các đường dẫn `/qa/fixture/faculty`, `/qa/fixture/admin`, `/qa/fixture/student`, `/qa/fixture/lecturer` chỉ tồn tại trong máy chủ QA. Cookie và khóa phiên QA được tách khỏi ứng dụng thật.
