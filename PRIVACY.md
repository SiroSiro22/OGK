# PRIVACY — Bản kê dữ liệu lab

OGK dùng cho lab có đồng thuận, chưa nghiệm thu triển khai với dữ liệu trẻ thật. Phụ huynh và trẻ xem cùng nguồn luật/báo cáo; Agent hiển thị cửa sổ và tray icon khi chạy.

| Dữ liệu | Mục đích | Lưu giữ/quyền đọc |
|---|---|---|
| Họ tên, email, điện thoại tùy chọn và vai trò phụ huynh; thời điểm đồng thuận | Đăng ký tài khoản và xác định gia đình sở hữu | Đến khi operator xóa tài khoản; chính phụ huynh xem/sửa thông tin của mình |
| Hash mã khôi phục ngẫu nhiên | Đặt lại mật khẩu khi quên | Đến khi dùng/tạo lại; chỉ hiển thị mã gốc một lần, không ghi mã vào audit |
| Secret TOTP và counter mã đã dùng | Xác thực hai bước và chống replay | Secret mã hóa tới khi tắt/khôi phục; seed chờ hết hiệu lực sau 10 phút; chỉ server kiểm tra, status không xuất lại secret |
| Tên/hướng dẫn nhiệm vụ, số phút thưởng, trạng thái và lời nhắn chủ động nhập | Giao việc, phản hồi hai chiều và cộng thưởng đúng một lần | 90 ngày hoặc tới khi xóa hồ sơ; phụ huynh sở hữu và đúng hồ sơ trẻ |
| Khóa chống trùng tạo nhiệm vụ đã băm theo tài khoản | Retry không tạo hai nhiệm vụ | Cùng vòng đời nhiệm vụ; không có quyền đăng nhập hoặc gọi Agent |
| Nhóm ứng dụng và ngân sách do phụ huynh đặt | Hai bộ đếm độc lập, giải thích hạn chế nhóm | Theo policy và audit 90 ngày; phụ huynh và trẻ xem cùng luật |
| Device/child ID, ngày UTC+7, nhóm và số giây tích lũy | Đồng bộ counter nhóm bằng max, tổng hợp nhiều thiết bị | Tối đa 90 ngày, xóa cùng hồ sơ/cache; phụ huynh và trẻ đúng hồ sơ xem tổng hợp |
| Revision thông tin tài khoản, mật khẩu/PIN/token và mã khôi phục | Giải thích thay đổi trước/sau mà không ghi bí mật vào audit | Revision hiện tại tới khi xóa tài khoản/thiết bị; bản audit tối đa 90 ngày |
| Hồ sơ, tuổi, child/device ID và quan hệ | Ghép thiết bị, phân quyền | Tới khi xóa; parent và trẻ đúng hồ sơ |
| Quota, lịch, rule, lý do/người đặt | Minh bạch và thực thi | Policy hiện tại; lịch sử tối đa 90 ngày |
| Sự kiện tối thiểu | Báo cáo sử dụng | Tối đa 90 ngày; parent và trẻ đúng hồ sơ |
| Yêu cầu và phản hồi | Thêm giờ/báo chặn nhầm | Tối đa 90 ngày; parent và trẻ đúng hồ sơ |
| Loại đối tượng yêu cầu, kết quả áp luật, fingerprint quyết định | Phân biệt domain/app, giải thích thay đổi thật và tránh duyệt hai lần | Theo yêu cầu, tối đa 90 ngày; resolution văn bản được AES-GCM bảo vệ |
| Receipt gửi yêu cầu: child ID, mã ngẫu nhiên, request ID, hash payload | Retry mất ACK và chống tạo yêu cầu trùng | Xóa cascade cùng request/retention/hồ sơ; không chứa bản sao lý do |
| Audit/diagnostics/command ACK, IP nguồn | Giải thích ai/lúc nào/từ đâu thay luật, chống trùng, xử lý lỗi | Tối đa 90 ngày; không chứa mật khẩu/PIN/token gốc |
| Hash mật khẩu/PIN, session, access/refresh/cleanup token | Xác thực | Theo thời hạn/thu hồi; không hiển thị credential |
| Fingerprint cài đặt dạng ngẫu nhiên/hash, mã ghép và hash IP trong throttle | Ghép một lần, giới hạn thử sai | Mã ghép 10 phút; throttle dọn sau cửa sổ kiểm soát |
| Receipt xóa tối thiểu | Giao lệnh xóa/ACK offline | Pending tới reconnect; hoàn tất giữ tối đa 90 ngày |

## Dữ liệu sự kiện

Agent mới gửi event v2 đúng bảy trường: ts, device_id, child_id, type, subject, duration_sec, policy_id. Idempotency key nằm ngoài event. Các loại nghiệp vụ: app_start, app_stop, domain_query, blocked_app, blocked_domain, quota_warning, locked, unlock_request, override_granted. Chỉ app_stop mang khoảng active-time; server ánh xạ sang app_usage nội bộ để báo cáo tương thích.

Đồng bộ nghiệp vụ theo lô tối đa 50 envelope trong một transaction; key trùng cùng nội dung không cộng lại, xung đột rollback cả lô. Heartbeat 60 giây mang quota đã dùng/version; các trường này nằm ngoài schema sự kiện.

Subject ứng dụng chỉ là tên executable, không có đường dẫn. DNS rút gọn hai nhãn cuối và lấy mẫu tối đa một lượt/miền/loại/phút, không phải tổng truy vấn; chưa dùng Public Suffix List nên co.uk có thể bị gộp. Query thô chỉ xử lý trong RAM, không lưu raw packet; logger DNS đã tắt. Diagnostic agent_started/preview_notice/clock_rollback đi endpoint riêng, không thêm trường vào event.

Endpoint sự kiện cũ vẫn phục vụ tương thích lab. Không thu URL đầy đủ/query string, tiêu đề cửa sổ, phím bấm, nội dung trang/tin nhắn/tài liệu, ảnh màn hình, danh bạ. Hash executable được tính cục bộ; đường dẫn chỉ dùng kiểm tra an toàn, không gửi server.

## Xác thực và quyền

Mỗi tài khoản parent quản lý hồ sơ/thiết bị của gia đình mình. Query dashboard, policy, báo cáo, yêu cầu, audit, lệnh và receipt xóa được giới hạn theo chủ sở hữu. Trẻ chỉ đọc/gửi yêu cầu cho hồ sơ của mình. Admin chỉ thấy số liệu vận hành tổng hợp, không có quyền đọc hồ sơ/báo cáo. Dữ liệu trước nâng cấp được gán cho tài khoản demo; chưa có chia sẻ quyền giữa hai phụ huynh.

Đăng ký có xác nhận đồng thuận; điện thoại là tùy chọn. Bản lab không gửi email/SMS và không tuyên bố đã xác minh email hoặc danh tính người giám hộ. Khôi phục cần email và mã ngẫu nhiên 128 bit dùng một lần, chỉ lưu SHA-256; sau khôi phục cấp mã mới và thu hồi các phiên đúng tài khoản. Có CSRF, kiểm tra Origin, giới hạn 5 lần/15 phút theo hash IP riêng cho đăng ký/khôi phục/tạo mã. Khi mất cả mật khẩu và mã, CLI yêu cầu quyền cục bộ. Xóa hồ sơ trẻ không xóa tài khoản phụ huynh; việc xóa tài khoản phụ huynh hiện cần operator hỗ trợ.

Mật khẩu/PIN dùng scrypt với salt; session 12 giờ lưu hash, cookie HttpOnly/SameSite và Secure khi HTTPS. Có CSRF cả trước đăng nhập, giới hạn lưu lượng chung và throttle cho đổi mật khẩu/ghép thiết bị, đổi/khôi phục thu hồi phiên và ghi audit. Đăng nhập không còn tạm khóa theo số lần sai và không lưu counter thử sai mới cho mục đích đó. CLI khôi phục đòi quyền truy cập cục bộ; không nhận mật khẩu qua argv.

Audit thông tin phụ huynh ghi tên/quan hệ trước-sau và revision; điện thoại chỉ ghi trạng thái đã cấu hình, không sao chép số điện thoại. Audit tài khoản chỉ chủ tài khoản xem, không đưa vào feed của trẻ. Bí mật xác thực và hash verifier không đi vào snapshot; thay bằng revision, thời hạn và trạng thái cấp/thu hồi. CLI khôi phục parent vô hiệu mã khôi phục cũ; thu hồi thiết bị hủy cả mã ghép chưa dùng. Audit lịch sử thiếu snapshot không được điền lại bằng suy đoán.

Thiết bị enrollment nhận access 15 phút, refresh 30 ngày xoay một lần dùng, policy signing key và cleanup token riêng. Server lưu hash token; policy key được dẫn xuất từ khóa server được DPAPI bảo vệ. Cleanup token chỉ đọc lệnh xóa/ACK, không đọc policy/hoạt động. Thu hồi offline không tức thời.

## Mã hóa và truyền tải

- Mặc định loopback HTTP. LAN opt-in bắt buộc HTTPS/WSS và enrollment; cấm mật khẩu mặc định parent/admin.
- Agent kiểm tra CA/tên máy, TLS tối thiểu 1.2 và SHA-256 pin trước khi gửi credential; không theo redirect.
- Queue, credential và state cache Agent mã hóa AES-GCM với nonce ngẫu nhiên/AAD.
- Server mã hóa các trường tên (gồm tên phụ huynh), điện thoại, JSON policy, subject sự kiện/yêu cầu, lý do/phản hồi, actor/giá trị audit và lý do lệnh. Email định danh, quan hệ/chủ sở hữu, thời điểm, số liệu/quota và hash verifier vẫn lưu rõ; không tuyên bố mã hóa toàn bộ SQLite.
- Khóa được DPAPI current-user bảo vệ. Giữ .local/server-data.key.dpapi, khóa policy và sidecar cache cùng DB. Không commit khóa. Thay tài khoản/máy hoặc xóa khóa có thể làm mất khả năng giải mã.
- Chuyển đổi plaintext cũ chỉ diễn ra một lần có marker; sửa ciphertext/đưa plaintext vào sau đó bị từ chối.

Foreground dùng DPAPI current-user. Chế độ Service dùng DPAPI dưới SYSTEM và ACL chỉ SYSTEM/Administrators ghi code/config/cache; tray tiêu chuẩn chỉ đọc token IPC ở nhánh ui riêng. Chưa nghiệm thu SCM/effective access thực. IPC token cho phép tài khoản trẻ gửi metadata phiên, không chứng minh chống giả lập sensor bởi chính user; administrator vẫn có thể can thiệp. Chứng thư lab không tự được cài vào trust store; private key TLS giữ trên server.

Fingerprint enrollment là mã ngẫu nhiên theo lần cài, không đọc serial ổ đĩa/MAC hoặc định danh phần cứng. Server chỉ lưu hash và xóa cùng thiết bị. Audit IP lấy từ peer kết nối, không tin X-Forwarded-For; dữ liệu lịch sử trước nâng cấp ghi unknown-before-upgrade. Không dùng proxy headers từ mạng không tin cậy. IP được mã hóa và giữ cùng retention audit 90 ngày.

Service/tray trao đổi tên executable, active/visible flag, sequence và ACK qua loopback; không chuyển URL, nội dung hoặc credential server sang UI. Worker chưa khởi động trước tray và tự dừng khi mất tray/heartbeat. Xem [Service lab](report/windows-service.md).

UI không gọi foreground sensor khi inactive hoặc không hiển thị; bridge bỏ subject của mẫu inactive. Khi IPC lỗi, metadata hiển thị và lệnh khóa chưa thực hiện bị xóa khỏi RAM UI. Công cụ sửa mã enrollment chỉ thay pair_code trong service.json được ACL bảo vệ, nhập mã qua stdin, không in mã/token và không đọc cache/khóa DPAPI. File tạm nằm cùng thư mục bảo vệ, được thay nguyên tử và dọn khi lỗi.

## Retention, export và xóa

Manifest miễn chặn là file hostname trường học/dịch vụ khẩn cấp do operator kiểm tra, không chứa hồ sơ trẻ. Hồ sơ chuẩn bị nghiệm thu dưới `.local/acceptance` giữ commit, phiên bản môi trường, số liệu RAM/Service/ACL và các ca chưa chạy; không tự thu hoạt động, mật khẩu hay token. Người vận hành quản lý thời hạn lưu và xóa bản bằng chứng cục bộ này. Tác vụ chuẩn bị không chạy enforcement hoặc thay DNS/firewall/Service.

Mèo/cún, icon và chuyển động là SVG/CSS nội bộ, không gọi dịch vụ ảnh/font hoặc analytics. Browser localStorage chỉ giữ `ogk-ui-motion` (bật/tắt hoạt hình) và `ogk-ui-buddy` (mèo/cún). Mã khôi phục chỉ xuất hiện trong DOM của màn hình thành công; chỉ chép vào clipboard khi người dùng bấm nút, không lưu vào localStorage hoặc URL.

Mỗi hồ sơ lưu khóa avatar trong catalog tám emoji có sẵn (không lưu ảnh trẻ). Heartbeat thêm trạng thái active/idle/unknown vào metadata thiết bị, không đổi schema event v2. Trạng thái mới ghi đè trạng thái cũ, giữ tới thay/xóa thiết bị. Feed gia đình chỉ dành cho phụ huynh sở hữu, dùng thời điểm Agent kết nối và tên executable gần đây để hiển thị, không suy đoán nội dung/hành vi của trẻ. Thông báo trong trang chỉ giữ ID đã hiển thị trong RAM của tab, không cấp quyền thông báo OS. Duyệt bỏ chặn cho nhiều bé chỉ sửa các policy được phụ huynh tích chọn trong cùng gia đình; kết quả từng bé lưu trong resolution mã hóa và audit theo retention hiện có.

Giao diện tự cập nhật feed yêu cầu theo đúng hồ sơ, gồm trạng thái/luật và audit liên quan. Browser sessionStorage chỉ giữ mã gửi và hash nội dung để retry, không giữ nguyên văn lý do. Lịch sử duyệt/từ chối vẫn giữ tới retention; không xóa lịch sử khi bỏ một luật chặn. Trẻ không có quyền duyệt, admin không đọc feed hồ sơ.

Server dọn sự kiện/receipt, yêu cầu, audit, diagnostics và lệnh quá 90 ngày lúc khởi động và request đầu ngày UTC. Biên đúng 90 ngày được giữ; server dừng không có maintenance. Queue offline mã hóa được dọn sau 90 ngày theo thời điểm đưa vào queue lúc khởi động và mỗi kỳ sync, kể cả khi mất mạng; giữ đúng biên. State quota/credential không phải lịch sử sự kiện, giữ tới thay/xóa hồ sơ.

Giới hạn request theo peer IP dùng bucket trong RAM (burst 300, nạp lại 5/giây, tối đa 2048 bucket), chỉ giữ hash IP, mất khi restart. Throttle đăng nhập/ghép/đổi mật khẩu riêng vẫn áp dụng. Script server tắt proxy headers để peer IP không bị thay bằng X-Forwarded-For từ client.

| Trường event v2 | Mục đích | Thời hạn | Ai xem |
|---|---|---|---|
| ts | Sắp thứ tự và gom báo cáo theo ngày | 90 ngày | Parent và trẻ đúng hồ sơ |
| device_id | Gắn sự kiện với máy đã ghép | 90 ngày | Parent và trẻ đúng hồ sơ |
| child_id | Phân quyền và báo cáo hồ sơ | 90 ngày | Parent và trẻ đúng hồ sơ |
| type | Phân biệt sử dụng/chặn/yêu cầu/thưởng giờ | 90 ngày | Parent và trẻ đúng hồ sơ |
| subject | Tên executable hoặc miền rút gọn; trống cho sự kiện trạng thái | 90 ngày | Parent và trẻ đúng hồ sơ |
| duration_sec | Khoảng active-time của app_stop; loại khác bằng 0 | 90 ngày | Parent và trẻ đúng hồ sơ |
| policy_id | Giải thích luật liên quan lúc ghi nhận | 90 ngày | Parent và trẻ đúng hồ sơ |

Export parent tải JSON hồ sơ/policy/báo cáo tổng hợp bảy ngày, không xuất credential; không phải bản dump toàn bộ lịch sử.

Xóa hồ sơ có xác nhận sẽ xóa quan hệ, policy, hoạt động/receipt, yêu cầu/audit, tài khoản/PIN/phiên trẻ, mã ghép, credential và command liên quan; parent/admin được giữ. Receipt xóa tối thiểu giữ device ID, request ID, cleanup token hash và thời điểm để Agent reconnect nhận lệnh HMAC/ACK.

Agent dừng thu thập/enforcement, xóa queue/policy/counter/credential; chỉ giữ receipt tối thiểu retry ACK rồi bỏ credential khi server xác nhận. Không báo hoàn tất offline, không seed lại hồ sơ sau restart. Thiết bị cũ thiếu verifier có thể cần dọn trực tiếp. Xem [data-deletion.md](report/data-deletion.md).

secure_delete/checkpoint/VACUUM hỗ trợ xóa logic SQLite, không bảo đảm tẩy SSD, backup hoặc snapshot. Cần nghiệm thu online/offline thật và quy trình đồng thuận, sự cố, backup/restore trước triển khai ngoài lab.

## Đồng hồ giao diện

Endpoint thời gian yêu cầu đăng nhập, giới hạn theo gia đình và hồ sơ của trẻ; chỉ trả số giây/quota, số thiết bị hoạt động và trạng thái đồng bộ. Trình duyệt không ghi nhận sử dụng từ lượt mở trang hoặc thao tác nút. Ước tính hiển thị không thay bộ đếm hoặc quyết định thực thi của Agent; không phát sinh analytics hoặc yêu cầu tới bên thứ ba.

## Sửa thông tin hồ sơ và thiết bị

Chỉ phụ huynh sở hữu gia đình được đọc/sửa tên gọi, tuổi hồ sơ hoặc tên thiết bị. Revision là metadata chống ghi đè, không phải credential; không đổi PIN, token, khóa hoặc lịch sử sử dụng khi đổi tên. Audit ghi tên/tuổi và revision trước/sau trong trường mã hóa theo retention hiện có. Bản nháp form chỉ ở RAM của trang; không lưu tên, tuổi, PIN hoặc mật khẩu vào localStorage/sessionStorage. sessionStorage chỉ có cờ báo lưu thành công, tự xóa sau tải trang.

