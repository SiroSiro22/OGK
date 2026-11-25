# Kịch bản trình diễn và chuẩn bị vấn đáp

## Chuẩn bị bản demo

Ghi commit và phiên bản Windows/Python, chạy test, mở server/Agent preview trước. Tạo hồ sơ lab mới và thiết bị riêng; dữ liệu seed có sẵn thời gian sử dụng nên không dùng để đo quota ba phút. Dùng hai phiên browser parent/child, kiểm tra cùng hồ sơ và múi giờ UTC+7.

Chỉ bật enforcement trên VM được phép, sau khi lưu công việc và snapshot. Đảm bảo ô lịch hiện tại được cho phép. Với Service, làm windows-service.md và kiểm tra tray trước khi start worker.

## D1 — thời gian

1. Parent đặt quota ngày thường và cuối tuần bằng ba phút; warning một phút, lịch cho phép ở thời điểm demo. Quan sát version mới tới Agent trong ≤60 giây.
2. Dùng executable lab vô hại liên tục, đối chiếu đồng hồ độc lập. Không đổi thời gian hệ thống trên máy làm việc.
3. Quan sát cảnh báo một phút, hết 180 giây active-time vào grace 60 giây để lưu bài; khóa sau grace khi opt-in. Cảnh báo 10/5 phút cần một lượt riêng quota ≥12 phút, không thể quan sát cả ba ngưỡng với quota ba phút.
4. Parent gửi +15, kiểm tra chỉ tăng một lần; gỡ cờ manual lock không bỏ qua lịch/quota và không tự đăng nhập Windows.
5. Đặt ô lịch hiện tại thành cấm, đo từ lúc Agent nhận policy đến khóa ≤5 giây. Ghi riêng độ trễ nhận policy và độ trễ thực thi, không cộng lẫn hai chỉ tiêu.

Phép đo một giờ, Win+L, idle 300 giây, sleep/resume và rollback ba giờ làm riêng trong VM theo test-plan.md, không suy từ demo bốn phút.

## D2 — ứng dụng và DNS

1. Tính SHA-256 executable lab vô hại, thêm rule block có lý do. Preview trước, rồi bật opt-in đúng Windows user để quan sát thông báo năm giây và đóng đúng process.
2. Đổi tên bản sao file, giữ hash; xác nhận vẫn nhận diện. Thêm allow cùng hash để thấy allow ưu tiên. Không dùng process hệ thống để thử terminate.
3. Chuẩn bị bảng 50 miền trung tính cần chặn và 20 miền giáo dục được duyệt, kết quả mong đợi/kết quả thực tế. Fixture .example chỉ để kiểm tra thuật toán; không chứng minh tỷ lệ chặn Internet thực.
4. Lưu DNS adapter trước lab, chạy proxy rồi đổi adapter trong VM. Kiểm tra nslookup và browser SafeSearch, allowlist/subdomain, thông báo lý do. Ghi rõ DoH/DoT/VPN ngoài proxy không được bao phủ.
5. Hoàn nguyên adapter trước khi dừng proxy hoặc xóa hồ sơ.

## D3 — dữ liệu, quyền và lỗi mạng

Parent/child xem cùng report và audit có actor/IP/thời điểm/giá trị trước-sau. Child gửi yêu cầu, parent phản hồi. Thử sai quyền hồ sơ bằng phiên khác: bị từ chối ở API/query.

Ngắt server, tiếp tục sử dụng để tạo queue, kết nối lại và kiểm tra không cộng trùng. Quan sát batch ACK keys, version/HMAC, token rotation và revoke bằng test/luồng lab; không chiếu token gốc lên màn hình. Tải export tổng hợp, xóa hồ sơ có xác nhận và kiểm tra ACK cache sau reconnect. Không gọi offline là đã xóa hoàn tất.

## Các câu hỏi cần giải thích được

| Chủ đề | Ý chính |
|---|---|
| Tại sao monotonic? | Đo khoảng thời gian không phụ thuộc chỉnh wall clock; giữ trusted wall/counter qua restart, không cấp lại quota khi lùi giờ. |
| Vì sao fail-open? | Sau 72 giờ hoặc boot offline không còn đủ bằng chứng policy/thời gian đáng tin, ưu tiên khả năng tiếp cận; nêu rõ giới hạn thu hồi offline. |
| HMAC có thay TLS? | Không. HMAC kiểm tra policy/lệnh; TLS bảo vệ đường truyền, CA/hostname và pin được kiểm tra trước credential. |
| Tại sao idempotency? | Mất ACK có thể khiến gửi lại; receipt/key và transaction ngăn cộng trùng, xung đột rollback lô. |
| Refresh token xoay có rủi ro gì? | Replay token cũ bị từ chối; mất phản hồi đúng lúc xoay có thể cần enrollment lại. |
| SYSTEM và UI tách thế nào? | Service giữ cache/config dưới ACL, tray chạy đúng session, IPC token giới hạn dữ liệu; khóa cần ACK từ UI, mất tray dừng worker. |
| DPAPI bảo vệ tới đâu? | Khóa gắn tài khoản/máy; SYSTEM cache khác foreground. Admin vẫn có quyền; không chứng minh chống giả sensor cùng user. |
| Xóa có tẩy SSD không? | Xóa logic SQLite và cache/credential theo ACK; không cam kết tẩy snapshot/backup/SSD. |
| Phân loại miền có chính xác thực tế không? | 200 fixture kiểm tra hạ tầng sáu nhóm; bộ miền công khai an toàn phải được lab duyệt và đo riêng. |

Chỉ ghi kết quả đã đo vào biên bản; test tự động không thay nghiệm thu Windows/LAN thật. Danh tính thành viên và phân công do nhóm điền, không giả lập số đo hay bằng chứng.
