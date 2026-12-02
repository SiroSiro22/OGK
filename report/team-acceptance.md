# Kế hoạch nghiệm thu nhóm

## Bản dùng chung

Ba thành viên dùng cùng commit, giữ riêng DB/cache/khóa của từng máy. Có thể dùng ZIP có LAB_BUILD.json rồi chạy `python -m server.app.lab_package verify`; không chép DB hoặc khóa DPAPI từ người/máy khác. Ghi commit trong tất cả biên bản. Không dùng dữ liệu trẻ thật.

Chạy `scripts/setup.ps1`, `scripts/run-tests.ps1`, `scripts/prepare-acceptance.ps1` từ thư mục gốc. Script chuẩn bị lấy các ca từ test-plan, tất cả NOT_RUN/NOT_ACCEPTED. Gửi đúng preflight của máy thử; không kết luận từ riêng dòng cài pip thành công.

## Chia việc, rồi đổi vai

| Thành viên | Lượt đầu | Người kiểm tra chéo |
|---|---|---|
| A | Server, tài khoản/CSRF/TOTP, TLS/pinning, audit | B |
| B | Agent foreground → Service SYSTEM/tray, F1/nhóm ứng dụng | C |
| C | DNS/SafeSearch, báo cáo/xóa dữ liệu, UI điện thoại | A |

Điền tên thật tại biên bản; không cần đưa thông tin cá nhân lên repo. Mỗi ca ghi người thao tác và người quan sát. Khi vấn đáp, cả ba cần giải thích được phần mình và luồng end-to-end.

## Thứ tự chạy

1. **Không tác động Windows:** đăng ký/đăng nhập, thêm/sửa hồ sơ và thiết bị, gửi/duyệt yêu cầu, nhiệm vụ/thưởng, báo cáo 1/7/28/84 ngày, audit phân trang, hai gia đình không đọc chéo. Dùng hai browser profile hoặc hai máy để cookie parent/child không thay nhau.
2. **Agent preview:** ghép đúng hồ sơ mới (không dùng dữ liệu seed để đo quota), quan sát counter và báo cáo, sửa policy ≤60 giây, offline/restart và queue. Kiểm tra nhóm Học tập không giới hạn riêng và Trò chơi 1 phút theo hai executable lab.
3. **F1/F2 opt-in:** chỉ bật từng cờ trên máy lab sau khi lưu công việc. Đo quota ba phút + grace, lịch khóa, cảnh báo 10/5/1, một giờ, idle/Win+L/sleep. Lùi clock chỉ trong VM có snapshot. Chặn executable vô hại do nhóm tạo, không dùng ứng dụng làm việc hoặc process hệ thống.
4. **Service:** tài khoản Windows trẻ tiêu chuẩn đã đăng nhập tạo profile; cài runtime/code ACL, mở tray đúng user rồi Start-Service. Kiểm tra SYSTEM/SCM/recovery/effective access, mất tray dừng worker và ACK khóa trong user session. Làm theo windows-service.md, không chạy foreground cùng Service.
5. **DNS/LAN:** operator duyệt manifest trường học/111/dịch vụ khẩn cấp và bộ 50/20 miền công khai an toàn, ghi DNS upstream/CA/pin. Lưu cấu hình adapter, thử nslookup + browser, SafeSearch và giới hạn DoH; hoàn nguyên DNS trước khi dừng proxy. Thử TLS/WSS giữa hai máy, đo riêng latency nhận policy và latency thực thi.
6. **Xóa và retention:** chỉ dùng hồ sơ disposable. Online/offline/restart/reconnect phải có ACK thật, không coi offline là đã xóa cache. Kiểm tra tasks/group state cũng biến mất và không xuất hiện lại. Giữ riêng bản sao để thử ciphertext; không sửa DB/khóa gốc.

## Mẫu bằng chứng

Mỗi ca cần mã ca, commit, máy/Windows/Python, cấu hình đã che bí mật, bước làm, đồng hồ đối chứng, quan sát/số đo, ảnh/video/log, kết quả PASS/FAIL/INCONCLUSIVE và hai người kiểm tra. Ví dụ “policy version mới tới sau 8,2 giây” khác với “đã thấy giao diện đổi”. Ca lỗi phải ghi lại, sửa code rồi lặp lại các ca liên quan trên commit mới.

Không đưa token, seed TOTP, PIN, mật khẩu, mã ghép, mã khôi phục hoặc cả thư mục .local lên GitHub. Ảnh setup TOTP phải che khóa. Khi hoàn tất, dừng Agent/Service/server thử, hoàn nguyên DNS/firewall đã chủ động đổi và kiểm tra máy dùng mạng bình thường.

## Các thông tin nhóm cần điền

- Tên/IP hai máy lab, Windows user tiêu chuẩn, CA và fingerprint chứng thư.
- Hostname trường học và dịch vụ khẩn cấp đã được operator xác minh; fixture .example không thay bước này.
- Bộ 50 miền cần chặn/20 miền giáo dục an toàn và resolver đối chứng. Không truy cập nội dung người lớn để thử.
- Người thao tác/người quan sát, thư mục bằng chứng từng ca và quyết định PASS/FAIL.

Chỉ chốt nghiệm thu toàn bộ sau khi cả ca bắt buộc và các ca nâng cao muốn trình bày đều có bằng chứng tương ứng. Các giới hạn offline, DoH/VPN, quyền admin và DPAPI phải được giải thích trong báo cáo/vấn đáp.
