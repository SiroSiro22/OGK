# Windows Service và tray tách quyền — lab

Chế độ foreground vẫn chạy như README. Chế độ Service là lựa chọn riêng cho VM/máy Windows lab được phép, dùng tài khoản trẻ không thuộc Administrators. Không chạy hai chế độ cùng lúc.

Đã kiểm thử IPC/lifecycle với worker giả, mất kết nối qua listener loopback thật, cú pháp PowerShell 5.1 và runtime tách biệt. Đã thử native lock/app/DNS ở foreground theo biên bản host-acceptance-2026-11-26.md; **SCM dưới SYSTEM, tray trong phiên tài khoản lab và ACL/effective access vẫn chưa nghiệm thu**.

## Kiến trúc và quyền

- SCM service có tên công khai OGKLabAgent, chạy LocalSystem; không tương tác desktop trong Session 0.
- Code và Python runtime riêng ở Program Files/OGKLab: SYSTEM/Administrators ghi; Users chỉ đọc/chạy. Không trỏ Service vào code hoặc Python mà trẻ sửa được trong workspace/user profile.
- ProgramData/OGKLab giữ service.json, chứng thư công khai và cache: chỉ SYSTEM/Administrators ghi/đọc. Cache có khóa AES-GCM được DPAPI tạo dưới SYSTEM, tách với cache foreground.
- ProgramData/OGKLab/ui/client.json chỉ chứa URL, cổng và token IPC; tài khoản trẻ được chọn chỉ đọc. Token này không có quyền truy cập API server, policy key hoặc cache.
- IPC HTTP chỉ 127.0.0.1, token ngẫu nhiên 48 byte, từ chối Origin, gói trên 2 KB, trường thừa, đường dẫn/nội dung thay tên app và sequence gửi lại. Sequence dùng monotonic để không bị lùi đồng hồ; action khóa hết hạn sau 1,5 giây, UI không thực thi action cũ sau treo/resume. Chỉ có sample trạng thái/metadata và ACK khóa; không có shell, sửa config hay endpoint unlock từ UI.
- Chỉ tạo/chạy worker Agent sau khi tray gửi trạng thái đang hiển thị. Mất heartbeat bốn giây hoặc UI báo đóng thì dừng worker, DNS proxy và Service; không tiếp tục thu thập ẩn. Trước kết nối đầu tiên, control host chỉ chờ IPC, không thu thập.
- LockWorkStation được gọi ở tiến trình tray trong phiên người dùng. Service gửi action ID và chờ ACK đúng ID; không coi gửi yêu cầu là đã khóa. Cần opt-in enforcement, policy hợp lệ và tray còn sống.
- Recovery SCM thử khởi động lại tối đa hai lần sau lỗi, cách 60 giây; việc dừng bình thường do mất UI không tự khởi động thu thập.

Token IPC cho phép tài khoản trẻ gửi metadata của phiên. Nó không chứng minh người dùng không thể giả lập sensor trong chính tài khoản đó. Cần đánh giá thêm khi triển khai ngoài lab; không tuyên bố chống mọi can thiệp cục bộ.

## Chuẩn bị

### Khi chưa có tài khoản Windows lab tiêu chuẩn

Đây là tài khoản đăng nhập Windows, khác tài khoản phụ huynh/trẻ trên web. Người vận hành tự tạo và nhập mật khẩu ngay tại máy; không gửi mật khẩu qua chat. Dùng tên mới `OGKLab`, chỉ thêm vào nhóm Users. Mở PowerShell **Run as administrator** và chạy khối sau nếu muốn chuẩn bị lượt nghiệm thu Service:

~~~powershell
& {
    $ErrorActionPreference='Stop'
    if (Get-LocalUser -Name 'OGKLab' -ErrorAction SilentlyContinue) { throw 'OGKLab already exists. Review it before using; no existing account was changed.' }
    $labPassword=Read-Host 'Password for the new Windows lab account (12+ characters)' -AsSecureString
    try {
        if ($labPassword.Length -lt 12) { throw 'Use at least 12 characters.' }
        $labUser=New-LocalUser -Name 'OGKLab' -Password $labPassword -Description 'OGK dedicated local lab account' -ErrorAction Stop
        Add-LocalGroupMember -SID 'S-1-5-32-545' -Member $labUser -ErrorAction Stop
        Write-Output ($env:COMPUTERNAME+'\OGKLab')
    } finally {
        $labPassword.Dispose()
    }
}
~~~

Lệnh tạo tài khoản Windows tồn tại trên máy tới khi operator xóa; không cấp Administrators, không bật Remote Desktop và không sửa tài khoản đang có. Nếu bước thêm nhóm lỗi sau khi đã tạo user, kiểm tra tài khoản vừa tạo trước khi chạy tiếp. Sau đó dùng **Switch user** để đăng nhập OGKLab một lần và tạo profile Windows, rồi trở lại tài khoản quản trị. Giữ công việc đang mở bằng Switch user thay vì Sign out. Chỉ cung cấp chuỗi `MÁY\OGKLab` khi cần cấu hình installer; giữ mật khẩu riêng.

### Các bước trước khi cài

1. Snapshot VM, lưu công việc; chuẩn bị một tài khoản Windows lab tiêu chuẩn, đăng nhập được và có tray.
2. Chạy setup, server và đổi mật khẩu parent/admin. Nếu khác máy, dùng HTTPS/pinning như README; xác minh chứng thư và IP.
3. Dashboard tạo/chọn thiết bị riêng và tạo mã ghép mới. Mã chỉ có hạn 10 phút, dùng một lần. Service dùng mã này tạo credential/cache mới dưới SYSTEM; không chép cache DPAPI của tài khoản người dùng sang SYSTEM.
4. Kiểm tra runtime mà không cài Service nếu cần:

~~~powershell
powershell -ExecutionPolicy Bypass -File .\scripts\verify-service-runtime.ps1
~~~

Lệnh tạo thư mục mới trong .local, cài dependency vào runtime riêng và kiểm tra Tcl/native service imports; không đăng ký Service, đổi ACL hệ thống, firewall hay DNS.

Runtime hiện in bốn bước: copy Python, bootstrap pip, cài thư viện và kiểm tra native dependency. Cảnh báo PATH trong bootstrap không làm runtime lỗi vì luôn gọi Python bằng đường dẫn đầy đủ. Chỉ xem hoàn tất khi có dòng `Runtime verified at ...`; không kết luận từ riêng dòng `Successfully installed pip`.

## Cài Service — PowerShell Run as administrator

Thay LAB-PC\child và mã ghép bằng giá trị thật. Script chỉ cài, **không tự start**; mặc định preview:

~~~powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install-service.ps1 -ChildWindowsUser "$env:COMPUTERNAME\OGKLab"
~~~

Nếu server LAN:

~~~powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install-service.ps1 -ChildWindowsUser 'LAB-PC\child' -PairCode ABCD2345 -ServerUrl https://192.168.1.10:8000 -TlsCaFile .\server.crt -TlsPin FINGERPRINT_SHA256
~~~

Nếu không truyền `-PairCode`, installer hỏi mã sau khi runtime đã sẵn sàng. Khi thấy thông báo đó, tạo mã mới trên dashboard rồi nhập trực tiếp trong PowerShell; tránh để mã hết hạn trong lúc tải thư viện. Vẫn hỗ trợ truyền mã sẵn cho lượt chạy được chuẩn bị. IPC port, đường dẫn CA và IPv4 upstream được kiểm tra trước khi tạo thư mục cài đặt.

Cờ riêng cho lab: -EnableWindowsEnforcement, -EnableApplicationEnforcement, -EnableDnsProxy -DnsUpstream <IPv4>. Bỏ các cờ thì preview/không bật proxy. Không tự sửa DNS adapter; nếu đổi trong VM phải lưu và hoàn nguyên cấu hình.

Script từ chối target đã tồn tại hoặc tài khoản nằm trực tiếp trong nhóm Administrators. Với domain/nested group, operator vẫn phải xác minh tài khoản thực sự không có quyền admin. Không dùng tài khoản làm việc chính.

## Khởi động và quan sát

Đăng nhập **đúng tài khoản trẻ lab**, chạy không nâng quyền:

~~~powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run-service-ui.ps1
~~~

Tray hiện ra và chờ kết nối. Ở PowerShell admin:

~~~powershell
Start-Service OGKLabAgent
Get-Service OGKLabAgent
powershell -ExecutionPolicy Bypass -File .\scripts\check-lab.ps1
~~~

Sau khi tray kết nối, Service redeem mã ghép và bỏ mã khỏi service.json sau thành công. Credential giữ trong cache mã hóa; UI không đọc được. Kiểm tra heartbeat/report/luật; đóng tray phải làm Service dừng trong vài giây. Mở lại tray và Start-Service để chạy tiếp.

Mất kết nối IPC sẽ xóa metadata quota cũ và lệnh khóa còn chờ ở UI. Lệnh quá hạn hoặc kết nối không còn mới không gọi khóa; UI báo không có policy hợp lệ. Khi chưa biết child_id, nút mở góc trẻ hướng dẫn ghép/kết nối thay vì tự mở hồ sơ 1. Lúc idle/khóa/mất tray, UI không đọc tên foreground process; bridge cũng bỏ subject của mẫu inactive.

Kiểm tra tài khoản trẻ không ghi được Program Files/OGKLab hoặc ProgramData/OGKLab/cache, không đọc được service.json; vẫn đọc được ui/client.json. Chạy check-lab bằng admin để kiểm tra các writer ACL trên hai thư mục gốc. Kiểm tra đó không thay thế thử effective access đối với tài khoản trẻ và các file con.

## Dừng, lỗi và nâng cấp

~~~powershell
Stop-Service OGKLabAgent
powershell -ExecutionPolicy Bypass -File .\scripts\uninstall-service.ps1
~~~

Uninstaller gỡ đăng ký SCM, giữ runtime/cache/khóa để không mất dữ liệu. Không có chống gỡ hay cơ chế ẩn. Nếu đã đổi DNS adapter, hoàn nguyên trước khi dừng proxy.

Nếu mã ghép hết hạn hoặc phản hồi enrollment mất, dùng PowerShell admin trong thư mục code:

~~~powershell
Stop-Service OGKLabAgent
powershell -ExecutionPolicy Bypass -File .\scripts\set-service-pair-code.ps1
~~~

Tạo mã mới trên dashboard và nhập tại lời nhắc. Lệnh chỉ chạy khi Service đang Stopped và ACL thư mục dữ liệu chỉ cấp quyền cho SYSTEM/Administrators. File JSON được thay nguyên tử; giữ nguyên IPC config, cache và khóa DPAPI. Sau đó mở tray trong đúng phiên OGKLab và Start-Service. Không cần mở/chép toàn bộ service.json; file đó có token IPC. Lệnh sửa mã không khởi động Service. Nếu bản cài cũ chưa có mã nguồn helper trong workspace, cập nhật nhánh và chạy setup trước; không xóa cache để sửa mã.

Nhật ký Windows Application ghi loại lỗi, không ghi credential hoặc payload.

Installer không ghi đè thư mục đã có, kể cả lần cài trước lỗi. Khi nâng cấp, dừng/gỡ Service, bảo toàn và đổi tên các thư mục cũ bằng quyền admin, rồi cài vào thư mục đích mới trống. Giữ bản cache và sidecar DPAPI, chỉ phục hồi dưới cùng SYSTEM trên cùng máy trước khi start; không trộn với cache foreground. Chờ queue đồng bộ trước khi thay bản cài. Không xóa DB/khóa để xử lý lỗi giải mã.

## Nghiệm thu bổ sung

Kiểm tra SCM start/stop/recovery và account LocalSystem, tray đúng phiên, Win+L, idle, quota/lịch/grace, khóa WSS <5 giây, mất/treo UI, chống ghi config từ tài khoản trẻ, DNS/browser/hoàn nguyên và xóa cache qua reconnect. Ghi commit, phiên bản Windows, quyền user và số đo vào biên bản. Xem test-plan.md.

Thiết kế tách phiên dựa trên [Microsoft Interactive Services](https://learn.microsoft.com/en-us/windows/win32/services/interactive-services) và [LockWorkStation](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-lockworkstation). Hosting sử dụng [pywin32 ServiceFramework](https://github.com/mhammond/pywin32/blob/main/win32/Lib/win32serviceutil.py).
