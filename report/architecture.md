# Kiến trúc bản tích hợp lab

~~~text
Browser parent/child/admin
       | session + CSRF; HTTP loopback hoặc HTTPS LAN opt-in
       v
FastAPI / Jinja / API ---- SQLite server
       ^                   AES-GCM trường nhạy cảm
       |                   khóa DPAPI current-user
       | device token / HTTPS / WSS / HMAC
       v
Agent phiên người dùng --- SQLite queue/state mã hóa
       |
       +-- network worker: policy, heartbeat, event, refresh, xóa
       +-- command worker: WS/WSS + ACK chống trùng
       +-- tick monotonic: active-time, quota, grace, rollback
       +-- Tkinter + pystray: lý do/trạng thái, UI heartbeat
       +-- adapter Windows: idle/desktop, lock/app opt-in
       +-- DNS UDP/TCP loopback opt-in, upstream lab
~~~

## Trách nhiệm

Server giữ policy/report/audit/receipt, phiên và quyền, enrollment/rotation/revoke, command, retention, export và xóa. Một gia đình có nhiều hồ sơ và thiết bị; admin chỉ xem vận hành tổng hợp.

Agent giữ queue trước khi gửi, counter/grace qua restart, xác minh policy và cache; chỉ thực thi khi opt-in, policy còn hợp lệ và UI/tray sống. Các phép thử tự động dùng adapter giả. Không tự sửa DNS adapter hoặc firewall.

Policy key riêng cho thiết bị enrollment, không phụ thuộc access token xoay. AES-GCM bảo vệ cache/trường nhạy cảm; DPAPI bọc khóa theo Windows user. Metadata/hash vẫn rõ. Thiết bị dùng TLS CA/hostname/pin trước credential; LAN yêu cầu TLS/enrollment và đổi mật khẩu mặc định.

## Module

| Module | Vai trò |
|---|---|
| server/app/main.py | API/view, policy/report, event và profile |
| server/app/auth.py | Session, role, CSRF và throttle |
| server/app/totp.py | TOTP, seed mã hóa, drift/replay, throttle và thu hồi phiên |
| server/app/tasks.py | Nhiệm vụ/thưởng, chuyển trạng thái, transaction và cộng một lần |
| server/app/reports.py | Báo cáo 1/7/28/84 ngày, tuần UTC+7 và audit có phân trang |
| server/app/budgets.py | Snapshot nhóm tích lũy, merge bằng max và giới hạn theo thiết bị/ngày |
| Agent/ogk_agent/group_budgets.py | Counter nhóm foreground theo SHA-256, cache/restart/offline và tổng/own từ policy |
| server/app/profile_management.py | Đọc/sửa tên, tuổi hồ sơ và tên thiết bị; revision, ownership, audit nguyên tử |
| server/app/family.py, time_status.py | Trạng thái gia đình và snapshot đồng hồ read-only |
| server/app/templates/section-nav.html, device-picker.html, setup-guide.html | Điều hướng, chọn thiết bị và hướng dẫn bắt đầu |
| server/app/templates/family-settings.html, profile-editor.html | Các thẻ quản lý và form chỉnh sửa; dùng lại context từ base |
| server/app/static/workspace.js, workspace.css | Điều hướng theo vị trí, form revision/timeout và cảnh báo bản nháp |
| server/app/device_tokens.py | Access/refresh và policy key |
| server/app/commands.py | Lệnh/WS/ACK |
| server/app/storage_crypto.py | Mã hóa trường và migration |
| server/app/deletion.py, retention.py | Xóa/receipt và vòng đời dữ liệu |
| Agent/ogk_agent/main.py | API client, queue và vòng chạy |
| Agent/ogk_agent/time_runtime.py | Policy cache, thời gian và lock state |
| Agent/ogk_agent/transport.py, commands.py | TLS pinning và command consumer |
| Agent/ogk_agent/cache_crypto.py | AES-GCM/DPAPI |
| Agent/tray/main.py | UI thread, message queue và tray |
| Agent/ogk_agent/windows_service.py | SCM host, cache SYSTEM và lifecycle fail-stop |
| Agent/ogk_agent/service_bridge.py, service_ui.py | IPC giới hạn/token, session probe và khóa trong user session |

## Giới hạn

Đã có chế độ Windows Service SYSTEM và tray tách phiên qua HTTP loopback/token. Installer đặt code/runtime tại Program Files, config/cache SYSTEM tại ProgramData, ACL chỉ SYSTEM/Administrators ghi; UI token read-only cho user lab. Khóa gọi từ tray và chỉ nhận thành công sau ACK đúng action ID. Worker bắt đầu khi tray sống và dừng khi mất UI. Xem windows-service.md; SCM/effective access/recovery vẫn chưa nghiệm thu thật. Chế độ foreground vẫn dùng current-user; IPC chưa chứng minh chống giả lập sensor bởi chính user.

Offline không thu hồi tức thời; cache tối đa 72 giờ trong cùng boot, hết hạn/reboot offline fail-open. Queue có retention 90 ngày theo ngày tạo. DNS không chống DoH/DoT/VPN. Quyền file triển khai, trust/firewall và nghiệm thu Windows/LAN thật còn cần kiểm chứng; xem integration-status.md và test-plan.md.

