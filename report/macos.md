# Chạy OGK Server trên macOS

macOS chạy được **OGK Server và dashboard web** để xem/thử giao diện. Agent thu thập hoạt động, tray icon và các chức năng thực thi chính sách dùng API Windows, nên cần Windows 10/11 để chạy đầy đủ.

## Yêu cầu

- macOS 12 trở lên (Apple Silicon hoặc Intel)
- Python 3.11 trở lên
- Terminal

## Cài đặt và khởi động

Mở Terminal, chuyển vào thư mục gốc dự án rồi chạy:

```sh
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Khởi động server:

```sh
./run-mac.sh
```

Lần chạy đầu tiên, script tạo khóa mã hóa riêng trong `.local/mac.env`. Giữ an toàn file này cùng với `ogk.db`; không commit hoặc chia sẻ khóa. Mặc định server chỉ nghe trên máy hiện tại tại [http://127.0.0.1:8000/login](http://127.0.0.1:8000/login). Dừng server bằng `Control+C`.

Để chạy lại sau này, mở Terminal, vào thư mục dự án và chạy `./run-mac.sh`. Nếu Terminal báo không tìm thấy Python, cài Python 3.11+ và đảm bảo lệnh `python3` hoạt động.

## Giới hạn

- Trên Mac chỉ chạy server/dashboard; các script PowerShell và Agent không chạy native trên macOS.
- Không bật server ra mạng LAN bằng cách đổi địa chỉ bind. Cấu hình mặc định giới hạn loopback.
- Khóa `OGK_CACHE_KEY` phải giữ nguyên khi dùng lại cơ sở dữ liệu đã mã hóa. Mất khóa có thể khiến dữ liệu mã hóa không đọc được.
