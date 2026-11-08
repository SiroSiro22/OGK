# PRIVACY — Bản kê dữ liệu MVP

MVP này chỉ dùng trong phòng lab với dữ liệu minh họa. Không đưa dữ liệu của trẻ thật vào hệ thống trước khi hoàn thiện xác thực, mã hóa đường truyền, quy trình đồng thuận và xóa dữ liệu.

| Trường/nhóm dữ liệu | Mục đích | Thời hạn mục tiêu | Ai được truy cập |
|---|---|---|---|
| Parent/child/device ID và quan hệ | Phân quyền, ghép thiết bị | Đến khi xóa hồ sơ | Phụ huynh liên quan; trẻ xem hồ sơ của mình |
| Policy: quota, lịch, app/domain, lý do, người đặt | Minh bạch và thực thi | Đến khi thay/xóa; audit tối đa 90 ngày | Phụ huynh và trẻ liên quan |
| Sự kiện: thời điểm, device/child ID, loại, `subject`, thời lượng, policy ID | Báo cáo sử dụng tối thiểu | Tối đa 90 ngày | Phụ huynh và trẻ liên quan |
| Yêu cầu thêm giờ/báo chặn nhầm và phản hồi | Đối thoại hai chiều | Tối đa 90 ngày | Phụ huynh và trẻ liên quan |
| Audit: actor, thời điểm, entity, giá trị cũ/mới | Truy vết thay đổi | Tối đa 90 ngày | Phụ huynh và trẻ liên quan; admin khi xử lý sự cố được phê duyệt |
| Device token hash | Xác thực Agent | Đến khi thu hồi hoặc xóa thiết bị | Hệ thống xác thực; admin không cần xem token gốc |

Với sự kiện `app_usage`, `subject` chỉ là process name đã chuẩn hóa, tối đa 128 ký tự. Bản MVP không thu URL đầy đủ, query string, tiêu đề cửa sổ, nội dung trang/tin nhắn/tài liệu, phím bấm, ảnh chụp màn hình, danh bạ hoặc dữ liệu bên thứ ba.

## Quyền và minh bạch

- Trẻ xem được rule đang áp dụng, dữ liệu được thu và phản hồi cho yêu cầu của mình.
- Phụ huynh có thể xem/sửa policy và quyết định yêu cầu; mọi thay đổi được ghi audit.
- Admin kỹ thuật không truy cập dữ liệu thường xuyên. Việc truy cập xử lý sự cố trong hệ thống hoàn chỉnh phải được phê duyệt và ghi log.

## Xóa và retention

Mục tiêu production là tự động xóa sự kiện, yêu cầu và audit quá 90 ngày. Xóa hồ sơ phải xóa dữ liệu server, thu hồi token và gửi lệnh xóa cache tới Agent khi kết nối lại.

MVP hiện tại chưa có tác vụ retention và chưa đồng bộ xóa cache offline từ xa. Vì vậy không được dùng dữ liệu thật và không được mô tả bản MVP là đã đáp ứng đầy đủ quy trình xóa.

## Biện pháp hiện có

- Server mặc định chỉ chấp nhận loopback.
- Device token chỉ lưu dưới dạng SHA-256 trong cơ sở dữ liệu demo.
- Agent cache offline chỉ chứa payload tối thiểu.
- Giao diện không hiển thị token.

## Còn thiếu trước production

- HTTPS và xác thực phụ huynh.
- Enrollment/rotation/revocation credential hoàn chỉnh.
- Mã hóa và quyền truy cập file cache/database phù hợp trên Windows.
- Tác vụ retention tự động, export và xóa dữ liệu có xác nhận.
- Quy trình đồng thuận, ứng phó sự cố và kiểm thử bảo mật.

