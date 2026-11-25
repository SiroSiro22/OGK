# Trạng thái tích hợp — 25/11/2026

Bản chính: thư mục gốc Mạng máy tính, nhánh siro-feature-1. Không mở rộng các bản trong MMT. Đây là bản lab có các luồng tích hợp; chưa có đủ bằng chứng nghiệm thu toàn bộ rubric.

| Nhóm | Đã triển khai | Còn cần nghiệm thu/triển khai |
|---|---|---|
| NT1–NT6 | UI minh bạch, tray icon, dữ liệu tối thiểu, lý do/người đặt, yêu cầu hai chiều, báo cáo/audit chung | Kiểm tra tray và thông báo trong phiên Windows thực; đánh giá khả dụng với người dùng lab |
| F1 | Active-time, idle/desktop sensor, lịch 7×48 UTC+7, quota, cảnh báo, grace/restart, rollback, signed policy/offline, LockWorkStation opt-in | Win+L/idle/sleep; đo ±30 giây/giờ, khóa ngoài lịch ≤5 giây, policy ≤60 giây và cảnh báo/grace trên máy thật |
| F2 | Rule SHA-256, allow ưu tiên, delay/protected-process, DNS UDP/TCP, SafeSearch, fixture 200 miền, test 50/20 tổng hợp | Ứng dụng và adapter/browser Windows thật, bộ miền lab được duyệt; proxy không chống DoH/DoT/VPN |
| F3 | Event v2 đúng bảy trường, receipt chống trùng, báo cáo/export tổng hợp JSON, retention 90 ngày, xóa server/cache và ACK | Kiểm tra online/offline qua restart thực, retention dài hạn, backup/snapshot ngoài phạm vi xóa logic |
| F4 | Enrollment một lần, access 15 phút/refresh 30 ngày và rotation, revoke, nhiều trẻ/thiết bị trong một gia đình, WSS lock/unlock/+15 có HMAC/idempotency/ACK | Windows Service/SYSTEM, IPC ACL, chống sửa bởi cùng Windows user; nhiều gia đình có ownership riêng chưa có |
| F5 | TLS/hostname/CA/pinning, AES-GCM + DPAPI, session/CSRF pre-login/throttle, admin giới hạn, đổi/khôi phục mật khẩu/PIN | Triển khai trust/firewall và kiểm thử bảo mật LAN; DPAPI current-user không bảo vệ khỏi chương trình chạy cùng tài khoản |

## Bằng chứng đã có

- 84 test pytest đạt trên Python 3.11/Windows. Có một cảnh báo deprecation TestClient/httpx.
- Adapter giả cho khóa/đóng tiến trình; không thực thi những thao tác này trên máy hiện tại.
- TLS và WSS có listener thật trên loopback trong test, CA/pin sai không gửi credential.
- AES-GCM kiểm tra nonce/AAD/tamper, cache cũ và DPAPI roundtrip; server kiểm tra ciphertext và từ chối sửa.
- Test credential rotation/replay, cleanup token ít quyền qua rotation, phân quyền parent/child/admin, CSRF và xóa.
- Browser QA với DB tạm: đăng nhập, dashboard, lưu ma trận 336 ô, báo cáo; trang trẻ 390px không tràn ngang toàn trang, tiếng Việt đọc được, không thấy console error.
- pip-audit requirements ngày 25/11/2026: 0 package có lỗ hổng đã biết tại thời điểm kiểm tra.

## Giới hạn triển khai

Server mặc định loopback, preview mặc định. LAN là opt-in, cần TLS và đổi mật khẩu mặc định parent/admin; thiết bị LAN phải enrollment. Không tự cài trust root, đổi DNS adapter hoặc firewall.

Cache đã xác minh dùng tối đa 72 giờ trong cùng boot; hết hạn/sai chữ ký/reboot offline fail-open. Offline không thu hồi tức thời. Đổi khóa DPAPI/tài khoản/máy có thể làm mất khả năng giải mã; cần giữ DB cùng khóa. Dữ liệu metadata và hash verifier không được mã hóa toàn file.

Endpoint sự kiện cũ còn để tương thích lab; Agent mới dùng v2 và diagnostics riêng. Unlock chỉ gỡ cờ khóa thủ công, không đăng nhập Windows hoặc bỏ qua luật. Lệnh hết hạn hai phút; grant cộng một lần ở server ngay khi tạo.

Các phép đo chưa chạy ghi **Chưa đo**, không ghi Đạt. Dùng [test-plan.md](test-plan.md) để lưu bằng chứng trước khi kết luận hoàn tất đồ án.
