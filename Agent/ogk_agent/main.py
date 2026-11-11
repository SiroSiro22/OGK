from __future__ import annotations

import argparse
import ctypes
import json
import os
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

try:
    import psutil
except ImportError:  # pragma: no cover - handled by the startup message
    psutil = None

from . import __version__
from .active_time import ActiveCounter, active_session, schedule_allows


StatusCallback = Callable[[str, dict | None], None]


@dataclass(frozen=True)
class AgentConfig:
    server_url: str = os.getenv("OGK_SERVER_URL", "http://127.0.0.1:8000").rstrip("/")
    device_id: str = os.getenv("OGK_DEVICE_ID", "demo-device-001")
    device_token: str = os.getenv("OGK_DEVICE_TOKEN", "demo-device-token")
    poll_seconds: int = max(5, int(os.getenv("OGK_POLL_SECONDS", "15")))
    cache_path: Path = Path(
        os.getenv("OGK_AGENT_CACHE", str(Path(__file__).resolve().parents[1] / "cache" / "agent-cache.db"))
    )


class OfflineQueue:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(path, check_same_thread=False)
        self.connection.execute(
            "CREATE TABLE IF NOT EXISTS pending_events ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, payload TEXT NOT NULL, created_at TEXT NOT NULL)"
        )
        self.connection.commit()
        self.lock = threading.Lock()
        # Upgrade legacy queued rows once so every retry keeps the same identity.
        for item_id, encoded in self.connection.execute("SELECT id, payload FROM pending_events").fetchall():
            payload = json.loads(encoded)
            if "idempotency_key" not in payload:
                payload["idempotency_key"] = uuid.uuid4().hex
                self.connection.execute("UPDATE pending_events SET payload=? WHERE id=?", (json.dumps(payload, ensure_ascii=False), item_id))
        self.connection.commit()

    def put(self, payload: dict) -> int:
        payload = dict(payload)
        payload.setdefault("idempotency_key", uuid.uuid4().hex)
        with self.lock:
            cursor = self.connection.execute(
                "INSERT INTO pending_events(payload, created_at) VALUES (?, ?)",
                (json.dumps(payload, ensure_ascii=False), datetime.now(timezone.utc).isoformat()),
            )
            self.connection.commit()
            return cursor.lastrowid

    def items(self, limit: int = 100) -> list[tuple[int, dict]]:
        with self.lock:
            rows = self.connection.execute(
                "SELECT id, payload FROM pending_events ORDER BY id LIMIT ?", (limit,)
            ).fetchall()
        return [(row[0], json.loads(row[1])) for row in rows]

    def remove(self, item_id: int) -> None:
        with self.lock:
            self.connection.execute("DELETE FROM pending_events WHERE id = ?", (item_id,))
            self.connection.commit()

    def count(self) -> int:
        with self.lock:
            return int(self.connection.execute("SELECT COUNT(*) FROM pending_events").fetchone()[0])


class ApiClient:
    def __init__(self, config: AgentConfig):
        self.config = config

    def _request(self, method: str, path: str, payload: dict | None = None) -> dict:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(
            f"{self.config.server_url}{path}",
            data=data,
            method=method,
            headers={
                "Content-Type": "application/json",
                "X-Device-ID": self.config.device_id,
                "X-Device-Token": self.config.device_token,
                "User-Agent": f"OGK-Agent/{__version__}",
            },
        )
        with urllib.request.urlopen(request, timeout=4) as response:
            return json.loads(response.read().decode("utf-8"))

    def policy(self) -> dict:
        return self._request("GET", "/api/agent/policy")

    def heartbeat(self) -> dict:
        return self._request(
            "POST", "/api/agent/heartbeat", {"agent_version": __version__, "status": "online"}
        )

    def event(self, payload: dict) -> dict:
        return self._request("POST", "/api/agent/events", payload)


def foreground_process_name() -> str | None:
    """Return only the foreground process name; never read a window title."""
    if sys.platform != "win32" or psutil is None:
        return None
    try:
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        pid = ctypes.c_ulong()
        ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value:
            return None
        return psutil.Process(pid.value).name().lower()[:128]
    except (OSError, psutil.Error):
        return None


class TransparentAgent:
    def __init__(self, config: AgentConfig | None = None, callback: StatusCallback | None = None):
        self.config = config or AgentConfig()
        self.client = ApiClient(self.config)
        self.queue = OfflineQueue(self.config.cache_path)
        self.callback = callback or (lambda message, policy=None: print(message, flush=True))
        self.policy: dict = {}
        self.last_subject: str | None = None
        self.counter = ActiveCounter()
        self.warning_markers = set()

    def notify(self, message: str) -> None:
        self.callback(message, self.policy or None)

    def flush_queue(self) -> None:
        for item_id, payload in self.queue.items():
            try:
                self.client.event(payload)
                self.queue.remove(item_id)
            except (OSError, urllib.error.URLError, urllib.error.HTTPError):
                break

    def send_event(self, event_type: str, subject: str, duration_sec: int = 0) -> None:
        payload = {
            "idempotency_key": uuid.uuid4().hex,
            "event_type": event_type,
            "subject": subject[:128],
            "duration_sec": max(0, min(duration_sec, 3600)),
            "occurred_at": datetime.now(timezone.utc).isoformat(),
        }
        item_id = self.queue.put(payload)
        try:
            self.client.event(payload)
            self.queue.remove(item_id)
        except (OSError, urllib.error.URLError, urllib.error.HTTPError):
            pass

    def refresh(self) -> None:
        self.client.heartbeat()
        self.flush_queue()
        self.policy = self.client.policy()

    def check_policy_notice(self, process_name: str) -> None:
        blocked = set(self.policy.get("blocked_apps", []))
        out_of_time = self.policy.get("remaining_minutes", 1) <= 0
        local = datetime.now(timezone.utc).astimezone(timezone(timedelta(minutes=420)))
        slots = self.policy.get('weekly_slots')
        outside = bool(slots and not schedule_allows(slots,local))
        if process_name in blocked or out_of_time or outside:
            reason = "ứng dụng nằm trong danh sách giới hạn" if process_name in blocked else ("ngoài lịch tuần" if outside else "đã hết thời gian hôm nay")
            marker = f"{process_name}:{reason}"
            if marker != self.last_subject:
                self.notify(f"CẢNH BÁO MINH BẠCH: {process_name} — {reason}. Agent lab không tự đóng ứng dụng.")
                self.send_event("policy_notice", process_name)
                self.last_subject = marker
        else:
            self.last_subject = None
        remaining=self.policy.get('remaining_minutes',1440)
        for threshold in (10,5,1):
            marker=(local.date().isoformat(),threshold)
            if 0 < remaining <= threshold and marker not in self.warning_markers:
                self.warning_markers.add(marker)
                self.notify(f"Còn không quá {threshold} phút sử dụng hôm nay.")

    def run_once(self) -> None:
        try:
            self.refresh()
            process_name = foreground_process_name()
            for subject, seconds in self.counter.drain():
                self.send_event('app_usage',subject,seconds)
            self.notify(
                f"Đã kết nối. Còn {self.policy.get('remaining_minutes', '?')} phút; "
                f"cache chờ gửi: {self.queue.count()} sự kiện."
            )
            if process_name:
                self.check_policy_notice(process_name)
        except (OSError, urllib.error.URLError, urllib.error.HTTPError) as exc:
            for subject, seconds in self.counter.drain():
                self.send_event('app_usage',subject,seconds)
            self.notify(f"Server chưa sẵn sàng; đang dùng cache offline ({type(exc).__name__}).")

    def run_forever(self, stop_event: threading.Event | None = None) -> None:
        if psutil is None:
            raise RuntimeError("Thiếu psutil. Hãy cài requirements.txt trước khi chạy Agent.")
        stop = stop_event or threading.Event()
        self.notify(
            "OGK Agent đang chạy công khai. Chỉ ghi tên tiến trình, thời lượng và thời điểm; "
            "không đọc phím, tiêu đề cửa sổ hoặc chụp màn hình."
        )
        self.send_event("agent_started", f"ogk-agent/{__version__}")
        next_sync=0.0
        while not stop.is_set():
            now=time.monotonic()
            self.counter.sample(now,active_session(),foreground_process_name())
            if now >= next_sync:
                self.run_once()
                next_sync=time.monotonic()+self.config.poll_seconds
            stop.wait(1)
        for subject, seconds in self.counter.drain():
            self.send_event('app_usage',subject,seconds)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="OGK transparent Windows Agent (lab MVP)")
    parser.add_argument("--once", action="store_true", help="Đồng bộ một lần rồi thoát")
    args = parser.parse_args()
    agent = TransparentAgent()
    try:
        if args.once:
            agent.send_event("agent_started", f"ogk-agent/{__version__}")
            agent.run_once()
        else:
            agent.run_forever()
    except KeyboardInterrupt:
        print("Đã dừng OGK Agent.")
    except RuntimeError as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

