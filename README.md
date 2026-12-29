# HOU S-RIMS

Hệ thống quản lý nghiên cứu khoa học sinh viên và phân tích dữ liệu khảo sát.
Ứng dụng sử dụng Python 3.13, Flask và SQLAlchemy; hỗ trợ SQLite cho phát triển,
PostgreSQL cho môi trường triển khai nhiều người dùng.

## Chức năng

- Quản lý đợt NCKH, nhóm nghiên cứu, đăng ký đề tài và phân công giảng viên hướng dẫn.
- Nộp đề cương, báo cáo tiến độ, tổng kết; theo dõi phiên bản và kết quả duyệt.
- Thành lập hội đồng, chấm độc lập theo rubric và công bố kết quả nghiệm thu.
- Lịch hẹn, trao đổi nhóm, thông báo hệ thống, email và nhắc hạn.
- Portfolio cá nhân với ảnh đại diện, ảnh/PDF minh chứng, thông tin nguồn và lịch sử xác minh.
- Nhập CSV/XLSX/SAV; làm sạch dữ liệu, biểu đồ, thống kê, xuất Word và kết nối Power BI.
- Trợ lý AI hỗ trợ phát triển ý tưởng và diễn giải kết quả phân tích. Nội dung gợi ý cần được đối chiếu với nguồn và chuyên môn của người hướng dẫn.

## Khởi chạy trên Windows

1. Tạo môi trường: `py -3.13 -m venv .venv`.
2. Cài phụ thuộc: `.venv\Scripts\python.exe -m pip install -r requirements.lock`.
3. Sao chép `.env.example` thành `.env` và thiết lập cấu hình phù hợp.
4. Chạy `run.bat`, sau đó truy cập `http://127.0.0.1:5000`.

`run.bat` kiểm tra schema và bổ sung bảng/chỉ mục còn thiếu trước khi khởi động.
Nếu phát hiện dữ liệu trùng, migration dừng để người quản trị xử lý, không tự xóa hồ sơ.

`init_db.py` chỉ tạo bảng còn thiếu. Để cấp quản trị viên đầu tiên, thiết lập
`INITIAL_ADMIN_PASSWORD` (tối thiểu 12 ký tự) và `INITIAL_ADMIN_EMAIL`.
Tài khoản giảng viên/sinh viên được cấp qua chức năng quản trị hoặc đăng ký sinh viên.

## Cấu trúc mã nguồn

| Vị trí | Vai trò |
|---|---|
| `app.py`, `models.py` | Khởi động Flask, cấu hình và mô hình dữ liệu |
| `routes/` | Các trang và API phân tích dữ liệu; đăng ký tại `routes/__init__.py` |
| `API/routes/` | API nghiệp vụ NCKH; đăng ký tại `API/routes/__init__.py` |
| Các mô-đun Python dùng chung ở thư mục gốc | Quy tắc nghiệp vụ, lưu trữ, gửi mail, hồ sơ và báo cáo được nhiều route sử dụng |
| `templates/`, `static/` | Giao diện đang chạy và tài nguyên trình duyệt |
| `scripts/` | Migration, worker và công cụ quản trị chạy thủ công |
| `qa/` | Dữ liệu giả, bộ kiểm thử và công cụ kiểm tra giao diện |

Các URL `/student/...` dùng chung `templates/student.html` và các component;
riêng đặt lịch dùng `templates/student/book_slot.html`. Hồ sơ sinh viên và
giảng viên dùng `templates/profile.html`; `/admin` chuyển về dashboard Khoa.
Khi sửa giao diện, đối chiếu route đang đăng ký trước khi tạo thêm template.

Khởi tạo cơ sở dữ liệu dùng `init_db.py`; nâng cấp schema dùng
`scripts/migrate_schema.py`. Các script reset demo và nhập dữ liệu quyết định
là công cụ quản trị tùy chọn, không phải thành phần tự chạy cùng website.

## Cấu hình

| Biến môi trường | Mục đích |
|---|---|
| `APP_ENV` | `development` hoặc `production` |
| `DATABASE_URL` | Kết nối cơ sở dữ liệu; production sử dụng PostgreSQL |
| `SECRET_KEY`, `JWT_SECRET_KEY` | Hai khóa độc lập, ngẫu nhiên, tối thiểu 32 ký tự |
| `APP_BASE_URL` | URL HTTPS của hệ thống, dùng cho liên kết trong email |
| `UPLOAD_ROOT` | Thư mục lưu tệp bền vững, do backend quản lý |
| `UPLOAD_BACKEND` | `filesystem` cho máy có ổ đĩa bền vững; `supabase` cho Vercel |
| `SUPABASE_URL` | URL dự án Supabase khi dùng Storage |
| `SUPABASE_SECRET_KEY` | Khóa chỉ dùng phía máy chủ, truy cập kho tệp riêng tư |
| `SUPABASE_STORAGE_BUCKET` | Kho tệp riêng tư, mặc định `hou-s-rims-private` |
| `MAIL_USERNAME`, `MAIL_PASSWORD` | Thông tin xác thực SMTP |
| `GROQ_API_KEY` | Khóa dịch vụ trợ lý AI; có thể để trống khi chưa sử dụng |
| `GROQ_MODELS` | Danh sách model được tài khoản dịch vụ cho phép, phân cách bằng dấu phẩy |
| `MENTOR_MAX_TOPICS` | Chỉ tiêu hướng dẫn mặc định khi chưa có thiết lập cá nhân |

Trong môi trường phát triển, khóa được tạo và lưu riêng trong `instance/*.key`.
Không đưa `.env`, tệp khóa, cơ sở dữ liệu hoặc tài liệu người dùng vào Git.
Thông tin xác thực từng bị lộ cần được thu hồi và cấp lại tại dịch vụ tương ứng.

## Cơ sở dữ liệu và lưu trữ

Sao lưu cơ sở dữ liệu và tệp tải lên trước mỗi lần nâng cấp:

```powershell
.venv\Scripts\python.exe scripts\migrate_schema.py
.venv\Scripts\python.exe scripts\migrate_schema.py --apply
```

Lệnh đầu chỉ kiểm tra. `--apply` tạo bảng mới, thêm chỉ mục và chuẩn hóa vai trò.
Các ràng buộc duy nhất bảo vệ thành viên nhóm, đề tài theo đợt, thành viên hội đồng
và phiếu chấm độc lập. Cần kiểm tra migration trên staging PostgreSQL trước khi nâng cấp production.

Tệp tải lên được lưu ngoài thư mục mã nguồn `static/`. Các đường tải kiểm tra
đăng nhập và quyền đối với hồ sơ. Triển khai serverless yêu cầu PostgreSQL và
Supabase Storage hoặc volume bền vững. Với `UPLOAD_BACKEND=supabase`, mỗi tệp
được lưu vào bucket riêng tư trước khi xác nhận thành công; bản trên ổ tạm chỉ
là cache và được tải lại khi máy chủ khởi động mới. Không dùng publishable/anon
key thay cho khóa phía máy chủ và không đưa khóa Storage vào JavaScript.

Trên Vercel, đặt các biến trên trong môi trường **Production**, cùng với
`APP_ENV=production`, hai khóa phiên độc lập và `APP_BASE_URL` là tên miền thật.
`DATABASE_URL` chỉ đặt ở Development sẽ không có hiệu lực cho Production.
Đồng bộ tài liệu hiện có vào bucket trước khi chuyển sang Storage; các tệp chỉ
có trên máy cá nhân không tự xuất hiện trên môi trường triển khai.

## Email và tác vụ định kỳ

Email được ghi vào hàng đợi `outgoing_emails`. Thiết lập scheduler chạy lệnh sau
mỗi 5 phút, với working directory và cấu hình môi trường của dự án:

```powershell
.venv\Scripts\python.exe scripts\run_maintenance.py
```

Worker xử lý hàng đợi email, nhắc hạn cột mốc/hội đồng và dọn dữ liệu khảo sát
quá 30 ngày. Email có timeout và tối đa 5 lần thử; theo dõi trạng thái `failed`.
Nếu worker dừng sau khi SMTP nhận thư nhưng trước khi cập nhật trạng thái,
thư có thể được giao lại.

Endpoint `/api/notifications/cron/check-deadlines` chỉ quét nhắc việc, yêu cầu
quyền Khoa/Admin hoặc Bearer `CRON_SECRET`; việc gửi thư do worker đảm nhiệm.

## Quy trình nghiệp vụ

Mỗi sinh viên chỉ tham gia một nhóm/lời mời đang hoạt động trong một đợt;
nhóm có tối đa 5 người gồm trưởng nhóm. Đề tài được gửi giảng viên hướng dẫn
sau khi các thành viên xác nhận, sau đó chuyển Khoa phê duyệt.

Hồ sơ nghiệm thu yêu cầu phiên bản đề cương, tổng kết và các mốc tiến độ bắt buộc
được giảng viên lẫn Khoa duyệt. Hội đồng có một chủ tịch, một thư ký và ít nhất
một ủy viên. Chấm điểm theo rubric thang 10; Khoa chỉ công bố khi đủ phiếu hợp lệ.

Hồ sơ cá nhân hiển thị ngay sau khi lưu. Xác minh áp dụng riêng từng mục với
năm trạng thái: tự khai, có minh chứng chưa xác minh, đã xác minh, xác thực từ
dữ liệu chính thức và bị từ chối xác minh. Giảng viên/Khoa đối chiếu trong phạm vi
phụ trách; Admin xử lý gian lận. Chỉnh sửa nội dung hoặc thay minh chứng hủy hiệu
lực xác minh cũ, đồng thời giữ lịch sử. Thành tích đủ điều kiện xét điểm phải có
xác minh và căn cứ quy chế nhà trường; hệ thống không tự đặt số điểm quy đổi.

Mẫu tài liệu tích hợp là mẫu tham khảo; tài liệu do Khoa ban hành được quản lý
riêng. Các ngưỡng, chỉ tiêu và quyền ngoại lệ cần được đơn vị phụ trách nghiệm thu
theo quy chế áp dụng.

## Phân tích dữ liệu

Dữ liệu khảo sát được gắn chủ sở hữu và lưu theo phiên bản trên đĩa. Biểu đồ,
thống kê, kết nối Power BI và báo cáo Word sử dụng cùng phiên bản đã làm sạch.

Các phép phân tích kiểm tra cột đầu vào, cỡ mẫu và phương sai. Giá trị không
xác định không được xuất dưới dạng JSON `NaN`. Cronbach alpha có tương quan
biến–tổng hiệu chỉnh và alpha-if-deleted; kết quả là căn cứ tham khảo để xem xét
thang đo, không phải quyết định tự động loại biến hoặc chứng nhận tính hợp lệ.

## Kiểm thử

Chạy toàn bộ bộ kiểm tra:

```powershell
.venv\Scripts\python.exe -X utf8 qa\run_checks.py
```

Các bộ kiểm tra chạy tuần tự trên SQLite và dữ liệu tổng hợp trong `qa/`, bật
khóa ngoại, không nạp `.env` và chặn SMTP. Node.js cần có trong PATH để kiểm tra
JavaScript. Lệnh trả mã lỗi khi có ca không đạt, lỗi script, thiếu tài nguyên hoặc
route trùng. Kết quả tổng hợp nằm tại `qa/fix-summary.json`.

Các ca tự động bao phủ phân quyền, dữ liệu biên, vòng đời đề tài, hồ sơ, hội đồng,
chấm điểm, thông báo và xác minh minh chứng. Nghiệm thu phát hành cần bổ sung
kiểm tra giao diện trên thiết bị thật, PDF xuất ra, tải đồng thời PostgreSQL,
giao nhận email và dịch vụ trợ lý trên môi trường triển khai.

## Triển khai

Sử dụng WSGI server phía sau HTTPS reverse proxy và tắt `FLASK_DEBUG`.
Ví dụ trên Linux, sau khi áp dụng migration:

```sh
gunicorn --workers 2 --bind 127.0.0.1:5000 app:app
```

Cần có lưu trữ bền vững, lịch tác vụ, theo dõi hàng đợi email, nhật ký vận hành
và chính sách sao lưu/khôi phục trước khi mở hệ thống cho người dùng.
