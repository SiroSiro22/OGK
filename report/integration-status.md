# Trạng thái đợt tích hợp

Dự án chính: thư mục gốc Mạng máy tính, nhánh siro-feature-1. Không dùng bản MMT làm đầu vào đợt này.

## Đã triển khai và kiểm thử tự động

- Font hệ thống thống nhất, login parent/child, CSRF, khóa đăng nhập, đổi mật khẩu và thu hồi phiên.
- Lịch 7×48, quota weekday/weekend UTC+7, active-time, idle/desktop lock sensor, cảnh báo 10/5/1, grace 60 giây.
- Counter/grace qua restart; rollback không reset quota; diagnostic queue/audit chống trùng theo event receipt.
- Policy version/HMAC/cache 72 giờ, cache sai hoặc boot khác fail-open; network thread tách khỏi tick counter.
- LockWorkStation chỉ opt-in và UI heartbeat còn sống; kiểm thử bằng adapter giả, không thử khóa máy thật.
- Enrollment lab một lần/10 phút, token ngẫu nhiên thay token cũ, revoke; report 7 ngày/top 10 cùng nguồn parent/child.
- Đồng bộ idempotency, retention 90 ngày, child audit/activity, scripts ASCII tương thích Windows PowerShell 5.1.

48 tests đạt. F2 đã có rule SHA-256/allow ưu tiên, nhận diện qua rename, thông báo trước 5 giây và termination opt-in cho đúng user, protected-process/path và kiểm tra lại PID/hash. DNS proxy UDP/TCP loopback, allowlist/subdomain, SafeSearch CNAME và 200 fixture/6 nhóm đã có; test 50/20 mô phỏng và listener loopback với upstream giả. Chưa chạy termination hoặc DNS adapter/browser Windows thật. Không đồng nghĩa đồ án đã nghiệm thu toàn bộ.

## Còn thiếu theo tiêu chí gốc

| Nhóm | Còn thiếu |
|---|---|
| F1 | Đo Win+L/idle/sleep/1 giờ ±30 giây, schedule ≤5 giây, grace và cảnh báo trên máy thật. UI đang là cửa sổ Tkinter, chưa có tray icon đúng rubric. |
| F2 | Đo rule SHA-256/termination/protected-process và DNS/SafeSearch qua adapter/browser Windows lab; bộ 50/20 miền lab thực được duyệt; ghi giới hạn DoH/DoT/VPN. |
| F3 | Xóa hồ sơ/ACK cache đã có và test tự động; còn nghiệm thu online/offline trên Windows. Event type hiện là schema MVP, chưa phải exact 7-field schema gốc; export còn thiếu. |
| F4 | Access 15 phút/refresh 30 ngày, rotation định kỳ, lệnh khẩn/WSS; mô hình nhiều gia đình; policy/cache được bảo vệ khỏi sửa cục bộ bằng ACL/DPAPI. |
| F5 | TLS/pinning, AES-GCM/DPAPI, phục hồi mật khẩu/PIN, CSRF pre-login token riêng và kiểm thử bảo mật trên LAN. |

Cache policy được xác minh bằng HMAC dùng device token. Token/cache hiện là lab SQLite, không có bảo vệ production. Thu hồi khi Agent offline không tức thời; cache còn hiệu lực tới timeout. Grace dùng thời gian tin cậy dựa monotonic khi đang chạy; reboot offline fail-open. Mẫu report chưa gửi có thể mất tới một kỳ poll khi crash, nhưng quota cục bộ đã lưu mỗi tick.

## Nghiệm thu thủ công cần thực hiện

Cập nhật đợt xóa dữ liệu: 57 tests đạt. Đã thêm receipt xóa tối thiểu, ACK qua restart/mất phản hồi, ngừng ghi/enforcement sau xóa, seed marker và tạo hồ sơ mới. Xem `data-deletion.md`.

Chạy server + cửa sổ Agent trên Windows lab; kiểm tra font ở desktop/mobile; parent tạo mã, ghép Agent, đổi policy, kiểm report chung, ngắt/reconnect, revoke; đo quota/grace/schedule/idle/lock và restart. Lưu bằng chứng đã loại token/mã ghép; chỉ đánh dấu hoàn tất các tiêu chí sau khi đo đạt. Không có bằng chứng thiết bị từ đợt sửa code này.
