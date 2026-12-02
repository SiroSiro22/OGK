# Trạng thái tích hợp — 02/12/2026

Bản chính: thư mục gốc Mạng máy tính, nhánh siro-feature-1. Không mở rộng các bản trong MMT. Đây là bản lab có các luồng tích hợp; chưa có đủ bằng chứng nghiệm thu toàn bộ rubric.

| Nhóm | Đã triển khai | Còn cần nghiệm thu/triển khai |
|---|---|---|
| NT1–NT6 | UI minh bạch, tray icon, tự dừng nếu mất tray, dữ liệu tối thiểu, lý do/người đặt, yêu cầu hai chiều, báo cáo/audit chung | Kiểm tra tray và thông báo trong phiên Windows thực; đánh giá khả dụng với người dùng lab |
| F1 | Active-time, idle/desktop sensor, lịch 7×48 UTC+7, quota, cảnh báo, grace/restart, rollback, signed policy/offline, LockWorkStation opt-in | Win+L/idle/sleep; đo ±30 giây/giờ, khóa ngoài lịch ≤5 giây, policy ≤60 giây và cảnh báo/grace trên máy thật |
| F2 | Rule SHA-256, allow ưu tiên, delay/protected-process, DNS UDP/TCP, SafeSearch, fixture 200 miền, test 50/20 tổng hợp | Ứng dụng và adapter/browser Windows thật, bộ miền lab được duyệt; proxy không chống DoH/DoT/VPN |
| F3 | Event v2 đúng bảy trường, receipt chống trùng, báo cáo/export tổng hợp JSON, retention 90 ngày, xóa server/cache và ACK | Kiểm tra online/offline qua restart thực, retention dài hạn, backup/snapshot ngoài phạm vi xóa logic |
| F4 | Enrollment kèm fingerprint ngẫu nhiên, token rotation/revoke, n trẻ/m thiết bị, WSS, heartbeat 60 giây, batch event, audit IP; code Service SYSTEM + tray/IPC và installer ACL; ownership nhiều tài khoản phụ huynh | Nghiệm thu SCM SYSTEM, ACL/effective access, recovery và latency thật; chống giả lập sensor cùng user chưa chứng minh; chưa chia sẻ một gia đình giữa nhiều phụ huynh |
| F5 | TLS/hostname/CA/pinning, AES-GCM + DPAPI, session/CSRF pre-login/throttle, admin giới hạn, đổi/khôi phục mật khẩu/PIN | Triển khai trust/firewall và kiểm thử bảo mật LAN; DPAPI current-user không bảo vệ khỏi chương trình chạy cùng tài khoản |

## Bằng chứng đã có

- Thay đổi theo yêu cầu sử dụng ngày 02/12: bỏ khóa đăng nhập 5 lần sai/15 phút và bỏ đọc counter khóa cũ; sai trả 401, đúng được thử ngay. CSRF, TOTP/replay và rate limit lưu lượng chung vẫn giữ. Phần khóa tạm của F5 hiện là sai khác có chủ đích so với đề, không được đánh dấu đạt tiêu chí đó.

- 02/12: triển khai ngân sách nhóm SHA-256, nhiệm vụ thưởng một lần, báo cáo hôm nay/4/12 tuần, audit đầy đủ theo hồ sơ và TOTP có replay/throttle/recovery. Browser demo xác nhận giao → trẻ hoàn thành → duyệt thưởng, remaining 88 → 103 phút; lưu budget 45 phút và xem báo cáo 28 ngày. Có test migration/retention/xóa cho dữ liệu mới. Xem advanced-completion.md và team-acceptance.md; đây không phải nghiệm thu Windows/SCM/LAN.

- 01/12: sửa tên/tuổi bé và tên thiết bị có revision, transaction, retry không trùng, audit đúng owner và migration DB cũ. Tách template quản lý/thiết bị/onboarding; thêm mục lục và bảo vệ bản nháp khi rời trang. Tổng 223 ca Python và 5 ca JavaScript đạt; xem workspace-management.md cho cách chạy và phạm vi browser QA.

- Giao diện 27/11: đồng hồ riêng theo hồ sơ có endpoint số giây/quota read-only, phân quyền parent/child, ước tính có hạn hiệu lực và dừng khi mất kết nối/nghỉ. Có thanh kéo quota, nút về đầu trang, hiệu ứng nhấn/cuộn/focus và reduced-motion. 7 ca Python mới và 5 ca JavaScript đạt; xem ui-interactions.md cho giới hạn và browser QA.

- Cập nhật Service: UI bỏ quota/lệnh khóa chờ khi mất IPC, từ chối action/metadata sai và không khóa theo kết nối cũ. Có test listener IPC thật bị ngắt, idle không đọc foreground, repair mã ghép nguyên tử giữ cache/key và không mặc định child 1. Installer/runtime/helper được parse trên PowerShell 5.1; runtime tách biệt đã xác minh native dependencies. Mã ghép có thể nhập sau bước cài dependency; có helper sửa mã khi Service dừng. Tài khoản OGKLab đã tồn tại, nhưng chưa có kết quả SCM/SYSTEM/ACL trong phiên lab để đánh dấu đạt.

- Lượt preview Windows bổ sung: quota ba phút vào grace ở 181 giây; grace đo 60,329 giây; restart giữ nguyên grace/counter và không phát lại cảnh báo một phút. Ngưỡng 10/5 được kiểm qua các thay đổi quota riêng, lịch cấm có quyết định preview. Không tăng tốc clock, không tự khóa thêm; chưa thay phép đo một giờ hoặc nghiệm thu khóa do policy. Chi tiết và đường dẫn JSON trong host-acceptance-2026-11-26.md.

- Kiểm tra trực tiếp trên Windows hiện tại: Agent 48 giây/server 45 giây sau khoảng 50 giây, policy version mới tới sau 6,56 giây, báo cáo parent/child khớp; native adapter đóng đúng ứng dụng mẫu sau 5,015 giây và khóa màn hình một lần có xác nhận. DNS cổng 53 UDP/TCP và CNAME SafeSearch được thử thật; đã sửa forwarding với upstream không đáp TCP. Xem host-acceptance-2026-11-26.md để phân biệt smoke test với các tiêu chí còn chưa đo. Tài khoản OGKLab hiện đã có; SCM/SYSTEM và tray trong phiên đó chưa được nghiệm thu.

- 251 test pytest đạt trên Python 3.11/Windows. Có một cảnh báo deprecation TestClient/httpx.
- Adapter giả cho khóa/đóng tiến trình; không thực thi những thao tác này trên máy hiện tại.
- TLS và WSS có listener thật trên loopback trong test, CA/pin sai không gửi credential.
- AES-GCM kiểm tra nonce/AAD/tamper, cache cũ và DPAPI roundtrip; server kiểm tra ciphertext và từ chối sửa.
- Test credential rotation/replay, cleanup token ít quyền qua rotation, phân quyền parent/child/admin, CSRF và xóa.
- Browser QA với DB tạm: đăng nhập, dashboard, lưu ma trận 336 ô, báo cáo; trang trẻ 390px không tràn ngang toàn trang, tiếng Việt đọc được, không thấy console error.
- pip-audit requirements ngày 25/11/2026: 0 package có lỗ hổng đã biết tại thời điểm kiểm tra.

- Test mới xác nhận Service control host chưa tạo worker khi chưa có tray, dừng khi mất UI, ACK khóa đúng ID, IPC token/Origin/replay/body cap và không đưa credential vào UI. Worker test giả, không chạy SCM/SYSTEM thật.
- Sửa lỗi rotation làm mất UI/lock adapter, khai báo Windows HWND đúng x64; audit IP mã hóa lấy từ peer, query child có scope và batch event transaction/chống trùng.
- Có check-lab chỉ đọc và runtime smoke Tcl/native service dependencies; xem windows-service.md.
- Runtime tách biệt đã tạo và kiểm tra thành công Tcl/native service/crypto/tray, pip check đạt; không cài SCM hoặc thay ACL/DNS/firewall của máy hiện tại. Đã sửa lỗi encoding PowerShell 5.1 với đường dẫn tiếng Việt.
- Quota cho phép ca lab ba phút; queue có retention 90 ngày. Có rate limit peer trong RAM và miễn chặn operator không gỡ được từ policy dashboard.

## Yêu cầu và quyết định — cập nhật 26/11

Duyệt báo chặn nhầm đã nối với thay đổi policy DNS/hash thật, phản hồi và audit trong cùng transaction. Có chống gửi/duyệt trùng, grant đồng thời, expected_version để tránh ghi đè luật, GET feed có scope/lọc/phân trang và cập nhật UI 5 giây giữ bản nháp. Yêu cầu cũ được duyệt nhưng chưa sửa luật cần parent áp dụng lại; không tự cấp thêm giờ cũ.

Browser QA trên DB tạm đã kiểm tra miền ra khỏi danh sách chặn/được thêm allow và cập nhật sang trang trẻ, grant, deny, hash allow, stale form 409 và giữ bản nháp. Xem request-workflow.md. Test import dùng DB tạm để không migrate/seed DB đang chạy của người dùng.

Bổ sung hộp xác nhận bỏ chặn + checkbox áp dụng cho bé khác, ownership/transaction/idempotency cho toàn bộ lựa chọn, avatar theo hồ sơ, feed/thông báo gia đình và trạng thái Agent theo phút/giờ/ngày. Test Agent gắn hồ sơ thứ hai gửi 120 giây làm giảm riêng quota bé đó; heartbeat không bị cộng lại vào usage. Đã tái hiện dashboard 500 khi template mới chạy trên process cũ, thêm fallback và xác nhận trang đang mở hoạt động lại; có test bỏ context mới để chống hồi quy.

Có công cụ đo F2 với proxy + resolver đối chứng, đếm 50/20, ≥95%, false-positive giáo dục và CNAME SafeSearch trên cả UDP/TCP. Test loopback có trao đổi DNS wire thực với fixture an toàn; NXDOMAIN/timeout từ baseline ghi INCONCLUSIVE, không tạo kết quả đạt giả. Kết quả có scope CONTROLLED_LAB/RESOLVER_PROBE và luôn windows_acceptance=false; browser/adapter VM vẫn chưa nghiệm thu.

Browser QA DB tạm cổng 8769: hủy rồi duyệt domain cho hai bé, kiểm tra cả hai có safe_domains mới, đổi avatar, hiện thông báo góc và viewport 390px không tràn ngang; không thấy console error. Chưa thử khóa/DNS Windows thật; các thao tác QA policy không kết nối Agent thực.

## Giới hạn triển khai

Đã có công cụ xuất bản ZIP code theo commit với manifest SHA-256 từng file; không lấy DB/cache/khóa hoặc file chưa commit. Máy lab không cần Git để kiểm tra file nguồn và giữ commit trong biên bản. Setup nhận Python x64 cài theo user/Program Files/PATH; đã kiểm tra cú pháp và dò Python trên Windows PowerShell 5.1 mà không cài lại thư viện. Người dùng xác nhận có máy Windows lab riêng và sẽ chạy lệnh rồi gửi kết quả; chưa có preflight hoặc số đo từ máy lab đó.

Đã bổ sung snapshot audit trước/sau cho avatar, profile tài khoản, credential/recovery revision, enrollment/rotation/revoke, policy khi cộng giờ và ACK; không ghi bí mật/hash verifier hoặc sao chép số điện thoại. Thu hồi cũng hủy mã ghép đang chờ; CLI recovery parent vô hiệu mã khôi phục cũ. Snapshot lịch sử thiếu dữ liệu không được dựng lại. Có test migration revision, chống lặp ACK và mã ghép sau revoke.

Có manifest miễn chặn riêng cho trường học/dịch vụ khẩn cấp, kiểm tra cấu trúc trước startup; fixture không được tính là tên miền thực đã cấu hình. Chưa có manifest trường học/dịch vụ thực do operator duyệt trên máy này. Script prepare-acceptance chỉ tạo mẫu 27 ca NOT_RUN; các phép đo native foreground sau đó được ghi riêng trong biên bản host. Chưa có kết quả SCM/SYSTEM hoặc ACL thực tế để đánh dấu đạt.

Đăng ký phụ huynh có thông tin hồ sơ, consent, mã khôi phục dùng một lần, sửa thông tin riêng và thu hồi phiên đúng chủ tài khoản. Có test hai gia đình không đọc/sửa chéo, đăng ký/khôi phục đồng thời và migration DB/phiên cũ. Người đặt policy/lệnh/thông báo Agent lấy từ chủ tài khoản thực. Email/SMS xác minh chưa cấu hình; xóa tài khoản parent và mời thêm người cùng quản lý chưa có giao diện.

UI dùng font hệ thống, icon/SVG nội bộ, mèo/cún động có nút tạm dừng và reduced-motion; lời chào hiển thị tên và phút còn lại theo feed hiện có. Browser QA trên DB tạm xác nhận trang đăng ký, đăng nhập, thông tin tài khoản, khôi phục và lời chào trẻ; màn hình nhỏ không tràn ngang, không thấy console error. Quy trình tạo/đổi credential được kiểm tra bằng TestClient trên DB tạm; QA trình duyệt không thay credential người dùng.

Server mặc định loopback, preview mặc định. LAN là opt-in, cần TLS và đổi mật khẩu mặc định parent/admin; thiết bị LAN phải enrollment. Không tự cài trust root, đổi DNS adapter hoặc firewall.

Cache đã xác minh dùng tối đa 72 giờ trong cùng boot; hết hạn/sai chữ ký/reboot offline fail-open. Offline không thu hồi tức thời. Đổi khóa DPAPI/tài khoản/máy có thể làm mất khả năng giải mã; cần giữ DB cùng khóa. Dữ liệu metadata và hash verifier không được mã hóa toàn file.

Endpoint sự kiện cũ còn để tương thích lab; Agent mới dùng v2 và diagnostics riêng. Unlock chỉ gỡ cờ khóa thủ công, không đăng nhập Windows hoặc bỏ qua luật. Lệnh hết hạn hai phút; grant cộng một lần ở server ngay khi tạo.

Các phép đo chưa chạy ghi **Chưa đo**, không ghi Đạt. Dùng [test-plan.md](test-plan.md) để lưu bằng chứng trước khi kết luận hoàn tất đồ án.
