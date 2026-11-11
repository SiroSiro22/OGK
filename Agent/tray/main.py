from __future__ import annotations

import threading
import time
import tkinter as tk
import webbrowser
from tkinter import ttk

from ogk_agent.main import AgentConfig, TransparentAgent


class AgentWindow:
    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.title("OGK Agent — đang hoạt động công khai")
        self.root.geometry("520x360")
        self.root.minsize(480, 330)
        self.config = AgentConfig()
        self.stop_event = threading.Event()
        self.ui_alive = True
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
        self.agent = TransparentAgent(self.config, self.on_status)
        self.agent.visible = lambda: self.ui_alive and not self.stop_event.is_set() and time.monotonic()-self.ui_heartbeat<5
        self.root.after(1000,self.heartbeat)
        threading.Thread(target=self.agent.run_forever, args=(self.stop_event,), daemon=True).start()

    def on_status(self, message: str, policy: dict | None) -> None:
        self.root.after(0, self.status.set, message)
        if policy:
            value = policy.get("remaining_minutes", "?")
            self.root.after(0, self.remaining.set, f"Thời gian còn lại: {value} phút")

    def heartbeat(self):
        self.ui_heartbeat=time.monotonic()
        if self.ui_alive: self.root.after(1000,self.heartbeat)

    def open_child_view(self) -> None:
        child_id = self.agent.policy.get("child_id", 1)
        webbrowser.open(f"{self.config.server_url}/child-view/{child_id}")

    def open_dashboard(self) -> None:
        webbrowser.open(self.config.server_url)

    def close(self) -> None:
        self.ui_alive = False
        self.stop_event.set()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


def main() -> None:
    AgentWindow().run()


if __name__ == "__main__":
    main()

