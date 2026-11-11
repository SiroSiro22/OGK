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

Mặc định Agent chỉ cảnh báo. Khóa Windows, đóng ứng dụng theo hash và DNS proxy có cờ opt-in riêng. Agent không tự sửa DNS adapter. Giao diện Agent phải đang hoạt động mới áp hạn chế.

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

Bộ test hiện có 57 trường hợp đạt, gồm xóa server/cache và ACK qua restart/mất phản hồi, DNS/SafeSearch UDP/TCP, SHA-256 app policy, policy HMAC/version/cache/hết hạn, grace/rollback/restart, pairing/revoke, báo cáo chung, active-time, đồng bộ offline, retention và phân quyền. Khi nâng cấp, khởi động lại cả server và Agent; DB được thêm cột/bảng và cache cũ được nâng cấp.

F1 có grace 60 giây, counter/grace lưu SQLite qua restart, đồng hồ monotonic và phát hiện rollback không cấp lại quota. Policy có version/HMAC gắn với token thiết bị. Cache đã xác minh dùng tối đa 72 giờ trong cùng phiên boot Windows; cache hết hạn/sai chữ ký hoặc reboot offline thì fail-open. Policy poll mặc định 15 giây; network chạy riêng để bộ đếm không đợi mạng. Khóa chỉ bật bằng lệnh dưới và chỉ khi UI còn heartbeat trong 5 giây. Chưa nghiệm thu khóa/độ chính xác trên Windows thật.

Mẫu active-time chưa gửi có thể mất tối đa khoảng một kỳ poll khi crash, dù tổng quota cục bộ được lưu mỗi tick. Lệnh `run-agent-once.ps1` chỉ đồng bộ. Lịch 7×48 có ưu tiên cao hơn khung giờ chung; dùng nút **Áp giờ từ/đến cho cả tuần** trước khi chỉnh từng ô. Ngày quota và báo cáo chung dùng UTC+7.

## DNS/SafeSearch lab (F2)

Cài dependency mới rồi khởi động lại server/Agent:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
```

Dashboard có SafeSearch và sáu nhóm miền. Thứ tự: allowlist vĩnh viễn/miền an toàn → luật chặn tường minh → nhóm miền → unclassified. Luật áp cho miền và subdomain đúng ranh giới (`school.example` không khớp `fakeschool.example`). Miền allowlist trường học phải do nhóm lab cấu hình. Cache hết hạn hoặc UI mất heartbeat thì proxy bỏ hạn chế và chuyển tiếp.

Proxy mặc định tắt. Muốn thử trên máy/VM lab được phép, chỉ định địa chỉ IPv4 DNS upstream của lab; không dùng `127.0.0.1` làm upstream vì gây vòng lặp:

```powershell
# Thay 192.0.2.53 bằng DNS upstream thật được nhóm lab cho phép.
powershell -ExecutionPolicy Bypass -File .\scripts\run-agent.ps1 -EnableDnsProxy -DnsUpstream 192.0.2.53
```

Ví dụ `192.0.2.53` là địa chỉ tài liệu, không phải resolver dùng được. Proxy nghe UDP/TCP `127.0.0.1:53`; có thể đổi cổng bằng `-DnsPort 1053` cho công cụ test hỗ trợ cổng tùy chọn. Code không tự đổi DNS adapter hoặc firewall. Trước khi operator đổi adapter trong VM lab, ghi cấu hình cũ, giữ cửa sổ Agent mở; hoàn nguyên DNS trước khi đóng Agent, nếu không adapter còn trỏ proxy đã dừng sẽ mất phân giải tên.

SafeSearch hiện ánh xạ `www.google.com` tới `forcesafesearch.google.com`; `www.youtube.com`, `m.youtube.com`, `youtubei.googleapis.com`, `youtube.googleapis.com` tới `restrictmoderate.youtube.com`. Chưa bao phủ mọi miền Google theo quốc gia, trình duyệt DoH/DoT/VPN hoặc DNSSEC client validation. Không tuyên bố lọc được truy vấn không đi qua proxy. Tham chiếu [Google SafeSearch](https://support.google.com/websearch/answer/186669) và [YouTube DNS restrictions](https://knowledge.workspace.google.com/admin/youtube/control-youtube-content-available-to-users).

48 tests đạt: có UDP/TCP loopback với upstream giả, 50/20 miền tổng hợp, SafeSearch CNAME, fail-open, timeout, allowlist và báo cáo DNS. 200 dòng `.example` là fixture, không phải bộ phân loại website thật. Vẫn cần kiểm tra browser/adapter/hoàn nguyên trên Windows lab.

## Luật ứng dụng SHA-256 (F2)

Dashboard có mục **Luật ứng dụng theo SHA-256**: nhập tên dễ hiểu, hash 64 ký tự, chọn Cho phép/Hạn chế và nêu lý do. Lấy hash của executable lab vô hại bằng PowerShell:

```powershell
Get-FileHash -LiteralPath 'C:\Lab\sample.exe' -Algorithm SHA256
```

Agent so sánh nội dung file, không phụ thuộc tên; allow cùng hash thắng block. Chỉ khảo sát tiến trình thuộc đúng tài khoản Windows đã cấu hình. Đường dẫn chỉ dùng cục bộ để tính hash/kiểm tra an toàn, không gửi lên server. Tiến trình Windows thiết yếu, file dưới Windows và chính Agent được bảo vệ. Danh sách tên cũ vẫn chỉ cảnh báo; đóng thực tế đòi hỏi rule SHA-256.

Preview trên tài khoản lab (thay `LAB\child` bằng username thực lấy từ `whoami`):

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run-agent.ps1 -ChildWindowsUser 'LAB\child'
```

Chỉ để nghiệm thu trên tài khoản lab được phép, bật thêm `-EnableApplicationEnforcement`. Agent hiển thị lý do/người đặt trước 5 giây; policy đổi sang allow/hết hiệu lực, tiến trình biến mất hoặc UI mất heartbeat thì hủy pha chờ. Trước khi terminate sẽ kiểm tra lại PID/create_time, owner, path và hash. Test tự động dùng adapter giả, không đóng ứng dụng thật. Nghiệm thu Windows/F2 thực vẫn pending; DNS/SafeSearch chưa có.

39 tests đạt, bổ sung đổi tên file giữ hash, allow thắng block, preview, delay 5 giây, hủy khi policy/UI mất, protected-process và event không chứa path. Thay đổi rule cần khởi động lại server/Agent sau nâng cấp lần đầu để thêm cột DB.

## Ghép thiết bị và báo cáo

Dashboard có nút **Đồng ý và tạo mã ghép**. Mã gồm 8 ký tự, hết hạn sau 10 phút, dùng một lần. Sau khi tạo, đóng Agent rồi chạy từ thư mục gốc:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\pair-agent.ps1 -Code ABCD2345
powershell -ExecutionPolicy Bypass -File .\scripts\run-agent.ps1
```

Thay `ABCD2345` bằng mã đang hiển thị. Token ngẫu nhiên mới thay token cũ, server chỉ lưu hash. Credential lab lưu trong cache SQLite của Agent; chưa được DPAPI/mã hóa. Nút **Thu hồi thiết bị** từ chối token đó cho mọi API Agent. Agent offline có thể còn dùng policy cache đến hết thời hạn, chưa có kênh thu hồi tức thời khi offline.

Phụ huynh và trẻ có cùng bảng báo cáo 7 ngày/top 10 ứng dụng ở cuối trang. Font toàn giao diện dùng Segoe UI/Noto Sans/Arial cài sẵn, không cần webfont.

Chỉ khi kiểm thử trên máy Windows lab được phép, bật khóa thật:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run-agent.ps1 -EnableWindowsEnforcement
```

Chạy lại không có cờ để trở về preview. Console/one-shot không có UI heartbeat nên không khóa. Giải thích lý do/người đặt được gửi tới UI ít nhất hai giây trước khi thử khóa; khi khóa thành công không lặp cho đến khi điều kiện hạn chế được gỡ.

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

Production không được dùng token demo. Enrollment lab/thu hồi đã có; vẫn cần HTTPS, rotation định kỳ, DPAPI và nhiều gia đình có ownership tách biệt.

## Giới hạn và phạm vi an toàn

Phụ huynh có thể xóa hồ sơ ở mục **Xóa hồ sơ và dữ liệu** cuối trang, nhập mã hồ sơ để xác nhận. Server xóa ngay; Agent nhận lệnh xóa cache khi reconnect. Dashboard hiển thị chờ/đã xác nhận; không tự tạo lại demo sau restart. Có form tạo hồ sơ mới và ghép lại Agent. Xem [hướng dẫn xóa và nghiệm thu](report/data-deletion.md).

- Không dùng với trẻ hoặc thiết bị của người khác khi chưa có đồng thuận.
- Không thu URL đầy đủ, tiêu đề cửa sổ, nội dung gõ phím, tin nhắn, tài liệu hoặc ảnh màn hình.
- Chưa có TLS, đăng nhập production, Windows Service và credential rotation định kỳ. Xóa cache cần Agent mới reconnect; DNS proxy chỉ ở mức lab, không chống DoH/DoT/VPN.
- Bản lab chỉ chạy trên loopback; không dùng như hệ thống thực tế.
- File `shared/domain_categories.csv` chỉ chứa hostname `.example` giả lập.

Xem thêm `report/architecture.md`, `report/protocol.md`, `report/test-plan.md` và `PRIVACY.md`.

