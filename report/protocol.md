# Giao thức Agent–Server

Agent gửi hai header cho mọi API thiết bị:

```text
X-Device-ID: demo-device-001
X-Device-Token: demo-device-token
```

Server chỉ lưu SHA-256 của token trong MVP lab. Production phải dùng enrollment một lần, token ngẫu nhiên mạnh, luân chuyển token và HTTPS.

| Phương thức | Đường dẫn | Mục đích |
|---|---|---|
| GET | `/api/agent/policy` | Nhận policy và thời gian còn lại |
| POST | `/api/agent/heartbeat` | Báo thiết bị online |
| POST | `/api/agent/events` | Gửi sự kiện tối thiểu |

Event có `event_type`, `subject`, `duration_sec`, `occurred_at` và `idempotency_key` vận chuyển. Receipt lưu riêng, retry cùng key/nội dung trả duplicate; nội dung khác trả 409. Với `app_usage`, `subject` là process name, không phải tiêu đề cửa sổ.

Policy trả version, updated_by, device_id, quota, slots, used_seconds_today, issued_at, valid_until và signature HMAC-SHA256 trên JSON canonical (sort_keys/separators). Khóa HMAC là token ngẫu nhiên hiện tại của thiết bị; lab không cung cấp bảo mật đường truyền thay TLS. Agent từ chối chữ ký sai, version cũ và cache quá 72 giờ; reboot khi offline fail-open.

Parent POST `/api/devices/{device_id}/pair-code` có session/CSRF: mã 8 ký tự, 10 phút, hash server; tạo mã mới vô hiệu mã cũ cùng thiết bị. Agent POST `/api/agent/enroll` với `{code}` nhận device_id/token một lần và làm token cũ mất hiệu lực. Parent POST `/api/devices/{device_id}/revoke` thu hồi. Chưa có access/refresh token với TTL/rotation định kỳ hoặc TLS pinning.

GET `/api/children/{child_id}/report` trả báo cáo 7 ngày UTC+7/top 10 app. Parent và child đúng hồ sơ đọc cùng response; child khác hồ sơ trả 403.

