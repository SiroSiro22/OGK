# OGK — Người Bạn Đồng Hành

Đồ án Mạng máy tính (OpenGuard Kids): quản lý thời gian, ứng dụng và tên miền trên Windows theo triết lý minh bạch, có giải thích cho trẻ và phụ huynh.

### Điểm mới bản nâng cấp (v0.3.0)

- **Thiết kế lại toàn diện giao diện (Modern App Shell)**:
  - **Bố cục App Shell 2 cột với Sidebar trái + chuyển tab tập trung** (Tổng quan · Luật & Lọc Web · Yêu cầu từ con kèm badge trực tiếp · Nhiệm vụ & Ngân sách · Báo cáo & Nhật ký · Thiết bị & Điều khiển · Gia đình & Cài đặt), có nút chuyển đổi **Xem tất cả trên một trang** và responsive mượt trên màn hình di động 390px.
  - **Chế độ Sáng / Tối (Light / Dark Mode)** lưu cấu hình cục bộ, topbar kính mờ (`backdrop-filter`) và độ tương phản cao trên toàn bộ các trang (Đăng nhập, Phụ huynh, Trẻ, Tài khoản, Quản trị `/admin`).
  - **Lịch tuần 7×48 dạng Heatmap kéo chuột để tô giờ**, kết hợp thanh thao tác nhanh (T2–T6, T7–CN, cả tuần, bỏ chọn hết) và bộ đếm tổng giờ/tuần.
  - **Lọc Web trực quan**: 6 danh mục dạng thẻ bật/tắt **Chặn / Cho phép** và công tắc gạt **SafeSearch & YouTube Hạn chế**; chia 3 tab gọn trong biểu mẫu chính sách (Thời gian & Lịch · Ứng dụng & Ngân sách · Lọc Web).
  - **Góc trẻ sinh động**: vòng tròn tiến độ **SVG động** đồng bộ thời gian thực với đồng hồ đếm ngược, chip chọn nhanh `+15 / +30 / +45 phút`, biểu đồ tuần tô nổi bật cuối tuần (T7/CN) và tab chọn vai trò một chạm ở trang đăng nhập.
- **Khắc phục lỗi lõi thời gian thực**: cố định một mốc `utc_now()` khi ký `issued_at`/`valid_until` của policy (tránh lỗi lệch microsecond khiến Agent từ chối policy hợp lệ), và neo dữ liệu mẫu `seed_demo` đúng 7 ngày theo lịch Việt Nam (UTC+7) để không bị lệch khi chạy qua mốc nửa đêm `00:00–01:00`.
- **Xuất báo cáo CSV an toàn**: thêm endpoint `GET /api/children/{child_id}/report.csv` (dùng chung cho phụ huynh và trẻ theo NT5) với UTF-8 BOM cho Excel và lớp bảo vệ chống CSV formula injection (`=`, `+`, `-`, `@`).
- **Tiện ích thao tác & Việt hóa**: hồ sơ gợi ý theo 3 độ tuổi (6–9, 10–12, 13–17), sao chép nhanh mã ghép & lệnh PowerShell, sao chép khóa TOTP một chạm, giờ Việt Nam (UTC+7), nhãn tiếng Việt đầy đủ cho sự kiện/nhóm miền và bộ lọc loại thay đổi trong nhật ký.
- **Hỗ trợ macOS/Linux & GitHub Actions CI**: bổ sung `scripts/run-tests.sh`, tự cấp `OGK_CACHE_KEY` tạm trong `tests/conftest.py` khi test trên non-Windows, và pipeline `.github/workflows/ci.yml` tự động kiểm thử Python (Ubuntu + Windows) và JavaScript trên GitHub.

Bản tích hợp lab đã có 251 test đạt ngày 02/12/2026. Đã thử Agent foreground, đồng bộ policy, khóa Windows một lần, đóng ứng dụng mẫu theo hash và DNS cổng 53 trực tiếp trên máy hiện tại; xem [biên bản và giới hạn](report/host-acceptance-2026-11-26.md). Chưa nghiệm thu toàn bộ: khóa tự động theo quota/grace/lịch, đo một giờ, Service SYSTEM/ACL, DNS adapter/browser và LAN hai máy còn cần kiểm tra.

Đã bổ sung lượt quota ba phút ở preview trên máy thật: grace bắt đầu ở 181 giây sử dụng, kéo dài 60,329 giây; đóng/mở Agent giữa grace không đặt lại quota hoặc mốc ân hạn. Đã quan sát cảnh báo một phút, thử ngưỡng 10/5 qua thay đổi policy và quyết định ngoài lịch. Cờ khóa vẫn tắt trong lượt này, nên chưa nghiệm thu khóa tự động do quota/lịch.

## Cài hoặc cập nhật

Nếu chuyển sang máy Windows lab riêng, dùng [hướng dẫn bước đầu](report/lab-first-run.md). Có thể xuất ZIP từ commit hiện tại bằng `.\.venv\Scripts\python.exe -m server.app.lab_package build --output .local\releases\OGK-lab.zip`. Công cụ chỉ đóng gói code đã commit trong các thư mục được chỉ định, kèm LAB_BUILD.json và file SHA-256; không lấy DB/cache/khóa hoặc thay đổi chưa commit. Trên bản ZIP đã giải nén, lệnh `python -m server.app.lab_package verify` kiểm tra các file nguồn, không đòi Git. Hồ sơ nghiệm thu lấy commit từ manifest và ghi kết quả kiểm tra nguồn nếu máy lab không có Git.

Windows 10/11 x64, Python 3.11+. Mở PowerShell tại thư mục gốc:

~~~powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
~~~

### Chạy server và kiểm thử trên macOS / Linux

Server web (FastAPI + SQLite + dashboard phụ huynh/trẻ) chạy đầy đủ trên macOS/Linux (Agent thực thi Windows Service/tray vẫn dành cho Windows 10/11 x64):

~~~bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
./run-mac.sh
~~~

Chạy toàn bộ bộ kiểm thử tự động trên macOS/Linux:

~~~bash
./scripts/run-tests.sh
~~~

Dừng rồi khởi động lại server và Agent sau nâng cấp. Script PowerShell dùng thông báo ASCII để tương thích Windows PowerShell 5.1. Không cần đặt execution policy toàn máy.

**Giữ nguyên DB và các khóa mã hóa.** Dữ liệu SQLite cũ tự chuyển đổi khi mở. Khóa server ở `.local/server-data.key.dpapi`, khóa ký policy ở `ogk.db.policy.key.dpapi`; khóa Agent nằm cạnh cache với hậu tố `.key.dpapi`. DPAPI gắn với tài khoản Windows/máy hiện tại. Xóa khóa, chạy dưới tài khoản khác hoặc chuyển DB sang máy khác có thể làm dữ liệu không giải mã được. Sao lưu DB cùng khóa; không commit chúng. `OGK_CACHE_KEY` là tùy chọn khóa hex 64 ký tự cho môi trường khác, phải cấu hình nhất quán từ đầu, không đổi tùy tiện trên DB đã mã hóa.

## Chạy nhanh trên một máy

Cửa sổ thứ nhất:

~~~powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run-server.ps1
~~~

Mở [trang đăng nhập](http://127.0.0.1:8000/login). Tài khoản khởi tạo lab:

Đăng nhập áp dụng khóa tạm 15 phút theo tài khoản và IP sau 5 lần nhập sai trong 15 phút (đáp ứng tiêu chí F5), kèm rate limit lưu lượng chung, CSRF và kiểm tra TOTP.

| Vai trò | Tài khoản/hồ sơ | Mật khẩu/PIN ban đầu |
|---|---|---|
| Phụ huynh | parent@ogk.local | Lab-Only-Change-Me-123 |
| Trẻ | Hồ sơ 1 | 246810 |
| Quản trị kỹ thuật | admin@ogk.local | System-Admin-Lab-123 |

Chọn đúng vai trò khi đăng nhập. Giá trị trên chỉ áp dụng lần tạo tài khoản; không ghi đè mật khẩu đã đổi. Có thể cấu hình trước lần đầu bằng `OGK_ADMIN_PASSWORD` (phụ huynh), `OGK_SYSTEM_ADMIN_PASSWORD` và `OGK_CHILD_PIN`.

Để dùng tài khoản riêng, chọn **Đăng ký phụ huynh** tại trang đăng nhập hoặc mở [trang đăng ký](http://127.0.0.1:8000/register). Nhập họ tên, email, số điện thoại tùy chọn, vai trò cha/mẹ/người giám hộ, mật khẩu ít nhất 10 ký tự và xác nhận. Đọc bản kê dữ liệu rồi xác nhận đồng thuận. Lưu mã khôi phục được hiển thị một lần, sau đó đăng nhập bằng email vừa đăng ký. Tài khoản mới chưa có trẻ; tạo hồ sơ đầu tiên, cấp PIN và ghép Agent với thiết bị của hồ sơ đó. Agent demo mặc định vẫn thuộc tài khoản demo, không tự chuyển sang gia đình mới.

Trong **Thông tin phụ huynh** (`/account`), bạn có thể sửa họ tên/điện thoại/vai trò, đổi mật khẩu và tạo mã khôi phục mới bằng mật khẩu hiện tại (kèm mã TOTP mới nếu đã bật hai bước). **Quên mật khẩu?** dùng email cùng mã đã lưu; mã dùng một lần, hệ thống trả mã mới và thu hồi các phiên của đúng tài khoản. Bản lab chưa có gửi email/SMS hoặc xác minh địa chỉ email; không thể đặt lại mật khẩu chỉ bằng việc biết email. Trẻ không tự đăng ký; dùng mã hồ sơ và PIN phụ huynh cấp.

Cửa sổ thứ hai:

~~~powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run-agent.ps1
~~~

Agent có cửa sổ minh bạch và tray icon, mặc định preview. Nếu không tạo được tray hoặc mất tray thì Agent tự dừng, không tiếp tục thu thập. Đóng Agent để dừng. One-shot chỉ đồng bộ, không thực thi hạn chế:

~~~powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run-agent-once.ps1
~~~

## Service SYSTEM và kiểm tra môi trường

Để chuẩn bị hồ sơ nghiệm thu mà không khóa máy, đóng app, đổi DNS/firewall hoặc cài Service:

~~~powershell
powershell -ExecutionPolicy Bypass -File .\scripts\prepare-acceptance.ps1
~~~

Script tạo thư mục mới dưới `.local/acceptance/`, gồm `preflight.json` (môi trường chỉ đọc) và `acceptance.json` (commit, phiên bản thư viện, 27 ca theo test-plan). Tất cả ca khởi tạo `NOT_RUN`, tổng thể `NOT_ACCEPTED`; không tự suy “Đạt” từ test tự động. Ghi số đo và đường dẫn bằng chứng sau khi chạy trên VM/máy lab được phép. Không ghi token/PIN/mã khôi phục vào bằng chứng. Script từ chối ghi đè thư mục đã có.

Chế độ này có bộ cài/gỡ riêng, runtime đặt trong Program Files, cache SYSTEM trong ProgramData và ACL chỉ SYSTEM/Administrators ghi. Tray của tài khoản trẻ dùng IPC token chỉ để gửi metadata và nhận trạng thái/ACK khóa; không đọc credential server. Bộ cài không tự start và không thay DNS/firewall. Xem [hướng dẫn Service lab](report/windows-service.md) trước khi cài trong VM; chưa thử SCM dưới SYSTEM trên máy hiện tại.

Installer có tiến trình bốn bước và có thể hỏi mã ghép sau khi runtime sẵn sàng. Nếu mã hết hạn ở bản đã cài, dừng Service rồi chạy `scripts/set-service-pair-code.ps1` bằng admin để nhập mã mới; không sửa/xóa cache hoặc khóa. Mất IPC sẽ bỏ quota cũ và lệnh khóa chờ trong tray. Khi Agent chưa nhận hồ sơ, nút góc trẻ không tự chuyển sang bé số 1.

Kiểm tra chỉ đọc, không khóa máy hoặc thay cấu hình:

~~~powershell
powershell -ExecutionPolicy Bypass -File .\scripts\check-lab.ps1
~~~

## Sử dụng dashboard

**Phần nâng cao đã tích hợp:** ngân sách riêng cho sáu nhóm ứng dụng theo SHA-256; nhiệm vụ do phụ huynh giao và duyệt thưởng giờ một lần; báo cáo Hôm nay/7/28/84 ngày có biểu đồ tuần; nhật ký đầy đủ theo hồ sơ có phân trang; TOTP tại trang tài khoản. Xem [cách dùng và giới hạn](report/advanced-completion.md). Không có giới hạn nhóm nào được tự bật nếu phụ huynh chưa cấu hình. “Không giới hạn riêng” vẫn theo quota/lịch chung.

Sau cập nhật, dừng rồi chạy lại server và Agent; không xóa DB/cache/khóa. Nếu Service đã cài, runtime/code trong Program Files phải nâng cấp theo windows-service.md; kéo code Git về workspace không tự cập nhật bản Service đó. Nhóm dùng [kế hoạch nghiệm thu chung](report/team-acceptance.md) với cùng commit, chia người thao tác/người quan sát và ghi kết quả thực tế.

Thanh điều hướng phía trên giúp chuyển nhanh giữa tổng quan, luật, yêu cầu, báo cáo và quản lý gia đình. Phần **Bắt đầu cùng bé** hướng dẫn tạo hồ sơ → ghép Agent → kiểm tra kết nối rồi đặt luật; dấu hoàn thành dựa trên dữ liệu thực, không suy từ việc mở web.

Trong **Gia đình → Thông tin của bé**, phụ huynh có thể sửa tên gọi/tuổi. Phần chọn máy có **Đổi tên thiết bị đang chọn**. Hai thao tác giữ nguyên ID, PIN, ghép nối, quota, luật và lịch sử; có audit trước/sau và chống ghi đè giữa hai tab. Nếu báo xung đột, nút **Tải thông tin mới** chỉ thay bản nháp sau xác nhận. Thay đổi chưa lưu của form hồ sơ/thiết bị hoặc policy sẽ cảnh báo khi rời trang. Xem [cấu trúc và luồng mới](report/workspace-management.md).

Giao diện có đồng hồ giờ/phút/giây và thanh thời gian riêng cho từng bé ở dashboard/góc trẻ. Đồng hồ lấy số giây đã ghi nhận từ server mỗi 5 giây và ước tính giữa các lần đồng bộ khi Agent báo đang hoạt động; tạm dừng khi nghỉ, mất kết nối hoặc hết hiệu lực dữ liệu (tối đa 15 giây, sớm hơn tại biên lịch/ngày). Đồng hồ chỉ hiển thị, không gửi sự kiện sử dụng hoặc quyết định khóa máy. Cộng giờ/thay luật sẽ cập nhật theo bản mới. Quota có thanh kéo đồng bộ ô nhập số, cần bấm **Lưu chính sách** để áp dụng.

Nút **Đầu trang** xuất hiện sau khi cuộn, kèm thanh tiến độ đọc và hiệu ứng nhấn nút/focus bàn phím. Các hiệu ứng tôn trọng **Tạm dừng hoạt hình** và cài đặt giảm chuyển động. Không cần tải font hoặc thư viện giao diện bên ngoài. Xem [phạm vi kiểm tra giao diện](report/ui-interactions.md).

1. Phụ huynh chọn hoặc tạo hồ sơ, thêm/chọn thiết bị và tạo mã ghép có đồng ý.
2. Dừng Agent, ghép bằng mã tám ký tự dùng một lần, hết hạn sau 10 phút:
   ~~~powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\pair-agent.ps1 -Code ABCD2345
   powershell -ExecutionPolicy Bypass -File .\scripts\run-agent.ps1
   ~~~
3. Sửa quota ngày thường/cuối tuần và ma trận 7×48 theo UTC+7. Lịch tuần có ưu tiên; nút áp giờ từ/đến giúp điền cả tuần.
4. Trẻ xem luật, lịch tuần, báo cáo/audit và gửi yêu cầu thêm giờ hoặc báo chặn nhầm. Phụ huynh phản hồi/duyệt; hai bên dùng cùng nguồn báo cáo.
5. Lệnh thiết bị gồm khóa, gỡ cờ khóa thủ công và cộng 15 phút. Mỗi lệnh có lý do, TTL hai phút, chữ ký, mã chống trùng và trạng thái ACK. Cộng giờ chỉ cộng một lần; gỡ cờ khóa không tự đăng nhập Windows hoặc bỏ qua quota/lịch.
6. Dashboard cho đổi mật khẩu, cấp lại PIN trẻ, tải báo cáo JSON (hồ sơ/policy/tổng hợp 7 ngày) và xóa hồ sơ có xác nhận. Xem [xóa dữ liệu](report/data-deletion.md).

Admin chỉ xem số liệu vận hành tổng hợp tại /admin và đổi mật khẩu của mình; không đọc dữ liệu hồ sơ. Mỗi phụ huynh sở hữu một gia đình với nhiều trẻ/thiết bị. Dashboard, luật, báo cáo, yêu cầu, lệnh thiết bị, audit và trạng thái xóa đều giới hạn theo gia đình; tài khoản mới không thấy hồ sơ demo. Dữ liệu trước nâng cấp vẫn thuộc `parent@ogk.local`. Chưa có mời phụ huynh thứ hai cùng quản lý một gia đình hoặc tự xóa tài khoản phụ huynh.

Góc trẻ có lời chào **“Chào bé {tên}, hôm nay con còn {số phút} phút”**, icon dấu chân và hai bạn Mèo Mây/Cún Nắng chuyển động. Có nút chọn bạn, chào và tạm dừng hoạt hình; tôn trọng chế độ giảm chuyển động của thiết bị. Nút hiện/ẩn mật khẩu, lối tắt thêm hồ sơ, quản lý PIN, theo dõi cache và xóa dữ liệu nổi bật hơn. Font hệ thống và SVG/CSS nội bộ, không tải font/hình từ bên ngoài.

Nếu quên mật khẩu/PIN, dừng server và dùng quyền truy cập cục bộ vào thư mục dữ liệu:

~~~powershell
.\.venv\Scripts\python.exe -m server.app.reset_credentials --role parent
.\.venv\Scripts\python.exe -m server.app.reset_credentials --role parent --email ban@example.com
.\.venv\Scripts\python.exe -m server.app.reset_credentials --role admin
.\.venv\Scripts\python.exe -m server.app.reset_credentials --role child --child-id 1
~~~

CLI hỏi hai lần, không nhận mật khẩu trên dòng lệnh. Khôi phục/đổi mật khẩu thu hồi các phiên tương ứng và ghi audit.

## Yêu cầu chặn nhầm và phản hồi

Duyệt tên miền sẽ thêm ngoại lệ cho phép và bỏ luật chặn trong đúng phạm vi miền/miền con; luật miền cha vẫn giữ cho các miền khác. Duyệt ứng dụng cần chọn đúng SHA-256 khi có luật hash. Duyệt thêm giờ chỉ cộng một lần; từ chối không thay luật. Mỗi quyết định lưu phản hồi và audit, lịch sử vẫn giữ sau xử lý.

Hai trang tự cập nhật yêu cầu/phản hồi/luật mỗi 5 giây, có lọc và phân trang. Form đang sửa không bị mất; phiên bản cũ không ghi đè luật vừa duyệt. Yêu cầu chặn nhầm đã duyệt bằng bản cũ có nút áp dụng lại, không tự cấp lại giờ. Xem [chi tiết và kịch bản kiểm tra](report/request-workflow.md).

**Bỏ chặn cho con** mở hộp xác nhận tên miền/ứng dụng và tên bé. Các ô **Áp dụng cho cả bé …** chỉ liệt kê bé trong cùng gia đình, mặc định không chọn. Chỉ khi xác nhận mới sửa policy; các hồ sơ được chọn cập nhật trong cùng giao dịch và có audit riêng. Lựa chọn này không áp dụng cho cộng giờ hoặc từ chối. Không tự duyệt các yêu cầu khác đang chờ.

Phần **Các bạn nhỏ trong gia đình** hiển thị avatar, phút còn lại và trạng thái từng bé. Chọn nhân vật khi tạo hồ sơ hoặc mở thẻ **Nhân vật của …** trong Góc quản lý gia đình. Khi đang xem phần khác, yêu cầu chờ xuất hiện ở góc với tên/avatar và nút đến đúng hồ sơ. Đây là thông báo trong trang web; trang đóng không phát thông báo hệ điều hành.

Trạng thái là **Đang sử dụng máy**, **Đang nghỉ hoặc máy đang khóa**, **Hoạt động … phút/giờ/ngày trước** hoặc **Chưa kết nối Agent**. Ứng dụng gần đây chỉ hiển thị tên executable đã ghi nhận, không suy đoán nội dung bé đang làm. Agent cũ chưa gửi activity chỉ hiện đang kết nối.

**Tạo hồ sơ thứ hai không tự chuyển Agent của bé đầu sang bé mới.** Chọn đúng hồ sơ/thiết bị → tạo mã ghép → dừng Agent, chạy `pair-agent.ps1 -Code ...` và mở lại Agent. Mỗi phiên Agent/cache gắn với một thiết bị/hồ sơ; đăng nhập trang trẻ hoặc đổi hồ sơ trên dashboard không chuyển cảm biến Windows. Thời gian chỉ giảm khi Agent gửi active-time, cập nhật theo kỳ sync (mặc định 15 giây), hiển thị làm tròn đến phút. Không trừ giờ chỉ vì mở trang web, khi idle/khóa máy hoặc chưa ghép Agent. Test tích hợp xác nhận 120 giây từ Agent bé thứ hai chỉ trừ hai phút của bé đó.

Sau cập nhật, dừng server bằng Ctrl+C, chạy lại run-server.ps1 và tải lại trang bằng Ctrl+F5. Agent áp policy khi đồng bộ; không cần xóa DB hay khóa DPAPI.

Nếu đăng nhập xong hiện **Internal Server Error** trong lúc nâng cấp: tài khoản có thể đã đăng nhập thành công nhưng dashboard đang dùng template mới với process Python cũ. Đã thêm fallback cho avatar/trạng thái để tránh lỗi này và test hồi quy. Vẫn cần dừng/chạy lại server để nạp route/model/migration mới, sau đó Ctrl+F5; không đăng ký lại hoặc xóa DB. Khi endpoint gia đình chưa nạp, giao diện hiển thị hướng dẫn khởi động lại.

Audit lưu giá trị trước/sau cho policy, avatar, thông tin tài khoản, cấp/đổi credential và trạng thái lệnh. Mật khẩu/PIN/token chỉ thể hiện qua số revision tăng dần; không ghi bí mật hoặc hash verifier vào audit. Thông tin điện thoại chỉ ghi đã cấu hình hay chưa, kèm revision hồ sơ; không sao chép số vào lịch sử. Cộng 15 phút có audit policy riêng để trẻ xem được thay đổi hạn mức. Retry không tạo lại audit ACK hoặc cộng lại giờ. Dữ liệu audit cũ thiếu snapshot được giữ nguyên, không tự tạo lịch sử giả.

Thu hồi thiết bị đồng thời vô hiệu access/refresh và mọi mã ghép chưa dùng của thiết bị; tạo mã đồng ý mới mới cho phép enrollment lại. Khôi phục tài khoản phụ huynh bằng CLI cục bộ vô hiệu cả mã khôi phục cũ: sau khi đăng nhập bằng mật khẩu mới, vào Thông tin phụ huynh để tạo/lưu mã mới.

## Miễn chặn do người vận hành lab đặt

`tongdai111.vn` luôn được miễn chặn; `school.example` là fixture lab. Có thể thêm hostname bằng `OGK_ALWAYS_ALLOW_DOMAINS` hoặc một manifest JSON riêng cho trường học và dịch vụ khẩn cấp:

~~~powershell
$env:OGK_SAFETY_MANIFEST = 'Q:\duong-dan-lab\safety.json'
powershell -ExecutionPolicy Bypass -File .\scripts\run-server.ps1
~~~

Tham khảo cấu trúc trong `shared/safety-manifest.example.json`: hai mảng `schools` và `emergency_services`, chỉ nhận hostname, không nhận URL/đường dẫn. Người vận hành phải thay fixture bằng tên miền thực đã kiểm tra và được phép dùng; không suy ra tên trường/dịch vụ từ dữ liệu trẻ. File mẫu `.example` và các miền dành cho tài liệu không được tính là cấu hình thực. Cấu hình sai bị từ chối lúc khởi động. Giữ file này riêng, không sửa khi server đang chạy; dừng/chạy lại sau thay đổi. Các miền này được đưa vào policy ký HMAC, phụ huynh không gỡ qua dashboard; tên miền và miền con luôn ưu tiên trước luật chặn. Việc miễn chặn DNS không chứng minh tính năng gọi khẩn cấp của Windows đã được nghiệm thu; kiểm tra riêng trong VM.

## HTTPS/WSS trong LAN lab

Mặc định server chỉ nghe 127.0.0.1. Trước khi mở LAN, đổi cả mật khẩu phụ huynh và admin qua phiên loopback. Tạo chứng thư chứa đúng IP/tên máy server (thay IP ví dụ):

~~~powershell
.\.venv\Scripts\python.exe -m server.app.lab_tls --output .local/tls --host 192.168.1.10
powershell -ExecutionPolicy Bypass -File .\scripts\run-server.ps1 -HostAddress 0.0.0.0 -AllowLan -TlsCert .local/tls/server.crt -TlsKey .local/tls/server.key
~~~

Lệnh tạo chứng thư in fingerprint SHA-256. Chỉ chuyển **server.crt và fingerprint** tới máy Agent qua kênh tin cậy; giữ server.key riêng trên server. Trên máy Agent:

~~~powershell
powershell -ExecutionPolicy Bypass -File .\scripts\pair-agent.ps1 -Code ABCD2345 -ServerUrl https://192.168.1.10:8000 -TlsCaFile .\server.crt -TlsPin FINGERPRINT_SHA256
powershell -ExecutionPolicy Bypass -File .\scripts\run-agent.ps1 -ServerUrl https://192.168.1.10:8000 -TlsCaFile .\server.crt -TlsPin FINGERPRINT_SHA256
~~~

Thay FINGERPRINT_SHA256 bằng chuỗi 64 ký tự đã kiểm tra. Agent xác minh CA/tên máy và pin trước khi gửi credential, không theo redirect. HTTP ngoài loopback bị từ chối. LAN yêu cầu thiết bị được enrollment; token demo không dùng được.

Script không tự mở firewall, cài chứng thư vào kho tin cậy hoặc bỏ qua cảnh báo trình duyệt. Operator lab cần cấu hình trust và firewall phù hợp trước khi dùng browser HTTPS. Chưa thực hiện triển khai LAN trên máy thật trong đợt này.

Đo DNS 50/20 và CNAME SafeSearch trên proxy đang chạy bằng `scripts/measure-dns.ps1`; cần CSV đã duyệt và IP resolver đối chứng. Kết quả có UDP/TCP, tỷ lệ chặn, false-positive và các ca chưa kết luận. Không tính NXDOMAIN từ resolver đối chứng là chặn thành công. Xem [bộ dữ liệu và hướng dẫn đo DNS](report/domain-test-data.md). Công cụ không thay DNS adapter và không tự bật enforcement.

Access token sống 15 phút, refresh 30 ngày, refresh xoay mỗi lần dùng. Mất phản hồi đúng lúc xoay hoặc refresh hết hạn có thể cần ghép lại. Khóa ký policy riêng không đổi khi xoay access token. Credential xóa cache riêng chỉ có quyền nhận lệnh xóa/ACK.

## Thời gian và chế độ thực thi

Quota cho phép 1–1440 phút, bao gồm ca nghiệm thu ba phút. Tạo hồ sơ lab mới để không lẫn thời gian demo đã dùng. Xem [kịch bản demo và vấn đáp](report/demo-defense.md).

Agent lấy mẫu mỗi giây bằng monotonic; bỏ idle từ 300 giây, desktop khóa và gián đoạn lớn. Có cảnh báo 10/5/1 phút, grace 60 giây khi hết quota, lưu counter/grace qua restart và phát hiện lùi đồng hồ. Policy poll mặc định 15 giây, heartbeat 60 giây kèm quota đã dùng/version và trả mã lệnh chờ, có version/HMAC; cache hợp lệ tối đa 72 giờ trong cùng boot. Hết hạn/sai chữ ký hoặc reboot offline thì fail-open; thu hồi khi offline không tức thời.

Khóa Windows thật chỉ trên máy/VM lab được phép:

~~~powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run-agent.ps1 -EnableWindowsEnforcement
~~~

Lý do/người đặt hiển thị trước khi khóa; tray/UI phải còn heartbeat. Chạy lại không có cờ để về preview. Test tự động dùng adapter giả, không khóa Windows thật. Mẫu báo cáo chưa gửi có thể mất tối đa một kỳ poll khi crash; quota cục bộ lưu mỗi tick.

## Ứng dụng và DNS lab

Luật ứng dụng dựa SHA-256; allow cùng hash ưu tiên, đổi tên executable không né được hash. Lấy hash file lab bằng:

~~~powershell
Get-FileHash -LiteralPath 'C:\Lab\sample.exe' -Algorithm SHA256
~~~

Chỉ áp cho user lab được chỉ định, bảo vệ tiến trình hệ thống/Agent và kiểm tra lại PID, owner, path, hash trước khi đóng. Đường dẫn không gửi server. Bật bằng `-ChildWindowsUser 'LAB\child' -EnableApplicationEnforcement`; thông báo trước năm giây. Danh sách tên app cũ chỉ cảnh báo.

DNS proxy UDP/TCP chỉ nghe loopback, không tự đổi adapter:

~~~powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run-agent.ps1 -EnableDnsProxy -DnsUpstream 192.0.2.53
~~~

192.0.2.53 là địa chỉ tài liệu: thay bằng DNS upstream thật được lab cho phép. Có thể dùng `-DnsPort 1053` với công cụ test. Khi operator đổi adapter trong VM, lưu cấu hình cũ và hoàn nguyên **trước** khi tắt proxy.

Allowlist ưu tiên, khớp subdomain theo ranh giới. SafeSearch ánh xạ Google/YouTube; không bao phủ mọi miền quốc gia, DoH/DoT/VPN hoặc DNSSEC client validation. 200 miền .example là fixture, chưa phải bộ phân loại website thực. Không tuyên bố chặn lưu lượng đi ngoài proxy.

Miễn chặn cố định có tongdai111.vn và school.example (placeholder lab). Operator đặt các cổng trường học/cứu hộ đã duyệt trong biến server OGK_ALWAYS_ALLOW_DOMAINS, các hostname phân tách bằng dấu phẩy, rồi khởi động lại server. Danh sách này được ký cùng policy, hiển thị cho hai bên và không gỡ được từ dashboard; áp cả miền con. school.example không phải cổng trường thực.

## Kiểm thử và trạng thái nghiệm thu

~~~powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run-tests.ps1
~~~

251 test đạt: thời gian, offline/restart, HMAC/version, AES-GCM/DPAPI/tamper, TLS thật trên loopback và pin trước credential, rotation/replay, WSS, schema sự kiện, phân quyền/CSRF, nhiều hồ sơ/thiết bị, phục hồi, export, retention/xóa/ACK và F2 qua adapter giả. Có một cảnh báo thư viện TestClient về httpx, không làm test lỗi. Bao gồm IPC token/Origin/replay/giới hạn gói, lifecycle mất tray, ACK khóa từ UI, rotation giữ adapter, IP audit mã hóa, phân quyền ở query, fingerprint cài đặt và batch event rollback/chống trùng. Test tài khoản mới kiểm tra dữ liệu đăng ký/mã hóa, CSRF/throttle, hai gia đình không truy cập chéo, mã khôi phục dùng một lần kể cả gọi đồng thời, đổi/khôi phục chỉ thu hồi phiên của chủ tài khoản và chuyển đổi DB cũ.

Kiểm tra dependency ngày 25/11/2026 bằng pip-audit: không thấy lỗ hổng đã công bố trong requirements tại thời điểm kiểm tra. Đã xem dashboard desktop và trang trẻ ở viewport 390px, lưu lịch 336 ô và tải báo cáo trên DB demo tạm; chữ tiếng Việt rõ, không thấy lỗi console hoặc tràn ngang toàn trang.

Xem [trạng thái theo tiêu chí](report/integration-status.md) và [checklist nghiệm thu](report/test-plan.md). Đã có code Service/SYSTEM/IPC/ACL và kiểm tra runtime tách biệt; chưa nghiệm thu cài/chạy SCM và effective access thật, chống giả lập sensor trong cùng user, đo Windows một giờ hoặc thử LAN/browser/DNS thật. Không đánh dấu F1–F5 hoàn tất chỉ dựa vào test mô phỏng.

## Dữ liệu và cấu trúc

Không thu tiêu đề cửa sổ, phím bấm, tin nhắn, tài liệu, ảnh màn hình hay URL đầy đủ. Sự kiện v2 có đúng bảy trường nghiệp vụ; mã idempotency nằm ngoài event. Cache mã hóa AES-GCM, khóa DPAPI current-user. Server mã hóa các trường văn bản nhạy cảm, không phải toàn bộ file DB. Chi tiết tại [PRIVACY.md](PRIVACY.md).

| Thư mục | Nội dung |
|---|---|
| server/app | FastAPI, model, auth, crypto, commands, template/static |
| Agent/ogk_agent | Agent, bộ đếm, transport, cache và enforcement adapter |
| Agent/tray | Cửa sổ Tkinter và pystray |
| scripts | Setup, chạy server/Agent/pair/test |
| tests | Kiểm thử tự động |
| shared | Fixture tên miền và JSON schema |
| report | Kiến trúc, giao thức và nghiệm thu |

[Kiến trúc](report/architecture.md) · [Giao thức](report/protocol.md)

