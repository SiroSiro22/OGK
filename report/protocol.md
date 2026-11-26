# Giao thức Agent–Server

## Transport và xác thực

HTTP/ws chỉ trên loopback; LAN phải HTTPS/WSS. Agent xác minh CA/hostname và pin SHA-256 trước khi gửi credential, không theo redirect. API thiết bị dùng X-Device-ID và X-Device-Token. WebSocket gửi JSON credential sau TLS/pin; server kiểm tra lại token/thu hồi trong vòng gửi.

Parent tạo mã tại POST /api/devices/{id}/pair-code (session/CSRF): tám ký tự, một lần, 10 phút. POST /api/agent/enroll nhận code/fingerprint cài đặt ngẫu nhiên (không phải hardware ID) trả device_id, device_token, refresh_token, policy_key, cleanup_token và expires_in=900. Hash token lưu server; mã cũ của thiết bị mất hiệu lực khi tạo mã mới.

POST /api/agent/token/refresh nhận device_id/refresh_token: access 15 phút, refresh 30 ngày; xoay refresh mỗi lần dùng. Replay bị từ chối. Agent mã hóa credential mới; mất phản hồi xoay có thể phải enrollment lại. Policy key riêng ổn định qua rotation; cleanup token không xoay và chỉ dùng xóa/ACK. Token demo cũ chỉ loopback.

| Phương thức | Endpoint | Nội dung |
|---|---|---|
| GET | /api/agent/policy | Policy theo device token |
| POST | /api/agent/heartbeat | Trạng thái và phiên bản |
| POST | /api/agent/events/v2 | Envelope idempotency + event bảy trường |
| POST | /api/agent/events/batch | Tối đa 50 envelope, atomic/ACK keys |
| POST | /api/agent/diagnostics | agent_started/preview_notice/clock_rollback |
| WS/WSS | /api/agent/commands/ws | Command HMAC, TTL hai phút |
| POST | /api/agent/commands/{id}/ack | applied/preview/failed, chống trùng |
| GET/POST | /api/agent/deletion… | Giao lệnh xóa và ACK bằng cleanup token |

## Policy

Payload gồm version, updated_by, device_id, quota, slots, used_seconds_today, issued_at, valid_until và signature. HMAC-SHA256 trên JSON canonical sort_keys/separators, bỏ signature. Thiết bị enrollment dùng policy_key; legacy loopback dùng device token.

Agent từ chối chữ ký sai/version cũ/cache quá 72 giờ. Cache chỉ dùng trong cùng boot, reboot offline fail-open. Policy poll 15 giây, heartbeat 60 giây gửi used_seconds_today/policy_version và trả policy_version/pending_commands; tick counter tách network. Thu hồi không tức thời nếu Agent offline.

## Sự kiện

POST /api/agent/events/v2 nhận:

~~~json
{
  "idempotency_key": "random_event_key_0001",
  "event": {
    "ts": "2026-11-25T08:00:00+07:00",
    "device_id": "device-id",
    "child_id": 1,
    "type": "app_stop",
    "subject": "sample.exe",
    "duration_sec": 15,
    "policy_id": 1
  }
}
~~~

Event đúng bảy trường, không chấp nhận trường thừa; timestamp phải có timezone. Chỉ app_stop có duration khác không. Subject không path/URL/nội dung; DNS hai nhãn. Schema tại shared/schemas/event.schema.json. Server xác minh liên kết device/child/policy và lưu app_stop thành span app_usage nội bộ.

Retry cùng key/nội dung trả duplicate, khác nội dung trả 409. Batch là một transaction, xung đột rollback cả lô; ACK trả accepted_keys, Agent chỉ xóa các key được ACK. Agent queue trước khi gửi, xóa sau ACK. Endpoint /api/agent/events cũ còn để tương thích, Agent mới dùng v2. Diagnostic receipt/audit riêng không làm thay đổi schema.

IPC Service/tray không dùng device token: token loopback riêng, sequence tăng, body tối đa 2 KB và không chấp nhận Origin. Trẻ không có API sửa policy/config. Service giữ cache SYSTEM, tray gửi active flag/tên executable và nhận lý do/action khóa, ACK theo ID; mất UI thì worker dừng. Chi tiết windows-service.md.

## Lệnh và báo cáo

Yêu cầu của trẻ: POST /api/children/{id}/requests nhận kind/subject/target_type/reason/requested_minutes và client_request_id tùy chọn. GET cùng path trả items/pending_count/total_count/policy/audits theo scope hồ sơ; limit tối đa 50, offset và request_status dùng cho phân trang/lọc. Parent POST /api/requests/{id}/decision với approved/denied, response và application_sha256 tùy chọn. Duyệt thay luật/grant và trạng thái trong một transaction, có receipt/fingerprint chống trùng. PUT policy nhận expected_version để từ chối form cũ bằng 409. Chi tiết request-workflow.md.

Parent POST /api/devices/{id}/commands với idempotency_key/kind/reason, kind lock/unlock/add_time. Cùng key khác nội dung trả 409. Add_time tăng 15 phút ngay ở server, một lần; Agent nhận lệnh để refresh policy. Command ký bằng policy key (legacy: token), hết hạn hai phút, ACK có applied/preview/failed. Unlock chỉ gỡ cờ manual lock, không bỏ qua quota/lịch hoặc đăng nhập Windows.

GET /api/children/{id}/report trả bảy ngày UTC+7/top ứng dụng/tên miền, parent và child đúng hồ sơ đọc cùng nguồn. GET /api/children/{id}/export là bản tổng hợp JSON cho parent. Không có multi-family ownership.

Xóa dùng cleanup token riêng: chỉ cho giao lệnh/ACK, không đọc policy. Xem data-deletion.md. Các dữ liệu nhạy cảm/cache được mã hóa AES-GCM và DPAPI current-user như PRIVACY.md.

