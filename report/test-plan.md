# Kế hoạch kiểm thử

## Tự động

Chạy `python -m pytest -q`. Bộ test kiểm tra:

1. Health check và hai giao diện HTML.
2. Chuẩn hóa policy, tên miền an toàn luôn thắng rule chặn.
3. Trẻ gửi yêu cầu, phụ huynh duyệt và cộng thời gian trong ngày.
4. Agent bị từ chối khi token sai; heartbeat, lấy policy và gửi event khi token đúng.
5. Dữ liệu yêu cầu không hợp lệ trả HTTP 422.

## Thủ công

## Bổ sung đồng bộ và riêng tư

`python -m pytest -q`: 15 tests đạt. Các trường hợp mới xác nhận mất ACK giữ nguyên event key qua restart; retry chỉ tạo một event; key trùng với nội dung khác trả 409; thiếu key trả 422; cache cũ được nâng cấp ổn định; timestamp +07:00 quy về UTC; retention xóa event/receipt cũ và giữ đúng biên 90 ngày. Luồng đăng nhập kiểm tra CSRF, phân quyền trẻ, khóa sau 5 lần sai và thu hồi phiên khi đổi mật khẩu.

Cần nghiệm thu thực tế: mở parent/child trên hai phiên trình duyệt; kiểm tra nút duyệt và lịch sử luật; dừng/bật server khi Agent đang chạy; kiểm tra reconnect không tăng trùng thời gian. Chưa kiểm chứng giao diện desktop/mobile hoặc chạy Windows liên tục một giờ trong đợt này.

## Checklist thiết bị còn lại

1. Sửa policy trên dashboard và tải lại trang.
2. Gửi yêu cầu từ child view, duyệt ở dashboard.
3. Chạy Agent `--once`, kiểm tra trạng thái online và event mới.
4. Dừng server, chạy Agent để tạo cache offline; bật server và xác nhận cache được gửi.
5. Xác nhận Agent không tạo ảnh, keylog, URL đầy đủ hoặc tiêu đề cửa sổ.

