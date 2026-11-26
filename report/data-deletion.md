# Xóa hồ sơ và xác nhận cache

## Cách dùng

1. Đăng nhập parent, mở **Xóa hồ sơ và dữ liệu**, nhập đúng mã hồ sơ rồi chọn xóa. Đây là thao tác thật, không có undo; dùng hồ sơ lab được phép xóa.
2. Server xóa child/device/policy, usage/receipts, requests/audit liên quan, tài khoản/PIN/phiên trẻ và mã ghép. Parent được giữ. Token thiết bị không còn dùng được cho policy/ingestion.
3. Xem **Trạng thái yêu cầu xóa cache**. Offline hiện pending; chỉ chuyển confirmed sau ACK.
4. Agent mới kiểm tra lệnh có HMAC trước heartbeat/flush queue. Khi nhận: dừng thu thập/khóa/đóng app/DNS proxy, xóa queue, policy, quota/grace, credentials; lưu duy nhất marker đã xóa và receipt retry ACK tối thiểu. Sau ACK bỏ credential trong receipt, giữ marker ngăn ghi thêm dữ liệu.
5. Nếu ACK hoặc phản hồi bị mất, restart Agent vẫn retry idempotent. Nếu verifier của thiết bị đã bị mất trước nâng cấp, dashboard báo manual_cleanup_required. Không báo confirmed thay cho trường hợp đó.
6. Hồ sơ đã xóa không được seed lại sau restart. Form ở trang trống cho tạo hồ sơ mới; lấy mã ghép mới và chạy pair-agent. Nếu còn receipt ACK chưa gửi, hãy nối server để hoàn tất trước khi ghép lại.

Nếu DNS adapter đang trỏ proxy, operator phải hoàn nguyên DNS theo cấu hình trước lab khi xóa/dừng Agent. Code không tự sửa adapter. Cache SQLite dùng secure_delete/checkpoint/VACUUM, không cam kết tẩy SSD hay backups.

## API

| API | Xác thực / hành vi |
|---|---|
| POST /api/children | Parent + CSRF, tên/tuổi/PIN; device ID ngẫu nhiên chưa có token hoạt động |
| DELETE /api/children/{id} | Parent + CSRF + X-Confirm-Delete khớp ID; xóa server ngay |
| GET /api/deletions | Parent; tối đa 100 trạng thái gần nhất, không lộ verifier |
| GET /api/agent/deletion | Cleanup token riêng của thiết bị enrollment; legacy loopback dùng verifier cũ; response có HMAC |
| POST /api/agent/deletion/{id}/ack | Token chỉ khớp đúng device/receipt; gọi lại an toàn |

Receipt pending giữ tới xác nhận; receipt completed dọn sau 90 ngày. Không giữ tên, tuổi, PIN hoặc lịch sử hoạt động trong receipt. SQLite foreign_keys được bật để từ chối event đến muộn tạo orphan sau xóa.

## Kiểm thử

130 tests toàn bộ đạt ngày 26/11/2026. Bao gồm xóa mọi nhóm dữ liệu, thu hồi truy cập, ACK idempotent, CSRF/xác nhận/child/wrong token bị từ chối; mất phản hồi ACK/restart giữ retry tối thiểu; cache không nhận event ghi muộn; không tự seed lại; tạo hồ sơ mới; revoke rồi xóa vẫn nhận cleanup; ghép lại cùng device giữ usage chưa gửi/quota; foreign key chặn event orphan. Đã kiểm tra cleanup token giữ quyền xóa qua access/refresh rotation nhưng không đọc được policy. Xóa hồ sơ cũng xóa refresh credential, command và diagnostic receipt liên quan.

Cache/state/credential hiện được mã hóa AES-GCM, khóa DPAPI current-user. Receipt sau xóa chỉ giữ cleanup credential để retry ACK, bỏ sau khi xác nhận; không giữ access/refresh/policy key mới. Bảo toàn DB và sidecar khóa trước nâng cấp; xem README và PRIVACY.

Chưa chạy xóa trên máy Windows lab thật hoặc DNS adapter thật trong đợt sửa code. Cần demo online/offline với server + Agent mới, kiểm tra file cache và trạng thái confirmed bằng dữ liệu lab.
