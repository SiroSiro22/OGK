# Xử lý yêu cầu của trẻ — 26/11/2026

## Duyệt báo chặn nhầm tên miền

Trẻ chọn **Con nghĩ bị chặn nhầm → Tên miền**, nhập hostname, không nhập URL/path/query. Server chuẩn hóa chữ thường, dấu chấm cuối và IDNA, không cắt mất tên miền dài hợp lệ. Nhập IP, wildcard, URL hay đường dẫn bị từ chối trước khi tạo bản ghi.

Phụ huynh chọn **Duyệt và áp dụng**:

- Thêm miền vào safe_domains để ngoại lệ thắng cả luật chặn theo nhóm.
- Bỏ luật chặn đúng miền và các miền con thuộc phạm vi được cho phép.
- Giữ luật miền cha để không mở các miền anh em khác.
- Lưu policy version mới, audit trước/sau/actor/IP và phản hồi cùng transaction với quyết định.

Ví dụ duyệt portal.games.example khi games.example đang bị chặn: portal.games.example và miền con được phép, sibling.games.example vẫn bị chặn bởi games.example. Nếu duyệt games.example thì quyền cho phép áp dụng cả các miền con của nó; giao diện giải thích phạm vi trước khi bấm.

Yêu cầu ra khỏi mục **Đang chờ** và bộ đếm giảm. Lịch sử **Đã duyệt** vẫn giữ, không xóa hồ sơ yêu cầu. Hai giao diện cập nhật mỗi năm giây, có lọc trạng thái và phân trang 20 bản ghi. API giới hạn tối đa 50 bản ghi/lượt. Agent nhận policy ở lần poll tiếp theo, mặc định 15 giây; offline chưa có hiệu lực tại máy, cache DNS/browser có thể cần hết hạn. Không coi lưu policy là ACK thực thi tại thiết bị.

Nếu sau đó muốn chặn lại, phụ huynh bỏ ngoại lệ khỏi **Tên miền luôn được phép**, thêm miền vào danh sách chặn rồi lưu. Allowlist có ưu tiên, vì vậy thêm một dòng block mà vẫn giữ allow tương ứng sẽ không chặn miền đó. Thay luật sau này không xóa hay sửa lịch sử quyết định trước.

## Ứng dụng và thêm giờ

Trẻ báo ứng dụng bằng tên tệp .exe, không gửi đường dẫn. Phụ huynh chọn đúng luật SHA-256 trên thẻ yêu cầu. Server chỉ chấp nhận hash đã có trong policy của hồ sơ, bỏ block của đúng hash và đặt allow; không mở các hash khác. Cảnh báo theo tên tương ứng được bỏ. Nếu chỉ có cảnh báo theo tên, có thể bỏ riêng cảnh báo đó; không tuyên bố đã thay luật hash khác. Tên nhãn và tên process không đủ để tự suy ra cùng một executable khi có nhiều hash.

Ứng dụng đã bị đóng cần mở lại, không tự khởi chạy executable. Quota/lịch tuần vẫn áp dụng. Khi policy cho phép đến Agent, app controller hủy pha chờ terminate của rule bị gỡ; không cần cài lại Agent.

Duyệt thêm giờ cộng đúng số phút cho ngày duyệt theo UTC+7. Retry hoặc hai lượt duyệt đồng thời không cộng hai lần. Các yêu cầu khác nhau được cộng dồn đúng, không làm mất grant của nhau hoặc lệnh +15. Thêm giờ không bỏ lịch tuần và không tự đăng nhập Windows.

Từ chối chỉ cập nhật quyết định/phản hồi, không đổi luật/quota. Để trống phản hồi thì server tạo giải thích rõ ràng; phụ huynh vẫn có thể nhập lời nhắn riêng.

## Chống trùng và tránh mất dữ liệu đang soạn

Bỏ chặn mở hộp xác nhận có tên bé và đối tượng, nút Hủy và Xác nhận. Nếu có bé khác, checkbox mặc định tắt cho phép áp dụng thêm đúng các hồ sơ được chọn trong gia đình. Server kiểm tra ownership toàn bộ trước khi sửa; một hồ sơ sai quyền hoặc danh sách allow đầy sẽ rollback toàn bộ. Ngoại lệ miền vẫn đúng phạm vi; ứng dụng dùng cùng SHA-256 được chọn, không tự cho phép hash khác. Từng policy có version/audit, resolution chính lưu danh sách đã áp dụng. Không duyệt thay các request khác hoặc tự cấp giờ cho anh chị em. Retry cần giữ cùng danh sách bé; không thêm bé vào quyết định đã xử lý.

Feed gia đình poll 5 giây, hiện thông báo góc nếu yêu cầu của bé khác hoặc phần yêu cầu hiện tại nằm ngoài màn hình. Thông báo có avatar, tên, phút/đối tượng và đường dẫn tới hồ sơ; có nút đóng, tự bỏ khi xử lý. Chỉ có thông báo trong trang, không có push nền. Avatar là một trong tám icon có sẵn, không tải ảnh của trẻ lên.

- client_request_id được giữ cho cùng một lần gửi khi mất ACK; receipt lưu child ID/key/request ID/hash payload, không chứa bản sao lý do. Dùng lại key với nội dung khác trả 409.
- Hai key cho cùng ý định đang chờ trỏ về cùng một yêu cầu; lý do đã gửi được giữ nguyên, không ghi đè bằng bản nháp mới. Giao diện báo không tạo thêm bản trùng.
- Quyết định có fingerprint. Retry cùng quyết định/nội dung trả kết quả cũ; đổi quyết định sau xử lý trả 409. BEGIN IMMEDIATE bao quanh đọc/sửa policy cho quyết định, sửa luật và lệnh +15.
- Form sửa luật gửi expected_version. Bản cũ không thể ghi đè quyền cho phép vừa được duyệt. Giao diện giữ nội dung đang sửa và có nút **Tải luật mới (bỏ bản đang sửa)** để phụ huynh chủ động đối chiếu.
- Poll không xóa phản hồi đang nhập hoặc form xin phép của trẻ. Bản nháp của các thẻ khác được giữ sau khi xử lý một thẻ. Browser sessionStorage chỉ giữ mã gửi ngẫu nhiên và hash nội dung, không giữ nguyên văn lý do.

## Dữ liệu cũ và nâng cấp

Dừng server cũ trước khi chạy bản mới, tránh hai phiên bản ghi cùng DB. DB tự thêm target_type/resolution_json/decision_fingerprint và bảng receipt; resolution được AES-GCM bảo vệ, giữ khóa DPAPI hiện có. Không xóa DB/khóa để nâng cấp.

Yêu cầu chặn nhầm đã duyệt bằng bản cũ chưa có resolution được đánh dấu **cần áp dụng lại**. Phụ huynh bấm **Áp dụng luật cho yêu cầu cũ** để xác nhận thay luật hiện tại. Không tự mở lại tất cả các miền từng được duyệt, vì luật có thể đã thay đổi sau đó. Không cấp lại giờ cho yêu cầu thêm giờ cũ đã duyệt.

Receipt xóa theo request nhờ foreign-key cascade khi retention 90 ngày hoặc xóa hồ sơ. Trẻ chỉ đọc/tạo yêu cầu thuộc hồ sơ của mình, không duyệt yêu cầu; admin không đọc dữ liệu này. Request status/type/hash và các receipt là metadata, các trường văn bản/resolution nhạy cảm được mã hóa.

## Kiểm chứng

181 test toàn bộ đạt ngày 26/11/2026. Các ca mới kiểm tra DNS exact/subdomain/category, HMAC policy, miền IDNA/dài 253 ký tự, đầu vào không hợp lệ, hash allow chỉ đúng ứng dụng, deny không sửa luật, retry/concurrent grant, submission alias, stale version, danh sách allow đầy rollback, scope/pagination, dữ liệu cũ, AES-GCM và receipt retention/xóa.

Browser QA trên DB demo tạm cổng 8767: tạo báo chặn miền → parent nhận tự động → duyệt → blocked_domains còn other.example, safe_domains có games.example → trẻ nhận phản hồi và luật mới không reload. Đã kiểm tra cộng 30 phút, từ chối giữ luật, app SHA-256 đổi sang allow, bộ lọc, bộ đếm và giữ bản nháp. Form luật cũ bị 409, chủ động tải bản mới thành công. Không khóa Windows, terminate app hoặc đổi DNS adapter thật trong lần kiểm tra này.
