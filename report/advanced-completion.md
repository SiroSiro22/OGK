# Bản tích hợp bắt buộc và nâng cao — 02/12/2026

## Chức năng bổ sung

| Phần | Hành vi |
|---|---|
| F1 nâng cao: ngân sách nhóm | Sáu nhóm ứng dụng, giới hạn riêng 1–1440 phút hoặc không giới hạn riêng; gán theo SHA-256, đổi tên executable không đổi nhóm; vẫn chịu quota/lịch chung |
| F1 điểm thưởng: nhiệm vụ | Phụ huynh giao việc 5–120 phút thưởng; trẻ gửi hoàn thành; phụ huynh duyệt/từ chối/hủy; duyệt/retry/đồng thời chỉ cộng một lần vào ngày duyệt |
| F3 báo cáo | Hôm nay, 7, 28 hoặc 84 ngày; biểu đồ theo tuần, chi tiết ngày, top 10 ứng dụng/miền, lượt bị chặn, tải JSON đúng phạm vi; trẻ mặc định xem hôm nay |
| F4 audit | Hai vai trò xem cùng nguồn cho hồ sơ/thiết bị/policy/yêu cầu/nhiệm vụ; ai/lúc/IP/trước-sau; phân trang, ownership ở query. Không đưa tài khoản hoặc credential gia đình khác vào feed |
| F5 điểm cộng: TOTP | Bật/xác nhận/tắt tại tài khoản; secret AES-GCM, mã 6 số/30 giây, lệch tối đa một bước, chặn replay kể cả hai login đồng thời; throttle và thu hồi phiên khác khi thay cấu hình |
| UI/UX | Thẻ nhiệm vụ và trạng thái, lời nhắn hai chiều, hiệu ứng thưởng nhẹ có reduced-motion; ngân sách/progress nhóm; bộ lọc thời gian, export, audit chi tiết; thông báo kết quả tách khỏi polling |

Phần Agent trước khi chặn ứng dụng/ngoài lịch/hết quota sẽ mở cửa sổ giải thích và gửi thông báo tray. Không gọi focus_force, không đọc nội dung cửa sổ; không thay chính sách opt-in. Nếu không còn tray thì vẫn dừng như bản trước.

## Quy tắc ngân sách nhóm

Counter tổng và counter nhóm là hai lớp khác nhau. “Học tập không giới hạn riêng” nghĩa là không có trần riêng cho nhóm đó; không mở máy ngoài lịch hoặc bỏ qua quota tổng. Khi muốn chơi trong ngân sách, rule SHA-256 đặt Cho phép và nhóm Trò chơi; rule Hạn chế tiếp tục chặn ngay theo F2. Process hệ thống được bảo vệ như trước.

Agent chỉ phân nhóm khi foreground name khớp duy nhất một SHA-256 trong snapshot của đúng Windows user. Không nhận dạng theo tên đơn thuần; trường hợp chưa xác định/va chạm tên được tính Chưa phân loại. PID/path/hash chỉ phục vụ adapter trong RAM, không thêm vào event nghiệp vụ. Nếu nhóm chưa cấu hình thì tính năng mặc định không bật giới hạn nhóm.

Counter nhóm lưu trong cache mã hóa, tiếp tục qua restart/offline trong thời hạn policy hợp lệ. Gửi snapshot tích lũy theo ngày/device/group; server merge bằng max nên retry không tăng trùng. Policy đã ký chứa tổng/own để Agent không cộng lại phần đã ACK và có thể khôi phục mốc khi cache thiếu. Nhiều thiết bị cộng riêng các phần đóng góp. Offline không thể biết ngay phần sử dụng mới từ thiết bị khác; đồng bộ lại khi có mạng. Không tuyên bố quota nhóm có phối hợp tức thời khi các máy offline.

## TOTP và khôi phục

Thiết lập cần mật khẩu hiện tại; seed chờ 10 phút, chỉ bật sau khi mã đúng. Mã vừa dùng phải chờ bước mới. Secret không xuất lại từ endpoint status, không lưu vào browser storage hoặc audit, không tạo QR qua website bên thứ ba. Nhập khóa thủ công vào ứng dụng xác thực tương thích. Tham chiếu thuật toán và vector: [RFC 6238](https://www.rfc-editor.org/rfc/rfc6238).

Tắt hai bước cần mật khẩu và mã mới. Tạo mã khôi phục khác cũng cần TOTP nếu đang bật. Khi mất điện thoại, dùng mã khôi phục tài khoản dùng một lần để đặt mật khẩu mới: hệ thống thu hồi phiên, vô hiệu TOTP cũ và trả mã khôi phục mới; đăng nhập rồi thiết lập TOTP lại. CLI phục hồi cục bộ cũng xóa TOTP của đúng tài khoản. Không có bypass qua email chỉ bằng việc biết địa chỉ.

## Dữ liệu, tương thích và cấu trúc

Event nghiệp vụ v2 giữ nguyên bảy trường. Snapshot nhóm là bảng tổng hợp riêng, không ghi URL, nội dung hay tiêu đề. Nhiệm vụ là nội dung do phụ huynh/trẻ chủ động nhập. Tasks và group counters có retention 90 ngày, cascade khi xóa hồ sơ; Agent wipe xóa cả state nhóm. Secret TOTP là credential riêng, bọc bằng cơ chế AES-GCM/DPAPI server hiện có. Lỗi validation không phản chiếu input nhạy cảm.

DB cũ tự thêm cột/bảng. Cột budget được mã hóa trong migration có marker riêng và từ chối plaintext sau migration. Giữ nguyên DB cùng sidecar khóa, dừng rồi khởi động lại server/Agent sau cập nhật. Không tự cài Service hoặc thay DNS/firewall.

Các module mới: `reports.py`, `tasks.py`, `budgets.py`, `totp.py`, `Agent/ogk_agent/group_budgets.py`; template riêng cho report/tasks/TOTP; `advanced.js`/`advanced.css` và `totp-ui.js` dùng DOM/textContent, không thêm framework/CDN/font ngoài. Các luồng cũ vẫn được kiểm thử hồi quy.

## Bằng chứng hiện có và phần nhóm tự nghiệm thu

251 test Python và 5 test JavaScript đạt; một cảnh báo deprecation TestClient/httpx. Test tự động có RFC vector, replay/concurrency/throttle/recovery, thưởng một lần, ownership/CSRF, counter nhóm/restart/merge/delay/opt-in, retention/xóa, migration và báo cáo tuần/audit. Adapter giả, không gọi khóa hoặc đóng app Windows thật trong suite.

Browser QA dùng DB demo riêng: giao hai nhiệm vụ, trẻ báo hoàn thành, phụ huynh duyệt một việc; thời gian còn lại 88 → 103 phút, audit có thưởng; báo cáo 28 ngày, lưu budget Trò chơi 45 phút; tài khoản có màn hình TOTP, chưa tạo credential bằng browser automation. Có ảnh giao diện desktop trong lượt kiểm tra và không tràn ngang ở viewport quan sát. Thao tác native trên Windows/SCM, một giờ, DNS/browser/LAN và thử trên thiết bị di động của nhóm vẫn là nghiệm thu thủ công.

Không gọi code đầy đủ là đã nghiệm thu toàn bộ. Xem `team-acceptance.md` và `test-plan.md`; mọi ca mẫu vẫn NOT_RUN cho đến khi nhóm ghi kết quả thực tế.
