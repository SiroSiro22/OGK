# Bước đầu trên máy Windows lab riêng

Chỉ chạy trên máy lab được phép. Bước này cài thư viện và đọc môi trường; chưa cài Service, chưa khóa máy, chưa đóng ứng dụng và chưa đổi DNS/firewall. Dùng hồ sơ/tài khoản mẫu, không chuyển dữ liệu trẻ thật sang lab.

## Chuyển mã nguồn

Chép ZIP `OGK-lab-*.zip` cùng file `.zip.sha256` do Codex cung cấp sang máy lab. Đối chiếu SHA-256 bằng `Get-FileHash -Algorithm SHA256` với giá trị được gửi qua kênh tin cậy. Giải nén vào thư mục mới, ví dụ `C:\OGK-Lab`; không giải nén đè bản đang chứa DB/khóa.

Gói được xuất từ Git commit đã ghi, chỉ gồm Agent/server/scripts/shared/report/tests và tài liệu cần chạy. Không chứa `.local`, `.venv`, DB, cache hoặc khóa DPAPI của máy nguồn. Tài khoản demo mặc định được tạo mới khi server lab chạy lần đầu. File `LAB_BUILD.json` giữ commit và SHA-256 từng file nguồn; không phải chữ ký nhà phát hành. Kiểm tra hash ZIP trước khi chạy code; kiểm tra manifest chỉ xác nhận file nguồn khớp gói, không thay xác minh nguồn tải.

Nếu dùng Git trên máy lab, có thể clone repo và checkout nhánh `siro-feature-1` thay vì ZIP. Không sao chép `.local`, `ogk.db` hoặc sidecar khóa từ máy đang làm việc.

## Chạy kiểm tra ban đầu

Cài Python **3.11 x64** kèm pip trên máy lab nếu chưa có. Mở PowerShell thông thường, không cần Run as administrator cho bước này:

~~~powershell
cd C:\OGK-Lab
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
.\.venv\Scripts\python.exe -m server.app.lab_package verify
powershell -ExecutionPolicy Bypass -File .\scripts\prepare-acceptance.ps1
~~~

Lệnh `verify` dành cho bản ZIP; bản Git không có LAB_BUILD.json thì bỏ bước đó và kiểm tra `git rev-parse HEAD`. Cài thư viện cần Internet tới registry được cấu hình trong pip.ini. Setup tìm Python ở thư mục user, Program Files và PATH; không chấp nhận bản 32-bit.

Gửi lại kết quả `verify` và nội dung `preflight.json` (đã có phiên bản Windows, kiến trúc, quyền phiên hiện tại, RAM và Service/ACL). File preflight nằm trong thư mục `.local\acceptance\<thời điểm>` mà script in ra. Chỉ gửi kết quả môi trường; không gửi DB, file `.local` khác, token, mật khẩu/PIN, mã ghép hoặc khóa.

## Sau khi kiểm tra môi trường đạt

Mở server loopback trên máy lab bằng `run-server.ps1`; tạo hồ sơ lab riêng và ghép Agent foreground ở preview trước. Sau đó làm lần lượt D1, D2, D3 trong demo-defense.md. Chỉ chuyển sang cài Service trong windows-service.md khi đã xác định tài khoản Windows lab tiêu chuẩn và có tray hiển thị. Bật khóa/ứng dụng/DNS từng phần sau khi lưu công việc. Không chạy foreground và Service cùng lúc.

Kiểm tra hai máy/LAN TLS là lượt riêng sau khi đã kiểm tra loopback. Cần xác định IP server, chứng thư/CA/pin và cấu hình firewall lab; không đổi máy làm việc thành server công khai trong bước đầu.

Mọi ca trong acceptance.json vẫn NOT_RUN cho tới khi có quan sát, số đo và bằng chứng thực. Gói ZIP và việc cài thư viện không phải kết quả nghiệm thu Windows.
