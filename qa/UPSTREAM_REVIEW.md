# Đối chiếu bản cục bộ với GitHub

Yêu cầu: hợp nhất bản đang sửa với bản mới trên GitHub và kiểm thử lại toàn hệ thống.

## Trạng thái Git đã xác minh

- Remote: `https://github.com/ourstorycomic/HOU-S-RIMS.git`.
- Đã chạy `git fetch origin --prune`, đối chiếu các nhánh remote, pull request refs và tag refs.
- `origin/main` đang ở `c787f4f654437278d50109d10b7de2933818d69a` (`fixed all`, 20/12/2026 22:10:27 +07:00), trùng nền của bản cục bộ trước khi lưu checkpoint.
- Đã lưu toàn bộ 104 tệp thay đổi/thêm mới vào checkpoint cục bộ `fb999b2`, trên nhánh `codex/integrate-upstream-20261221-222352`. Không đẩy lên GitHub.
- `origin/main` là tổ tiên của checkpoint. Đối chiếu `HEAD...origin/main` tại checkpoint có một commit cục bộ và không có commit main nào còn thiếu.
- Một số nhánh tính năng tháng 9–11 còn lịch sử riêng. Chưa nhập các nhánh này vì chưa có căn cứ xác định chúng là bản mới người dùng đang nhắc tới.
- Lệnh `git merge --ff-only origin/main` đã trả `Already up to date`. Chưa thực hiện merge một phiên bản mới: chưa có commit main mới hơn được tìm thấy. Đã yêu cầu người dùng cung cấp nhánh, PR hoặc commit muốn hợp nhất.

Chi tiết máy đọc được: [upstream-comparison.json](upstream-comparison.json). Các số `commits_missing_locally` ở nhánh tính năng cũ không đồng nghĩa đó là bản cập nhật mới cần nhập.

## Kiểm thử độc lập với việc xác định bản mới

**Kết quả chạy lại: 3.022/3.022 ca backend trong tám bộ; 40/40 kiểm tra Chrome; 9/9 kiểm tra HTTP đạt.** Bao gồm 60 kịch bản luồng với 203 bước. Chưa tìm thấy lỗi mới trong các ca đã chạy, không có exception JavaScript hoặc HTTP lỗi nội bộ trong lượt Chrome này.

- Chạy lại đầy đủ tám bộ kiểm thử backend bằng `qa/run_checks.py`, dữ liệu tổng hợp và cơ sở dữ liệu QA riêng.
- Chạy Chrome headless riêng với tài khoản QA: form, modal, nội dung có định dạng, thêm nguồn, viewport mobile, bộ lọc/tìm kiếm, xác nhận phê duyệt và các trang theo vai trò.
- Kiểm tra HTTP máy chủ localhost với bốn vai trò và tài khoản hiện có. Không đổi mật khẩu hoặc gửi thư thật.
- Kết quả cuối được ghi vào [fix-summary.json](fix-summary.json), [browser-flow-results.json](browser-flow-results.json) và [live-validation-smoke.json](live-validation-smoke.json).

Không coi kết quả kiểm thử bản hiện tại là bằng chứng một bản GitHub chưa xác định đã được hợp nhất. Khi có ref mới, cần đối chiếu diff, giải quyết thay đổi giao nhau và chạy lại các kiểm tra liên quan cùng toàn bộ hồi quy.
