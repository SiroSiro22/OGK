# Giao diện và đồng hồ — 27/11/2026

## Đã triển khai

- Dashboard và góc trẻ có đồng hồ giờ/phút/giây, thanh quota, trạng thái Agent và nút cập nhật. Backend trả số giây chính xác từ sự kiện đã ghi nhận, theo hồ sơ và ngày UTC+7; không làm tròn về phút trước khi tính.
- Poll mỗi 5 giây khi trang hiển thị, timeout 8 giây. Ước tính cục bộ chỉ chạy khi Agent đang hoạt động và trong lịch; không trừ giờ từ việc mở web. Quota dùng nhiều thiết bị tiếp tục theo cách cộng thời lượng hiện tại của server.
- Sau 15 giây không có mẫu mới, hoặc tại biên nửa giờ/ngày, ngừng ước tính. Nghỉ, khóa, offline hoặc tải thất bại có giải thích. Nhịp poll không đặt lại đồng hồ khi Agent chưa gửi batch sử dụng tiếp theo. Thay policy/ngày/hồ sơ lấy bản server mới. Dữ liệu được đồng bộ lại có thể hiệu chỉnh con số ước tính; đây không phải bộ đếm dùng để khóa máy.
- Endpoint read-only, không thêm usage/audit, không trả token hoặc tên ứng dụng; cùng quy tắc ownership của báo cáo. Trẻ chỉ được GET thời gian của mình; không xem hồ sơ khác hoặc gọi thao tác ghi.
- Thanh kéo quota đồng bộ ô nhập số và trạng thái bản nháp; không tự lưu. Khi nạp policy mới, thanh kéo cũng cập nhật.
- Nút đầu trang sau 400px, chuyển focus về thương hiệu; thanh tiến độ cuộn; hiệu ứng nhấn bằng chuột/bàn phím, hover, focus nổi bật, nút tải và banner mất mạng. Scrollbar các bảng dài dễ nhận ra.
- Có tắt hoạt hình theo cài đặt người dùng hoặc hệ thống; nội dung vẫn dùng được khi không có hiệu ứng. Chỉ CSS/JS/SVG nội bộ và font hệ thống, không có thư viện/CDN/analytics mới.

## Kiểm tra

201 test Python đạt (7 ca mới cho số giây, không phát sinh usage từ page view, idle/offline/stale heartbeat, hết quota, biên ngày/lịch và phân quyền). 5 test JavaScript kiểm tra chạy/dừng, giới hạn 15 giây, nhiều thiết bị, hết quota và giữ nhịp qua các lần poll.

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run-tests.ps1
```

Script chạy cả test JavaScript khi có Node.js 18+; thiếu Node thì thông báo bỏ qua phần đó. Chạy ứng dụng không yêu cầu Node. Có thể chạy riêng `node --test tests/countdown.test.cjs`.

Browser QA dùng DB demo tách biệt ở cổng 8769, không dùng DB gia đình đang chạy: đăng nhập, dashboard, góc trẻ, đồng hồ tạm dừng khi chưa có Agent; cuộn tới form và nút về đầu trang đưa scroll về 0/focus về brand; không thấy lỗi console. Kiểm tra thêm thanh kéo bằng phím mũi tên: 120 → 121 đồng bộ ô nhập và nhãn; bấm lưu ghi policy phiên bản 2 trên DB demo. Đã quan sát trang không tràn ngang với viewport thực tế khoảng 486px. Công cụ override 390px không cung cấp đúng kích thước và chụp màn hình lỗi trong lượt này, nên không ghi nhận 390px là đã đạt ở lượt mới.

## Nghiệm thu còn lại

Phần hiển thị không thay các ca Service SYSTEM/ACL/tray, khóa thực do quota/lịch, idle 300 giây/sleep, đo một giờ và DNS adapter/browser/LAN. Xem `test-plan.md` và biên bản native ngày 26/11. Không đánh dấu toàn bộ đồ án hoàn tất chỉ từ các test tự động hoặc giao diện.
