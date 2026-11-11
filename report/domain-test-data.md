# Dữ liệu tên miền dùng cho lab

Mọi hostname trong `shared/domain_categories.csv` sử dụng miền dành cho tài liệu `.example`; chúng không đại diện cho phân loại website thật. Tên miền trường học và Tổng đài 111 trong seed chỉ dùng để kiểm tra cơ chế allow-list luôn ưu tiên hơn block-list.

Không thêm website thật nhạy cảm vào repository hoặc dùng dữ liệu duyệt web của người thật để demo.

Fixture hiện có 200 hostname/6 nhóm: education 40, entertainment 30, social 30, games 40, age_inappropriate 40 và unclassified 20. Mọi dòng là `.example` tổng hợp. Test chọn 50 miền từ nhóm block và 20 miền education: 50/50 quyết định block đúng, 20/20 allow đúng trong mô phỏng; không thay nghiệm thu ≥95%/0 false-positive qua DNS/browser thật.

DNS test dùng dnslib theo [mã nguồn chính thức](https://github.com/paulc/dnslib). Có gửi wire request UDP/TCP tới listener loopback cổng ngẫu nhiên; forward adapter giả trả IP tài liệu 192.0.2.10 nên không gửi DNS ra dịch vụ ngoài.

