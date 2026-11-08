# OGK — Người Bạn Đồng Hành

MVP đồ án môn Mạng máy tính: ứng dụng minh bạch hỗ trợ phụ huynh và trẻ quản lý thời gian sử dụng máy tính Windows. Sản phẩm ưu tiên đối thoại, giải thích được và tối thiểu dữ liệu; đây không phải phần mềm theo dõi lén.

## Chức năng đã có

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

