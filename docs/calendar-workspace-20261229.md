# Lịch hẹn và phản hồi

Hai vai trò dùng chung cột thông báo có thu gọn, bộ lọc lịch, danh sách đầy đủ có tìm kiếm và popup chi tiết. Lịch đã từ chối / hủy vẫn tra cứu được trong danh sách và có lịch sử phản hồi; không chiếm ô lịch đang hoạt động.

Trùng giờ là cảnh báo trước khi gửi và trong kết quả tạo lịch. API vẫn tạo lịch trùng; kiểm tra ngày quá khứ, khoảng giờ đảo ngược và giờ làm việc giữ nguyên.

Popup đặt lịch, đồng ý, từ chối và hủy lịch dùng trình soạn thảo với chữ đậm, nghiêng, phông chữ, cỡ chữ, màu và danh sách. Từ chối cần lý do; đồng ý / hủy có thể để trống phản hồi. Tệp luôn tùy chọn: tối đa 5 tệp, tổng dung lượng 3 MB. Giới hạn nhỏ áp dụng đồng nhất ở giao diện và API để yêu cầu multipart phù hợp với môi trường function đang triển khai. Máy chủ kiểm tra nội dung tệp và quyền tải xuống; lưu thất bại hoàn tác trạng thái cùng các tệp mới.

## Nâng cấp cơ sở dữ liệu

Hai bảng mới `meeting_responses`, `meeting_attachments` được tạo bởi migration sẵn có. Sao lưu dữ liệu và chạy trước khi đưa mã mới lên môi trường đang dùng:

```powershell
.venv\Scripts\python.exe scripts\migrate_calendar_feedback.py
.venv\Scripts\python.exe scripts\migrate_calendar_feedback.py --apply
```

Không cần đổi cột dữ liệu lịch hiện có. Migration này chỉ tạo hai bảng mới và bật RLS trên PostgreSQL. Tệp sử dụng backend lưu trữ riêng tư đã cấu hình của hệ thống.

## Kiểm tra

```powershell
.venv\Scripts\python.exe -X utf8 qa\check_calendar_workspace.py
.venv\Scripts\python.exe -X utf8 qa\check_profile_calendar_alignment.py
.venv\Scripts\python.exe -X utf8 qa\check_workflow_polish.py
.venv\Scripts\python.exe -X utf8 qa\run_calendar_workspace_browser.py
```

Bộ trình duyệt dùng Chrome headless với profile riêng, dữ liệu giả, chặn SMTP và máy chủ thử nghiệm riêng; cần truy cập CDN giao diện. Kiểm tra ở chiều rộng 390 và 1440 px, bao gồm cảnh báo trùng giờ, toolbar, tệp tùy chọn, lỗi tải tệp, lịch sử và quyền tải xuống.
