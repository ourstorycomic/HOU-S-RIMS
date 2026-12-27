# Rà soát kích thước nút – 27/12/2026

## Thay đổi

- Bổ sung cỡ nút dùng chung: mặc định 34 px, nhỏ 30 px, rất nhỏ 28 px; vùng bấm tối thiểu 40 px trên thiết bị cảm ứng. Không đặt chiều cao tối đa để tránh cắt chữ.
- Giữ nhãn thao tác ngắn trên một dòng, không cho nút bị co hẹp khi đứng cạnh đoạn văn. Nút biểu tượng giữ hình vuông; trình soạn thảo giữ bộ điều khiển riêng.
- Sửa các hàng tải biên bản/quyết định, trạng thái kết quả và thanh thao tác hội đồng. Cột hướng dẫn chuyển xuống dưới khi không đủ chỗ.
- Rút gọn nhãn gửi đăng ký, chọn/nhắn giảng viên, chấm điểm và cập nhật kết quả. Các hành động và bước xác nhận giữ nguyên.
- Sửa cột công cụ phân tích quá hẹp ở màn hình laptop; giữ toàn bộ chức năng.
- Nạp CSS chung cả ở trang đăng nhập và tăng phiên bản JavaScript có thay đổi để tránh dùng bản cũ.

## Xác minh

- `qa/audit_extended.py`: 213 kiểm tra qua, không có lỗi render, JavaScript hay API.
- `qa/check_button_layout_browser.mjs`: 105 kiểm tra qua trên Chrome thực, không có lỗi runtime hoặc HTTP nội bộ ngoài dự kiến.
- `qa/check_reported_issues_browser.mjs`: 15 luồng hồi quy qua, gồm hồ sơ giảng viên, nhập sinh viên, chuyển giảng viên, sửa trạng thái đề tài, hồ sơ năng lực, phiếu chấm điểm, chat và phân tích.
- Rà 29 trang của sinh viên, giảng viên, quản trị và trang đăng nhập ở 1440, 1024, 390 px. Kiểm tra chiều cao, xuống dòng, chữ tràn và nút tràn màn hình; bảng có vùng cuộn ngang được kiểm tra theo khung riêng.
- Kiểm tra popup thành lập hội đồng, tải biên bản, tải quyết định, cập nhật kết quả, chấm điểm, hòm thư và xác nhận xóa thư trên máy tính/điện thoại.
- Bấm nút thực qua Chrome để tải biên bản và quyết định mẫu thành công. Thao tác xóa thư được hủy ở bước xác nhận.
- Mọi thao tác ghi trong kiểm thử dùng cơ sở dữ liệu QA và tệp mẫu riêng; gửi email bị chặn. Không xóa hay sửa dữ liệu production.

Chạy kiểm tra giao diện bằng `python -X utf8 qa/serve_button_review.py`, Chrome headless với cổng CDP 9227, rồi `node --experimental-websocket qa/check_button_layout_browser.mjs`.
