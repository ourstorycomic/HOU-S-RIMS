# Triển khai đợt nộp báo cáo

Trang dùng chung cho Khoa và Admin: `/faculty/report-rounds`. Liên kết nằm ở thanh bên và trang Đợt NCKH.

## Sử dụng

1. Chọn **Tạo đợt nộp**, chọn loại báo cáo và đợt NCKH.
2. Điền mô tả, nội dung cần báo cáo, đầu mối hỗ trợ, thời gian nhận/nộp/xét duyệt. Hai ô **Thông báo triển khai** và **Nội dung cần báo cáo** có thanh công cụ soạn thảo: phông/cỡ chữ, đậm/nghiêng/gạch chân, tiêu đề, danh sách, căn lề, màu chữ/nền, liên kết và xóa định dạng. Định dạng được giữ khi xem trước, mở lại, hiển thị cho sinh viên/GVHD và trong lịch sử yêu cầu. Hạn nộp của đợt mới để trống để thầy cô tự nhập. Thời gian nhập theo `dd/mm/yyyy HH:mm`, giờ Việt Nam.
3. Chọn cấu trúc hồ sơ (tối đa 8 mục), định dạng, dung lượng và danh sách đề tài. Báo cáo chính luôn bắt buộc; tổng hồ sơ tối đa 45 MB.
4. Chọn tệp tại **Mẫu báo cáo đính kèm** ngay trong biểu mẫu, rồi lưu nháp. Có thể bổ sung văn bản triển khai, biểu mẫu và tài liệu tham khảo ở phần chi tiết. Mẫu đính kèm được lưu cùng đợt trong một lần; nếu lưu tệp lỗi thì lần lưu đó không tạo bản nháp dở dang.
5. Xem trước, rồi công bố ngay hoặc đặt lịch trước thời điểm mở nhận.
6. Theo dõi từng nhóm, xem hồ sơ, duyệt cấp Khoa, gia hạn riêng, bổ sung đề tài và xuất CSV mở bằng Excel.

Khoa chỉ quản lý đơn vị của mình; Admin được chọn phạm vi cấp trường. Tên `CNTT`, `Khoa CNTT` và `Khoa Công nghệ thông tin` được đối chiếu cùng một đơn vị. Không áp dụng so khớp gần đúng giữa các Khoa.

Sinh viên tiếp tục dùng bốn tab tại `/student/submit`. Mỗi tab chọn một đợt đã công bố, đọc hướng dẫn, tải biểu mẫu và nộp đủ tệp theo yêu cầu. Đợt chưa mở/hết hạn/không đủ quyền đều có lý do cụ thể. Đề tài chưa có đợt được triển khai chỉ xem lịch sử cũ ở giao diện này.

GVHD xem yêu cầu và tệp bổ sung tại `/lecturer/progress`. Các bản mới nhất được xác định theo từng đợt; phiên bản của đợt khác không khóa nhầm bài cần duyệt. Khi yêu cầu sửa, có thể nhập hạn nộp lại; mặc định 7 ngày cho bài thuộc đợt triển khai. Bản mới phải được duyệt lại.

## Dữ liệu và chính sách

- Một đợt nộp thuộc một đợt NCKH và một loại báo cáo; danh sách đề tài áp dụng được lưu cụ thể.
- Các bảng mới: `submission_rounds`, `submission_round_targets`, `submission_round_documents`, `round_submissions`, `submission_files`, `submission_round_notices`.
- Bảng `submissions` cũ được giữ nguyên cấu trúc. Liên kết đợt, phiên bản độc lập, thời điểm nộp muộn và ảnh chụp yêu cầu được lưu ở `round_submissions`.
- Tệp mới dùng mã kho tương đối, được tải qua endpoint kiểm tra quyền. Hướng dẫn ngừng áp dụng vẫn giữ để tra cứu lịch sử.
- Đợt đã công bố cần lý do khi chỉnh sửa; loại báo cáo, phạm vi và luồng duyệt được cố định. Khi đã có bài nộp, không đổi cấu trúc hồ sơ; cập nhật hướng dẫn bằng văn bản hoặc tạo đợt mới.
- Hạn đăng ký NCKH không ghi đè hạn nhận của đợt báo cáo. Ngoại lệ gia hạn/chỉnh sửa áp dụng riêng từng nhóm.
- “Đã nộp” và “Hoàn thành xét duyệt” là hai trạng thái khác nhau. Điều kiện nghiệm thu kiểm tra tất cả đợt bắt buộc chưa bị hủy, theo đúng luồng duyệt của từng đợt.
- Dữ liệu `progress_rounds` cũ được chuyển sang mô hình mới bằng liên kết, không sao chép hoặc xóa bài nộp. Quá trình chuyển không gửi lại thông báo công bố cũ.

## Cập nhật cơ sở dữ liệu

Sao lưu trước khi cập nhật. Với môi trường cục bộ đã chọn đúng `DATABASE_URL`, chạy:

```powershell
.\.venv\Scripts\python.exe scripts/migrate_schema.py --apply
```

Lệnh tạo bảng/chỉ mục và chuyển các đợt tiến độ cũ. Có thể chạy lại. Đối với Supabase, cần duyệt và áp dụng các cập nhật cấu trúc nền còn thiếu trước, sau đó tệp `scripts/migrations/20261221_submission_rounds.sql`; tệp mới bật RLS và thu hồi quyền Data API công khai trên sáu bảng nội bộ. Việc chuyển dữ liệu cũ chạy trong ngữ cảnh ứng dụng sau khi cấu trúc đã sẵn sàng. Máy chủ không tự tạo bảng PostgreSQL khi khởi động.

## Công bố theo lịch và nhắc hạn

Worker sau kiểm tra lịch mỗi 60 giây, tạo thông báo trong hệ thống và hàng đợi email. Không gửi SMTP trực tiếp:

```powershell
.\.venv\Scripts\python.exe scripts/run_report_round_worker.py
```

Kiểm tra một lần bằng `--once`. Tiến trình dùng cùng `DATABASE_URL` và `UPLOAD_ROOT` với máy chủ. Chỉ chạy một worker cho mỗi môi trường. Các thông báo có khóa chống trùng theo đợt/người nhận/sự kiện. Nhắc hạn mặc định trước 3 ngày và 1 ngày; không nhắc nhóm đang chờ xét duyệt. Các cột mốc do đợt báo cáo quản lý được loại khỏi luồng nhắc cũ để tránh gửi trùng.

Việc gửi email thật dùng worker bảo trì đã có (`scripts/run_maintenance.py`) và cấu hình SMTP hợp lệ. Khi triển khai máy chủ lâu dài, cấu hình dịch vụ hoặc lịch tác vụ để worker tự chạy lại sau khi máy khởi động. `UPLOAD_ROOT` phải là kho lưu trữ bền vững.

## Kiểm thử

```powershell
.\.venv\Scripts\python.exe qa/check_submission_rounds.py
```

Bộ kiểm thử dùng dữ liệu giả và chặn SMTP. Không chạy đồng thời các bộ audit cùng dùng `qa/audit.sqlite.db`.

Kiểm tra giao diện riêng bằng `qa/serve_submission_rounds.py`, cổng 5055. Các đường dẫn `/qa/fixture/faculty`, `/qa/fixture/admin`, `/qa/fixture/student`, `/qa/fixture/lecturer` chỉ tồn tại trong máy chủ QA. Cookie và khóa phiên QA được tách khỏi ứng dụng thật.
