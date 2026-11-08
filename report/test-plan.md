# Kế hoạch kiểm thử

## Tự động

Chạy `python -m pytest -q`. Bộ test kiểm tra:

1. Health check và hai giao diện HTML.
2. Chuẩn hóa policy, tên miền an toàn luôn thắng rule chặn.
3. Trẻ gửi yêu cầu, phụ huynh duyệt và cộng thời gian trong ngày.
4. Agent bị từ chối khi token sai; heartbeat, lấy policy và gửi event khi token đúng.
5. Dữ liệu yêu cầu không hợp lệ trả HTTP 422.

## Thủ công

1. Sửa policy trên dashboard và tải lại trang.
2. Gửi yêu cầu từ child view, duyệt ở dashboard.
3. Chạy Agent `--once`, kiểm tra trạng thái online và event mới.
4. Dừng server, chạy Agent để tạo cache offline; bật server và xác nhận cache được gửi.
5. Xác nhận Agent không tạo ảnh, keylog, URL đầy đủ hoặc tiêu đề cửa sổ.

