# OGK — Người Bạn Đồng Hành

MVP đồ án môn Mạng máy tính: ứng dụng minh bạch hỗ trợ phụ huynh và trẻ quản lý thời gian sử dụng máy tính Windows. Sản phẩm ưu tiên đối thoại, giải thích được và tối thiểu dữ liệu; đây không phải phần mềm theo dõi lén.

## Chức năng đã có

- Quota riêng ngày thường/cuối tuần; lịch 7×48 ô nửa giờ theo giờ Việt Nam UTC+7, chỉnh trên dashboard và đồng bộ Agent.
- Agent lấy mẫu active-time mỗi giây bằng monotonic, loại idle từ 300 giây, desktop khóa/không truy cập được và gián đoạn trên 10 giây; cảnh báo 10/5/1 phút một lần mỗi ngày/phiên chạy.

- Đồng bộ offline chống trùng: ghi queue trước khi gửi, giữ mã qua restart, receipt server và từ chối nội dung xung đột.
- Retention 90 ngày khi khởi động/request đầu ngày UTC; trẻ xem hoạt động và lịch sử đổi luật cùng nguồn dữ liệu phụ huynh.

- Đăng nhập phụ huynh/trẻ, phiên 12 giờ, CSRF, giới hạn 5 lần sai/15 phút và đổi mật khẩu thu hồi phiên.

- Dashboard phụ huynh: tổng quan, biểu đồ 7 ngày, sửa quota/khung giờ, rule ứng dụng/tên miền, duyệt yêu cầu và xem audit.
- Giao diện của trẻ: thời gian còn lại, toàn bộ rule, dữ liệu Agent thu thập, xin thêm giờ và báo chặn nhầm.
- FastAPI + SQLAlchemy + SQLite; HTML bằng Jinja2, JavaScript thuần.
- API Agent có device ID/token, heartbeat, lấy policy và gửi sự kiện.
- Agent Windows foreground: chỉ lấy process name của cửa sổ foreground, cache offline bằng SQLite và đồng bộ lại khi server hoạt động.
- Bộ test tự động cho các luồng quan trọng.

MVP cố ý chỉ **cảnh báo** khi vi phạm chính sách; không đóng tiến trình, sửa DNS, khóa máy hay chạy ẩn. Đây là ranh giới an toàn để demo trên máy cá nhân.

## Yêu cầu

- Windows 10/11 x64.
- Python 3.11 trở lên có `pip`.
- Khoảng 500 MB ổ đĩa cho môi trường phát triển.
- Server chỉ bind `127.0.0.1`; không mở cổng ra LAN/Internet.

## Cài đặt lần đầu

Mở PowerShell tại thư mục dự án và chạy:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
```

Script tạo `.venv` và cài đúng phiên bản thư viện trong `requirements.txt`.

## Chạy demo

### 1. Khởi động server

Trong PowerShell thứ nhất:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run-server.ps1
```

Mở:

- Dashboard phụ huynh: <http://127.0.0.1:8000>
- Giao diện của trẻ: <http://127.0.0.1:8000/child-view/1>
- API docs: <http://127.0.0.1:8000/docs>
- Health check: <http://127.0.0.1:8000/health>

Lần chạy đầu server tạo `ogk.db` ở thư mục gốc và dữ liệu demo. Token demo chỉ hoạt động trên server loopback.

Trang đăng nhập: `http://127.0.0.1:8000/login`. Phụ huynh dùng `parent@ogk.local`, mật khẩu mặc định `Lab-Only-Change-Me-123`. Trẻ chọn vai trò Trẻ, hồ sơ `1`, PIN `246810`. Có thể đặt `OGK_ADMIN_PASSWORD` và `OGK_CHILD_PIN` trước lần tạo tài khoản đầu tiên; thay biến sau đó không đổi thông tin trong DB.

Đổi mật khẩu tại mục **Đổi mật khẩu phụ huynh** trên dashboard. Mật khẩu mới dài 10–128 ký tự; mọi phiên phụ huynh bị thu hồi sau khi đổi. Sau 5 lần đăng nhập sai trong 15 phút, tài khoản/IP tạm khóa 15 phút. Phiên ngẫu nhiên chỉ lưu hash trên server; cookie HttpOnly/SameSite=Lax, Secure khi dùng HTTPS. Trình duyệt tự gửi CSRF cho các API ghi; Agent vẫn dùng device token.

Bản này phục vụ một gia đình lab: phụ huynh quản lý các hồ sơ demo, trẻ chỉ xem/gửi yêu cầu cho hồ sơ của mình. Chưa có đăng ký nhiều gia đình, khôi phục mật khẩu hoặc giao diện cấp lại PIN. Giao diện đăng nhập dùng tài nguyên nội bộ, bố cục thích ứng màn hình nhỏ; kiểm tra trực quan trình duyệt vẫn cần thực hiện.

### 2. Chạy Agent công khai

Giữ server hoạt động. Trong PowerShell thứ hai:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run-agent.ps1
```

Một cửa sổ Agent hiện ra, giải thích dữ liệu đang thu thập và cung cấp nút mở cả hai giao diện. Đóng cửa sổ để dừng Agent.

Để kiểm tra đồng bộ một lần mà không mở UI:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run-agent-once.ps1
```

## Kịch bản demo đề xuất

1. Mở dashboard và ghi nhận thời gian còn lại.
2. Mở giao diện trẻ, gửi yêu cầu thêm 15 phút.
3. Quay lại dashboard, nhập phản hồi và duyệt.
4. Tải lại giao diện trẻ để thấy quota đã tăng.
5. Sửa danh sách ứng dụng giới hạn và lưu policy.
6. Chạy Agent; quan sát heartbeat, sự kiện mới và nhật ký audit.
7. Dừng server, chạy Agent để tạo cache offline; bật lại server để Agent gửi hàng đợi.

## Chạy kiểm thử

Bộ test hiện có 22 trường hợp đạt, gồm lịch tuần, quota cuối tuần, biên nửa giờ, active-time mô phỏng một giờ, cảnh báo, mất ACK/gửi lại, nâng cấp cache/DB cũ, timestamp UTC, retention tại biên 90 ngày và đăng nhập/phân quyền. Khi nâng cấp, khởi động lại cả server và Agent: API sự kiện hiện bắt buộc `idempotency_key`; Agent mới tự bổ sung mã cho cache cũ.

F1 hiện vẫn preview: chưa có ân hạn/khóa Windows thật, policy offline đã xác minh hoặc chống rollback qua restart. Mẫu active-time nằm trong RAM tới kỳ gửi (~15 giây), có thể mất phần chưa gửi khi crash; số liệu cần được đo trên Windows lab trước nghiệm thu. Lệnh `run-agent-once.ps1` chỉ đồng bộ, không tự cộng thời gian dùng máy. Khi sửa lịch, dùng nút **Áp giờ từ/đến cho cả tuần** để chuyển khung giờ chung thành ma trận; sau đó có thể sửa từng ô. Lịch tuần được lưu có ưu tiên cao hơn khung giờ chung. DB cũ được thêm cột, giữ dữ liệu hiện có.

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run-tests.ps1
```

## Cấu trúc thư mục

```text
server/app/          FastAPI, model, template và static assets
agent/ogk_agent/     Agent, API client và cache offline
agent/tray/          UI công khai bằng Tkinter
tests/               Kiểm thử tự động
report/              Kiến trúc, giao thức và kế hoạch kiểm thử
shared/              Dữ liệu tên miền giả lập an toàn
scripts/             Cài đặt, chạy server/agent/test
PRIVACY.md           Bản kê dữ liệu và chính sách MVP
```

## Cấu hình Agent

Các giá trị mặc định dùng cho demo:

```text
OGK_SERVER_URL=http://127.0.0.1:8000
OGK_DEVICE_ID=demo-device-001
OGK_DEVICE_TOKEN=demo-device-token
OGK_POLL_SECONDS=15
```

Production không được dùng token demo. Cần enrollment một lần, token ngẫu nhiên mạnh, HTTPS, luân chuyển credential và xác thực phụ huynh.

## Giới hạn và phạm vi an toàn

- Không dùng với trẻ hoặc thiết bị của người khác khi chưa có đồng thuận.
- Không thu URL đầy đủ, tiêu đề cửa sổ, nội dung gõ phím, tin nhắn, tài liệu hoặc ảnh màn hình.
- Chưa có TLS, đăng nhập production, DNS proxy, Windows Service, credential rotation và xóa cache offline từ xa.
- Bản lab chỉ chạy trên loopback; không dùng như hệ thống thực tế.
- File `shared/domain_categories.csv` chỉ chứa hostname `.example` giả lập.

Xem thêm `report/architecture.md`, `report/protocol.md`, `report/test-plan.md` và `PRIVACY.md`.

