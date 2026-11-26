# Dữ liệu tên miền dùng cho lab

Mọi hostname trong `shared/domain_categories.csv` sử dụng miền dành cho tài liệu `.example`; chúng không đại diện cho phân loại website thật. Tên miền trường học và Tổng đài 111 trong seed chỉ dùng để kiểm tra cơ chế allow-list luôn ưu tiên hơn block-list.

Không thêm website thật nhạy cảm vào repository hoặc dùng dữ liệu duyệt web của người thật để demo.

Fixture hiện có 200 hostname/6 nhóm: education 40, entertainment 30, social 30, games 40, age_inappropriate 40 và unclassified 20. Mọi dòng là `.example` tổng hợp. Test chọn 50 miền từ nhóm block và 20 miền education: 50/50 quyết định block đúng, 20/20 allow đúng trong mô phỏng; không thay nghiệm thu ≥95%/0 false-positive qua DNS/browser thật.

DNS test dùng dnslib theo [mã nguồn chính thức](https://github.com/paulc/dnslib). Có gửi wire request UDP/TCP tới listener loopback cổng ngẫu nhiên; forward adapter giả trả IP tài liệu 192.0.2.10 nên không gửi DNS ra dịch vụ ngoài.

## Đo qua DNS proxy đang chạy

Lệnh trả mã lỗi nếu chưa đủ điều kiện DNS hoặc có ca chưa kết luận; JSON đã ghi vẫn được giữ để kiểm tra. Phản hồi A/CNAME phải thuộc đúng hostname đang hỏi, không lấy câu trả lời không liên quan để chứng minh resolver hoạt động.

`server.app.dns_acceptance` và `scripts/measure-dns.ps1` gửi truy vấn tới proxy loopback và DNS đối chứng do operator chỉ định. Không sửa DNS adapter, không bật proxy/Service và không truy cập nội dung trang web. CSV chỉ gồm `hostname,expected,category`; mỗi hostname duy nhất, tối đa 200 dòng. Operator phải duyệt các địa chỉ công khai an toàn trước khi đo; không dùng danh sách nhạy cảm.

Chuẩn bị 50 hostname cần chặn (`expected=block`) và 20 giáo dục cần cho phép (`expected=allow,category=education`), đặt đúng policy của hồ sơ/Agent và bật SafeSearch trong VM. Dùng địa chỉ IPv4 của resolver đối chứng, khác endpoint proxy. Ví dụ lệnh (thay đường dẫn và IP bằng cấu hình thật của lab):

~~~powershell
powershell -ExecutionPolicy Bypass -File .\scripts\measure-dns.ps1 -CasesCsv .\danh-sach-lab.csv -BaselineDns 192.0.2.53
~~~

IP 192.0.2.53 là địa chỉ minh họa, không phải DNS Internet dùng sẵn. File kết quả mặc định dưới `.local/acceptance/dns-*.json`, từ chối ghi đè. Có tùy chọn `-ProxyPort`, `-BaselinePort` và `-TimeoutSeconds` cho lab; proxy chỉ được truy vấn tại 127.0.0.1. Công cụ không đổi cấu hình máy.

Kết quả tách UDP/TCP, tỷ lệ chặn, số dương tính giả giáo dục, thời gian từng truy vấn, phản hồi đối chứng và CNAME SafeSearch Google/YouTube. Baseline phải trả NOERROR có A/CNAME; nếu baseline cũng NXDOMAIN, timeout hoặc không có câu trả lời thì ghi **INCONCLUSIVE**, tuyệt đối không tính là chặn thành công. Timeout/SERVFAIL từ proxy không được tính là chặn đúng. Điều kiện số liệu: ít nhất 50/20 dòng, chặn ≥95%, toàn bộ miền cho phép trả lời được, không có ca chưa kết luận và SafeSearch CNAME đúng trên cả UDP/TCP.

Có thể tạo CSV fixture an toàn, không gửi truy vấn, bằng:

~~~powershell
.\.venv\Scripts\python.exe -m server.app.dns_acceptance --write-fixture-cases .local\dns-fixture-cases.csv
~~~

Fixture `.example` cần resolver đối chứng có dữ liệu A tổng hợp trong lab; gửi fixture tới DNS Internet thường nhận NXDOMAIN và sẽ chưa kết luận được. Test tích hợp đã chạy proxy và resolver đối chứng loopback trên cổng tạm, trao đổi gói UDP/TCP thực cho 50/20 fixture, kiểm tra SafeSearch CNAME. Phạm vi luôn ghi **CONTROLLED_LAB** nếu có fixture hoặc baseline loopback, `windows_acceptance=false`. Kết quả này không thay kiểm tra browser SafeSearch, adapter hoặc Windows thực.

