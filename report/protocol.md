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

Event chỉ có `event_type`, `subject`, `duration_sec`, `occurred_at`. Với `app_usage`, `subject` là process name đã chuẩn hóa, không phải tiêu đề cửa sổ.

