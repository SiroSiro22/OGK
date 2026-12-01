# Quản lý hồ sơ, thiết bị và UI — 01/12/2026

## Luồng sử dụng

Phụ huynh thấy các mục Tổng quan / Luật sử dụng / Yêu cầu của con / Báo cáo / Gia đình. Góc trẻ có Hôm nay / Gửi lời nhắn / Luật của con / Báo cáo. Liên kết là anchor thật, dùng được khi JavaScript không hoạt động; JavaScript bổ sung đánh dấu vị trí và mở thẻ details khi vào link trực tiếp.

Trang chưa có trẻ giải thích ba bước và có form tạo hồ sơ. Sau khi tạo, hướng dẫn dựa trên hồ sơ đã tồn tại, fingerprint enrollment và heartbeat đã nhận. Trạng thái “đã từng kết nối” khác trạng thái online hiện tại. Không đánh dấu Agent hoạt động chỉ vì phụ huynh mở trang.

Sửa hồ sơ trong Gia đình → Thông tin của bé. Đổi tên máy trong phần chọn hồ sơ/thiết bị. Giữ ID để lịch sử và policy không bị chuyển nhầm; đổi tên/tuổi không đổi PIN, quota, rule hoặc credential. Khi lưu thành công, trang tải lại để các tiêu đề/lời chào khớp nhau. Nếu có form khác đang sửa thì giữ trang, hướng dẫn lưu các mục còn lại trước khi tải lại.

Form hồ sơ/thiết bị và policy cảnh báo trước khi rời trang nếu đã có thay đổi. Đây là bảo vệ bản nháp trong RAM, không bảo đảm khôi phục khi browser crash. Không ghi bản nháp hoặc credential vào storage. Tất cả form thay đổi dữ liệu có method POST rõ ràng; chỉ form chọn hồ sơ/thiết bị dùng GET. Khi JavaScript bị tắt, trang có hướng dẫn bật lại; không tuyên bố các thao tác ghi hoạt động hoàn chỉnh khi thiếu JavaScript. Nút “Tải thông tin mới” hỏi trước khi bỏ thay đổi và không tự ghi server. Timeout sau 10 giây giữ bản đang nhập; kết quả chưa rõ cần tải mới trước khi thử lại.

## Hợp đồng API

| API | Quyền và dữ liệu |
|---|---|
| GET /api/children/{id}/profile | Parent của gia đình; trả id/name/age/profile_revision |
| PUT /api/children/{id}/profile | name tối đa 80 ký tự, age số nguyên 6–17, expected_revision số nguyên ≥1 |
| GET /api/devices/{id}/profile | Parent của gia đình; trả id/child_id/name/profile_revision |
| PUT /api/devices/{id}/profile | name tối đa 120 ký tự, expected_revision số nguyên ≥1 |

Chuẩn hóa khoảng trắng đầu/cuối, từ chối tên rỗng/ký tự điều khiển và field lạ; template escape nội dung. GET không cache. PUT dùng CSRF/session, scoped query và SQLite write transaction trước đọc. Nếu dữ liệu mong muốn đã trùng hiện tại thì retry không tạo audit/revision mới; nếu khác và revision cũ thì 409. Không trả credential. Child/admin không được các endpoint quản lý này; gia đình khác nhận 404.

Mỗi thay đổi thực tăng revision một lần và có audit trước/sau trong transaction. Revision mới chỉ theo tên/tuổi hoặc tên máy, tách khỏi policy version và credential revision. DB cũ tự thêm hai cột mặc định 1; không đòi xóa DB hoặc tạo lại khóa.

## Cấu trúc

- `profile_management.py`: schema và xử lý metadata, không gộp vào route policy hoặc credential.
- `family-settings.html`: tách thẻ quản lý khỏi base; `profile-editor.html`: form riêng; `device-picker.html`: chọn máy/thêm/đổi tên.
- `section-nav.html`, `setup-guide.html`: điều hướng và onboarding dùng lại context hiện có.
- `workspace.js` / `workspace.css`: hành vi UI và bố cục; không thực thi Windows hoặc tạo usage.
- `test_profile_management.py`: update/retry/stale/concurrent, audit, ownership/CSRF/role, validation/XSS và migration DB cũ.

## Kiểm tra và giới hạn

Bộ đầy đủ có 223/223 ca Python và 5/5 ca JavaScript đồng hồ đạt. Có kiểm tra audit của tài khoản phụ huynh mới và phương thức POST của form để tránh đưa credential lên URL khi JavaScript không chạy. Một cảnh báo deprecation TestClient/httpx chưa gây lỗi.

Browser QA trên DB demo riêng cổng 8769: đăng nhập, sửa tên/tuổi, đổi tên máy, thấy dashboard và lời chào trẻ cập nhật; hai tab sửa cùng hồ sơ trả thông báo xung đột, giữ bản nháp và tải được revision mới. Đã thử thêm: thêm một rule policy chưa lưu rồi lưu hồ sơ; rule được giữ và trang không tự reload. Không thấy lỗi console ở luồng thành công; request stale 409 là lỗi nghiệp vụ dự kiến. Trang không tràn ngang ở viewport thực tế 486px. Công cụ yêu cầu 390px nhưng báo 486px, và chụp ảnh không hoạt động; chưa đánh dấu kiểm tra hình ảnh/pixel hoặc 390px của lượt này là đạt.

Các phần Service SYSTEM/ACL, khóa do lịch/quota, đo một giờ, idle/sleep và DNS browser/adapter/LAN vẫn theo test-plan. Luồng quản lý mới không tự cài Service, đổi DNS hoặc bật enforcement.
