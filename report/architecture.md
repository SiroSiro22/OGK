# Kiến trúc MVP OGK

```text
Trình duyệt phụ huynh/trẻ
          │ HTTP loopback (lab)
          ▼
FastAPI + Jinja2 + API JSON
          │
          ▼
      SQLite server
          ▲
          │ token thiết bị + heartbeat/sự kiện
          │
OGK Agent foreground ── SQLite cache offline
          │
          └─ Windows API: chỉ lấy process name của cửa sổ foreground
```

## Ranh giới an toàn

- Server mặc định chỉ nhận kết nối loopback.
- Agent luôn có cửa sổ/console thông báo đang chạy.
- Agent chỉ lấy process name, thời lượng và thời điểm; không đọc tiêu đề cửa sổ.
- Bản lab chỉ cảnh báo khi vi phạm chính sách, không đóng ứng dụng, sửa DNS hoặc khóa máy.
- Dữ liệu demo không phải dữ liệu của trẻ thật.

## Thành phần

- `server/app/main.py`: FastAPI, HTML views, JSON API, seed demo và audit.
- `server/app/models.py`: mô hình SQLite bằng SQLAlchemy.
- `agent/ogk_agent/main.py`: đồng bộ policy, heartbeat, theo dõi tối thiểu và cache offline.
- `agent/tray/main.py`: giao diện Agent công khai bằng Tkinter.
- `tests/`: kiểm thử luồng chính.

