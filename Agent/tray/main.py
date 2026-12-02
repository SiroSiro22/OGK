from __future__ import annotations

import threading
import time
import tkinter as tk
import webbrowser
import queue
import sys
from tkinter import ttk

from ogk_agent.main import AgentConfig, TransparentAgent


class AgentWindow:
    def __init__(self,agent_factory=TransparentAgent) -> None:
        self.root = tk.Tk()
        self.root.title("OGK Agent — đang hoạt động công khai")
        self.root.geometry("520x360")
        self.root.minsize(480, 330)
        self.config = AgentConfig()
        self.stop_event = threading.Event()
        self.ui_alive = True
        self.messages=queue.Queue(maxsize=100)
        self.tray_ready=False
        self.tray_icon=None
        self.ui_heartbeat=time.monotonic()

        frame = ttk.Frame(self.root, padding=22)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Người Bạn Đồng Hành", font=("Segoe UI", 19, "bold")).pack(anchor="w")
        ttk.Label(frame, text="Agent minh bạch trên máy của trẻ", foreground="#41685b").pack(anchor="w", pady=(2, 18))

        self.status = tk.StringVar(value="Đang khởi động…")
        ttk.Label(frame, textvariable=self.status, wraplength=460).pack(anchor="w", pady=(0, 16))

        self.remaining = tk.StringVar(value="Thời gian còn lại: đang tải")
        ttk.Label(frame, textvariable=self.remaining, font=("Segoe UI", 13, "bold")).pack(anchor="w", pady=4)
        ttk.Label(
            frame,
            text="Thu thập: tên ứng dụng, thời lượng, thời điểm.\nKhông thu: phím bấm, ảnh màn hình, nội dung hoặc tiêu đề cửa sổ.",
            foreground="#59665e",
        ).pack(anchor="w", pady=(8, 20))

        buttons = ttk.Frame(frame)
        buttons.pack(anchor="w")
        ttk.Button(buttons, text="Mở giao diện của trẻ", command=self.open_child_view).pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text="Mở dashboard phụ huynh", command=self.open_dashboard).pack(side="left")

        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.agent = agent_factory(self.config, self.on_status)
        self.start_tray()
        self.agent.visible = lambda: self.tray_ready and self.ui_alive and not self.stop_event.is_set() and time.monotonic()-self.ui_heartbeat<5
        self.root.after(1000,self.heartbeat)
        self.worker=threading.Thread(target=self.agent.run_forever,args=(self.stop_event,),daemon=True)
        self.start_deadline=time.monotonic()+5
        self.root.after(100,self.start_worker)

    def start_worker(self):
        if self.tray_ready:
            self.worker.start()
        elif time.monotonic()<self.start_deadline:
            self.root.after(100,self.start_worker)
        else:
            self.close()

    def start_tray(self):
        if sys.platform!='win32':
            self.status.set('Không có Windows tray; chỉ preview, enforcement tắt.');return
        try:
            import pystray
            from PIL import Image,ImageDraw
            image=Image.new('RGB',(64,64),'#41685b');draw=ImageDraw.Draw(image)
            draw.ellipse((12,12,52,52),fill='#f7e9bd');draw.line((32,20,32,33,42,39),fill='#41685b',width=4)
            menu=pystray.Menu(pystray.MenuItem('Mở cửa sổ OGK',lambda *_:self.enqueue('show',None),default=True),pystray.MenuItem('Dừng Agent',lambda *_:self.enqueue('quit',None)))
            self.tray_icon=pystray.Icon('OGK',image,'OGK đang hoạt động công khai',menu)
            def setup(icon):
                icon.visible=True;self.tray_ready=True
                icon.notify('Agent đang chạy. Chỉ thu metadata tối thiểu; mở cửa sổ OGK để xem trạng thái.','OGK')
            self.tray_icon.run_detached(setup=setup)
        except Exception:
            self.tray_ready=False;self.status.set('Không khởi động được tray; enforcement bị tắt.')

    def enqueue(self,kind,value):
        try:self.messages.put_nowait((kind,value))
        except queue.Full:
            try:self.messages.get_nowait()
            except queue.Empty:pass
            try:self.messages.put_nowait((kind,value))
            except queue.Full:pass

    def on_status(self, message: str, policy: dict | None) -> None:
        self.enqueue('status',(message,policy))

    def heartbeat(self):
        if self.worker.is_alive() and not self.tray_ready:
            self.close();return
        self.ui_heartbeat=time.monotonic()
        if hasattr(self.agent,'perform_ui_actions'):self.agent.perform_ui_actions()
        for _ in range(30):
            try:kind,value=self.messages.get_nowait()
            except queue.Empty:break
            if kind=='quit': self.close();return
            if kind=='show':self.root.deiconify();self.root.lift()
            if kind=='status':
                message,policy=value;self.status.set(message)
                if policy:self.remaining.set(f"Thời gian còn lại: {policy.get('remaining_minutes','?')} phút")
                else:self.remaining.set('Thời gian còn lại: đang chờ xác nhận')
                critical=any(marker in message for marker in ('ân hạn','Ngoài lịch','Ứng dụng','bị hạn chế','Khóa theo yêu cầu','Hết quota'))
                if critical:
                    self.root.deiconify();self.root.lift()
                if self.tray_ready and (critical or any(marker in message for marker in ('Còn không quá','đồng hồ lùi'))):
                    try:self.tray_icon.notify(message,'OGK · Trạng thái và lý do')
                    except Exception:self.tray_ready=False
        if self.ui_alive: self.root.after(100,self.heartbeat)

    def open_child_view(self) -> None:
        child_id = self.agent.policy.get("child_id")
        if type(child_id) is not int or child_id<1:
            self.status.set('Chưa nhận được hồ sơ từ Agent. Hãy kết nối hoặc ghép thiết bị trước.');return
        webbrowser.open(f"{self.agent.config.server_url}/child-view/{child_id}")

    def open_dashboard(self) -> None:
        webbrowser.open(self.agent.config.server_url)

    def close(self) -> None:
        self.ui_alive = False
        self.stop_event.set()
        self.tray_ready=False
        if self.tray_icon:self.tray_icon.stop()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


def main() -> None:
    AgentWindow().run()


if __name__ == "__main__":
    main()

