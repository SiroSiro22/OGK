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

Server dọn sự kiện, yêu cầu và audit cũ hơn 90 ngày khi khởi động và ở request đầu tiên của mỗi ngày UTC. Receipt chống trùng được dọn cùng sự kiện tương ứng; bản ghi đúng biên 90 ngày được giữ. Khi server dừng thì không có tác vụ dọn chạy nền.

Xóa hồ sơ xóa child/device/policy, hoạt động và event receipts, yêu cầu/audit liên quan, tài khoản/PIN/phiên trẻ, mã ghép. Tài khoản parent được giữ. Receipt xóa tối thiểu (request ID, device ID, token hash, thời điểm yêu cầu/hoàn tất) phục vụ chuyển lệnh có HMAC và nhận ACK. Pending giữ đến reconnect; receipt hoàn tất dọn sau 90 ngày. Token còn lại chỉ dùng API xóa/ACK, không được truy cập hoạt động hoặc policy.

Agent dừng thu thập và enforcement, xóa queue/policy/counter/credential, chỉ giữ receipt retry ACK tới khi server xác nhận. Không báo hoàn tất khi offline; nếu thiếu verifier từ trước nâng cấp thì cần dọn trực tiếp. Dùng secure_delete/checkpoint/VACUUM để xóa logic SQLite; không bảo đảm tẩy SSD, backups hoặc snapshot hệ điều hành. Không tự tạo lại hồ sơ demo sau restart.

Đồng bộ sự kiện dùng mã ngẫu nhiên `idempotency_key` và receipt (device ID, mã sự kiện, hash payload, event ID) để không cộng trùng khi gửi lại. Mã không chứa nội dung hoặc định danh cá nhân bổ sung. Agent ghi hàng đợi SQLite trước khi gửi, chỉ xóa sau khi nhận ACK; hàng đợi chưa mã hóa và chưa có retention tự động.

Đăng nhập lưu hash scrypt của mật khẩu/PIN, hash session, vai trò và thời hạn 12 giờ. Throttle lưu hash định danh/IP, số lần sai và thời hạn khóa; bản ghi cũ được dọn cùng lượt maintenance sau ít nhất 30 phút. Đổi mật khẩu thu hồi mọi phiên phụ huynh.

## Biện pháp hiện có

- Server mặc định chỉ chấp nhận loopback.
- Device token chỉ lưu dưới dạng SHA-256 trong cơ sở dữ liệu demo.
- Agent cache offline chỉ chứa payload tối thiểu.
- Giao diện không hiển thị token.
- DNS proxy chỉ xử lý query trong RAM. Không ghi raw DNS packet hoặc URL. Event DNS rút gọn còn hai nhãn cuối (không phải triển khai Public Suffix List, ví dụ co.uk bị gộp), lấy mẫu tối đa một lượt/miền/loại mỗi phút; đây là lượt ghi nhận, không phải tổng số truy vấn. Event/audit theo retention 90 ngày; trẻ và parent cùng xem báo cáo top miền. DNS log thư viện đã tắt để tránh ghi hostname đầy đủ.
- F2 tính SHA-256 executable của tiến trình thuộc tài khoản lab được chỉ định. Đường dẫn chỉ xử lý trong RAM cục bộ/cache hash RAM, không đồng bộ. Rule gồm tên dễ hiểu/hash/action/lý do, trẻ có thể xem. Event `blocked_app` chỉ có process name/thời điểm và thời lượng 0, không lưu path; giữ cùng retention 90 ngày.
- Mã ghép được lưu hash, dùng một lần trong 10 phút; token mới ngẫu nhiên và có thể thu hồi. Credential Agent lab đang lưu SQLite chưa mã hóa, cần DPAPI trước triển khai thật.
- Cache chứa policy có chữ ký và trạng thái ngày/quota/grace/cảnh báo/đồng hồ cao nhất để không cấp lại quota sau restart/rollback. Không chứa nội dung hay tiêu đề cửa sổ.

## Còn thiếu trước production

- HTTPS; đăng nhập phụ huynh/trẻ hiện có nhưng chỉ phục vụ một gia đình lab.
- Enrollment/rotation/revocation credential hoàn chỉnh.
- Mã hóa và quyền truy cập file cache/database phù hợp trên Windows.
- Export và xóa dữ liệu có xác nhận server/cache; kiểm chứng retention khi chạy lâu dài.
- Quy trình đồng thuận, ứng phó sự cố và kiểm thử bảo mật.

