# Kiểm thử và nghiệm thu

## Tự động

Từ thư mục gốc chạy:

~~~powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run-tests.ps1
~~~

Ngày 02/12/2026: 251 test đạt, một cảnh báo deprecation TestClient/httpx. Test dùng DB tạm, adapter giả và DNS upstream giả; không khóa hoặc đóng ứng dụng thật, không đổi DNS adapter.

Phạm vi: auth/role/CSRF/throttle; policy/weekly slots/UTC+7; active-time, idle/lock/gián đoạn và counter/grace/rollback qua restart; HMAC/version/offline; app hash và DNS; event bảy trường/idempotency; retention/xóa/ACK; AES-GCM/DPAPI/tamper; TLS/pinning trước credential; access/refresh/replay; WSS/command ACK; nhiều hồ sơ/thiết bị; admin, khôi phục và export.

Browser QA đã chạy trên DB demo tạm: desktop dashboard, lưu lịch 336 ô, báo cáo và child view ở 390px; không thấy lỗi console hoặc tràn ngang toàn trang. Chưa chạy UI tray/enforcement thật.

Các test workflow mới bao gồm chuẩn hóa/miền dài, ngoại lệ DNS theo phạm vi, SHA-256 application, grant/deny/idempotency/concurrency, retry gửi, stale version, danh sách allow đầy rollback, IDOR/lọc/phân trang, migration dữ liệu cũ và cascade receipt. Browser QA cho cùng luồng đã chạy trên DB tạm; xem request-workflow.md.

## Lab Windows bắt buộc trước khi nghiệm thu

Đã có lượt smoke test trực tiếp trên máy hiện tại theo yêu cầu người dùng, gồm một lần khóa có xác nhận, adapter đóng ứng dụng mẫu, Agent foreground/policy/report và DNS port 53. Xem host-acceptance-2026-11-26.md; lượt này chưa thay các phép đo đầy đủ bên dưới. Service SYSTEM vẫn chưa cài; tài khoản Windows lab OGKLab đã được tạo, chưa có kết quả nghiệm thu phiên Service/tray dưới tài khoản đó.

Chuẩn bị thư mục bằng chứng bằng `powershell -ExecutionPolicy Bypass -File .\scripts\prepare-acceptance.ps1`. Script chỉ đọc môi trường và tạo `preflight.json`/`acceptance.json`; giữ nguyên 27 ca NOT_RUN và tổng thể NOT_ACCEPTED. Mỗi lần tạo thư mục mới, không ghi đè bằng chứng cũ. Mẫu đo cần điền số liệu và evidence sau khi thực hiện, không dùng kết quả prepare làm bằng chứng đã chạy.

Preflight ngày 26/11/2026 trên máy hiện tại: Service OGK chưa cài, thư mục code/cache SYSTEM và ACL chưa cài để kiểm tra. Đây không phải kết quả nghiệm thu Service. Không tự cài hoặc bật enforcement trên máy làm việc trong lần kiểm tra này.

Dùng máy/VM được phép, không dùng dữ liệu trẻ thật. Ghi phiên bản Windows, Python, commit, giờ bắt đầu/kết thúc và kết quả thực đo. Giữ bí mật token, PIN, mã ghép và khóa trong mọi bằng chứng.

| Ca | Cách kiểm tra | Điều kiện đạt | Hiện tại |
|---|---|---|---|
| F1-01 | Chạy Agent preview một giờ; đối chiếu đồng hồ độc lập, xen kẽ active/idle | Sai số ≤±30 giây/giờ; idle ≥300 giây và Win+L không tính | Chưa đo |
| F1-02 | Kiểm tra sleep/resume và restart | Không cộng gián đoạn; quota/grace không reset | Restart giữa grace đã đo ở preview; sleep/resume chưa đo |
| F1-03 | Đặt quota để đi qua 10/5/1 phút và hết giờ | Cảnh báo rõ; hết quota grace 60 giây rồi khóa một lần | Preview quota 181 giây/grace 60,329 giây; có cảnh báo 1 và thử ngưỡng 10/5 qua policy; chưa khóa tự động |
| F1-04 | Bật opt-in, chuyển sang ô lịch cấm | Thông báo và khóa trong ≤5 giây | Chưa đo |
| F1-05 | Sửa policy khi Agent chạy | Nhận luật mới ≤60 giây, hiện người đặt/lý do | Chưa đo |
| F1-06 | Offline, restart và giả lập rollback trong VM | Không cấp thêm quota; fail-open đúng hạn/boot; audit rollback không trùng | Chưa đo |
| F1-07 | Gán SHA-256 hai ứng dụng vào Học tập/Trò chơi; học không giới hạn riêng, chơi 1 phút; offline/restart | Hai counter độc lập; hết nhóm có lý do/người đặt và delay 5 giây khi opt-in; sync không trùng, vẫn theo quota/lịch chung | Chưa đo Windows; adapter giả đã kiểm tra |
| F1-08 | Giao nhiệm vụ, trẻ gửi hoàn thành, phụ huynh duyệt hai lần/đồng thời | Chỉ cộng thưởng một lần vào ngày duyệt; có phản hồi/audit; trẻ không tự thưởng | Browser demo và test API đạt; nhóm cần ghi bằng chứng riêng |
| UI-01 | Quan sát tray, mở/đóng UI và kiểm heartbeat | Icon luôn thấy khi Agent chạy; mất UI/tray thì enforcement tắt | Chưa đo |
| UI-02 | Các vai trò trên điện thoại, bàn phím, reduced-motion; mất mạng và bản nháp | Không tràn toàn trang; điều hướng được; phản hồi rõ; không mất bản nháp do polling | Cần nhóm kiểm tra các màn hình/thiết bị thực |
| UI-03 | Operator duyệt manifest trường học/111/dịch vụ khẩn cấp; thử rule chặn trùng | Miền an toàn vẫn cho phép; dùng khóa Windows chuẩn, không can thiệp chức năng khẩn cấp OS | Chưa có manifest địa chỉ thực do nhóm duyệt |
| F2-01 | Executable lab vô hại, đổi tên nhưng giữ hash | Rule vẫn nhận; allow thắng block; cảnh báo trước 5 giây | Chưa đo |
| F2-02 | Kiểm tra protected process, owner và PID đổi | Không đóng process ngoài quyền/phạm vi | Chưa đo |
| F2-03 | Cấu hình DNS adapter VM, thử miền được duyệt 50 chặn/20 cho phép | Kết quả đúng luật/allowlist; lưu bảng từng miền | Chưa đo |
| F2-04 | Browser qua proxy; Google/YouTube; thử DoH riêng | SafeSearch đúng trong phạm vi; ghi giới hạn; hoàn nguyên adapter trước khi tắt proxy | Chưa đo |
| F3-01 | Tạo sự kiện, mất phản hồi, reconnect/restart | Không tăng trùng; report parent/child giống nhau | Chưa đo |
| F3-02 | Xóa hồ sơ khi Agent online rồi offline, restart và reconnect | Xóa server; cache/credential bị xóa; ACK không trùng; không tự seed lại | Chưa đo |
| F3-03 | Chọn Hôm nay/7/28/84 ngày ở hai vai trò; đổi hồ sơ, thiết bị, luật và nhiệm vụ | Tổng ngày/tuần/top/bị chặn khớp; export đúng phạm vi; trẻ xem audit đúng hồ sơ, có phân trang | Test API và browser demo đạt; nhóm cần bằng chứng riêng |
| F4-01 | Enrollment hai thiết bị, refresh qua 15 phút, thu hồi | Token cũ không đọc được; đúng thiết bị; offline được giải thích | Chưa đo |
| F4-02 | WSS lock/unlock/+15, gửi lại mã, mất ACK | Thực thi/preview đúng một lần; +15 không cộng trùng; unlock không bỏ qua quota | Chưa đo |
| F5-01 | Hai máy LAN TLS, CA/pin/tên máy đúng và sai | Sai bị từ chối trước credential; HTTP LAN bị từ chối | Chưa đo |
| F5-02 | Parent/child/admin trên các phiên browser riêng | Không vượt quyền; CSRF/throttle; đổi/khôi phục thu hồi phiên | Chưa đo |
| SVC-01 | Cài trên VM, tài khoản trẻ tiêu chuẩn, kiểm tra Services/SCM/recovery | LocalSystem, code/cache không cho trẻ ghi, UI không đọc credential | Chưa đo |
| SVC-02 | Đóng/treo tray rồi restart Service cùng UI | Worker và proxy dừng khi mất UI, không thu thập ẩn; khởi động lại minh bạch | Chưa đo |
| SVC-03 | Lệnh khóa WSS qua IPC, giả ACK sai ID/token/Origin | Chỉ gọi khóa trong phiên user, đúng ACK, tổng độ trễ <5 giây | Chưa đo |
| F5-03 | Đọc SQLite thô và sửa ciphertext trên bản sao | Trường nhạy cảm không plaintext; sửa bị từ chối; bảo toàn DB/khóa gốc | Chưa đo |
| F5-04 | Bật TOTP bằng tài khoản lab; mã đúng/sai/dùng lại, hai phiên đồng thời, mất điện thoại | Khóa TOTP mã hóa, không vào log; mã dùng một lần; throttle; khôi phục thu hồi phiên và cho thiết lập lại | RFC vectors và test API đạt; chưa nhập secret thật qua UI |

Chạy preview trước; chỉ bật cờ enforcement sau khi đã lưu công việc trong VM lab. Không chạy test lùi đồng hồ trên máy làm việc. Không đưa key/credential vào ảnh bằng chứng.

## Khoảng trống kiến trúc

Ca F2-03/F2-04 có công cụ `measure-dns.ps1` hỗ trợ thu số liệu DNS qua UDP/TCP và CNAME SafeSearch. Resolver đối chứng không trả lời được được đánh dấu INCONCLUSIVE, không được dùng để chứng minh đạt tỷ lệ chặn. Thực thi hiện có chỉ dùng fixture/resolver loopback tổng hợp; vẫn cần DNS/browser/adapter VM thực. Xem domain-test-data.md để chuẩn bị CSV và IP resolver được phép dùng.

Đã có code Service/SYSTEM/tray/IPC cùng installer ACL, có test lifecycle với worker giả và runtime smoke. Chưa chạy SCM dưới SYSTEM, kiểm tra effective access/recovery, độ trễ khóa qua IPC hoặc chống giả lập sensor cùng user. Chạy các ca bổ sung trong windows-service.md trước khi đánh dấu đạt kiến trúc.

Mẫu biên bản mỗi ca: mã ca; commit; môi trường; cấu hình đã che bí mật; bước thực hiện; số đo; Đạt/Không đạt; đường dẫn bằng chứng; người kiểm tra; ghi chú. Chỉ đánh dấu hoàn tất tiêu chí khi cả test tự động và phép đo liên quan đạt.

