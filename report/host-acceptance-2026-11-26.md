# Kiểm tra trực tiếp Windows ngày 26 11 2026

Môi trường: Windows 11 Home x64, Python 3.11.9. Người dùng cho phép kiểm tra trên máy hiện tại và xác nhận đã lưu công việc trước một lượt khóa màn hình. Dữ liệu thử được tách vào `.local/acceptance/host-20261126-155747`; không dùng DB/cache của Agent đang mở để tạo số đo.

## Kết quả đã đo

| Phép thử | Kết quả thực tế | Phạm vi kết luận |
|---|---|---|
| Agent foreground thật và tray | 49 mẫu trạng thái trong khoảng 50 giây; callback pystray báo sẵn sàng, worker chạy, Agent.visible() đúng | Smoke test giao diện/runtime; chưa có ảnh tray đáng tin cậy để nghiệm thu UI-01 đầy đủ |
| Bộ đếm và gửi sự kiện | Agent từ 0 lên 48 giây; server đã nhận 45 giây ở kỳ sync cuối | Có ghi active-time và đồng bộ thật; chưa đo sai số một giờ hoặc idle 300 giây |
| Policy qua API phụ huynh → Agent | Version 1 → 2 trong 6,56 giây, cùng máy qua HTTP loopback | Đạt ngưỡng ≤60 giây trong lượt thử này; chưa chứng minh LAN/hai máy |
| Báo cáo phụ huynh/trẻ | JSON hai phiên đăng nhập trùng nhau, thiết bị có heartbeat online | Có cùng nguồn báo cáo trong lượt thử |
| Nhận diện ứng dụng sau đổi tên | Biên dịch ứng dụng mẫu không chứa tài liệu, sao chép/đổi tên và đối chiếu SHA-256 | Native app controller nhận đúng nội dung file, không dựa vào tên |
| Đóng ứng dụng mẫu | Một lần gọi adapter Windows, sau cảnh báo 5,015 giây; process thử thoát | Chỉ đóng PID do harness tạo; callback có lý do/người đặt. Chưa nghiệm thu toàn bộ luồng thông báo chặn qua tray Agent |
| Khóa Windows | LockWorkStation được gọi đúng một lần, trả thành công; desktop không còn truy cập được sau 0,094 giây, active_session=False | Native lock adapter hoạt động; không phải phép đo khóa do quota/grace/lịch |
| Người dùng mở khóa | Desktop truy cập lại được, active_session=True | Không tự động mở khóa hoặc thay mật khẩu/PIN |
| DNS proxy cổng 127.0.0.1:53 | Miền thử chặn trả NXDOMAIN và có sự kiện/lý do; example.org trả A qua upstream cấu hình sẵn trên cả UDP/TCP sau bản sửa | DNS wire thật trên máy này; không thay DNS adapter/firewall |
| SafeSearch DNS | CNAME Google → forcesafesearch.google.com, YouTube → restrictmoderate.youtube.com, cả UDP/TCP | Đã kiểm tra bản ghi; chưa nghiệm thu trong trình duyệt |

## Lỗi phát hiện và sửa

Resolver upstream đang dùng trả UDP nhưng timeout khi truy vấn TCP trực tiếp (khoảng 2,015 giây). Proxy trước đó dùng cùng giao thức với client, nên client TCP nhận SERVFAIL dù truy vấn UDP cùng hostname thành công.

Đã tách transport phía client và upstream: ưu tiên UDP upstream, chỉ thử TCP khi phản hồi bị cắt (TC). Vẫn kiểm tra transaction ID, câu hỏi, QR và từ chối câu trả lời còn bị cắt. Sau sửa, lượt truy vấn TCP qua proxy trả A thành công trong khoảng 16 ms; chặn và CNAME SafeSearch vẫn đúng. Có bốn ca hồi quy cho client UDP/TCP và phản hồi có/không TC.

181 test pytest đạt sau sửa; một cảnh báo deprecation TestClient/httpx. Bộ pytest không gọi khóa/đóng ứng dụng thật; các thao tác native ở bảng trên thuộc lượt kiểm tra riêng được người dùng cho phép.

## Bằng chứng và dọn tiến trình thử

Bằng chứng JSON cục bộ: host-preview.json, host-app.json, host-lock.json, direct-upstream.json, host-dns-before-fix.json, host-dns.json và host-summary.json trong thư mục thử nêu trên. Chỉ chia sẻ các JSON đã kiểm tra; thư mục này còn chứa DB/cache/khóa và executable mẫu, không đưa nguyên thư mục lên GitHub.

GUI/server preview và proxy thử đã dừng. Listener UDP 0.0.0.0:53 của svchost có từ trước lượt thử được giữ nguyên. Không cài Service, sửa DNS adapter/firewall, thay giờ hệ thống, tạo tài khoản Windows hoặc đóng ứng dụng làm việc.

## Phần chưa nghiệm thu

Chưa có tài khoản Windows lab tiêu chuẩn dành riêng trên máy hiện tại, nên chưa chạy cài/khởi động Service SYSTEM và kiểm tra ACL/recovery trong phiên trẻ. Không dùng tài khoản Administrators thay cho tiêu chí này.

Các ca quota ba phút + grace 60 giây, khóa theo lịch ≤5 giây, cảnh báo 10/5/1, đo một giờ, idle/Win+L/sleep/restart, lùi đồng hồ ba giờ, browser SafeSearch, 50/20 miền đã duyệt qua hạ tầng thực và LAN TLS/WSS hai máy vẫn cần bằng chứng tương ứng. Không đánh dấu toàn bộ F1–F5 hoàn tất từ các smoke test ở trên.
