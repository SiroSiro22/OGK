from __future__ import annotations

import argparse
import ctypes
import json
import hashlib
import hmac
import os
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

try:
    import psutil
except ImportError:  # pragma: no cover - handled by the startup message
    psutil = None

from . import __version__
from .active_time import ActiveCounter, active_session, schedule_allows
from .time_runtime import TimeRuntime
from .app_policy import ApplicationController,WindowsApps


StatusCallback = Callable[[str, dict | None], None]


@dataclass(frozen=True)
class AgentConfig:
    dns_enabled: bool = os.getenv('OGK_ENABLE_DNS_PROXY','0')=='1'
    dns_upstream: str = os.getenv('OGK_DNS_UPSTREAM','')
    dns_port: int = int(os.getenv('OGK_DNS_PORT','53'))
    application_enforcement: bool = os.getenv('OGK_ENABLE_APPLICATION_ENFORCEMENT','0')=='1'
    child_windows_user: str = os.getenv('OGK_CHILD_WINDOWS_USER','')
    enforcement_enabled: bool = os.getenv('OGK_ENABLE_WINDOWS_ENFORCEMENT','0') == '1'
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
        self.connection.execute('CREATE TABLE IF NOT EXISTS agent_state (key TEXT PRIMARY KEY,value TEXT NOT NULL)')
        self.connection.commit()
        self.erased=bool(self.get_state('erased',False))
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
            if self.erased: return None
            cursor = self.connection.execute(
                "INSERT INTO pending_events(payload, created_at) VALUES (?, ?)",
                (json.dumps(payload, ensure_ascii=False), datetime.now(timezone.utc).isoformat()),
            )
            self.connection.commit()
            return cursor.lastrowid

    def get_state(self,key,default=None):
        with self.lock:
            row=self.connection.execute('SELECT value FROM agent_state WHERE key=?',(key,)).fetchone()
            return json.loads(row[0]) if row else default

    def set_state(self,key,value):
        with self.lock:
            if self.erased and key not in ('erased','deletion_receipt'): return
            self.connection.execute('INSERT OR REPLACE INTO agent_state(key,value) VALUES (?,?)',(key,json.dumps(value)))
            self.connection.commit()

    def wipe(self,receipt):
        with self.lock:
            self.erased=True
            self.connection.execute('PRAGMA secure_delete=ON')
            with self.connection:
                self.connection.execute('DELETE FROM pending_events')
                self.connection.execute('DELETE FROM agent_state')
                for key,value in [('erased',True),('deletion_receipt',receipt)]:
                    self.connection.execute('INSERT INTO agent_state(key,value) VALUES (?,?)',(key,json.dumps(value)))
            self.connection.execute('PRAGMA wal_checkpoint(TRUNCATE)')
            self.connection.execute('VACUUM')

    def enroll(self,credential,current_device_id=None):
        with self.lock:
            with self.connection:
                same_device=not self.erased and current_device_id==credential['device_id']
                if not same_device: self.connection.execute('DELETE FROM pending_events')
                if same_device: self.connection.execute("DELETE FROM agent_state WHERE key!='time'")
                else: self.connection.execute('DELETE FROM agent_state')
                self.connection.execute('INSERT INTO agent_state(key,value) VALUES (?,?)',('credential',json.dumps(credential)))
            self.erased=False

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
        credential=self.queue.get_state('credential') or self.queue.get_state('deletion_receipt')
        if credential:
            self.config=replace(self.config,device_id=credential['device_id'],device_token=credential['device_token'])
            self.client=ApiClient(self.config)
        self.callback = callback or (lambda message, policy=None: print(message, flush=True))
        self.policy: dict = {}
        self.last_subject: str | None = None
        self.counter = ActiveCounter()
        self.warning_markers = set()
        boot=str(int(psutil.boot_time())) if psutil else 'unknown'
        self.time_runtime=TimeRuntime(self.queue,self.config.device_token,self.config.device_id,boot)
        if self.time_runtime.policy: self.policy=dict(self.time_runtime.policy)
        self.last_decision=None
        self.reason_since=None
        self.rollback_seen=False
        self.apps=WindowsApps()
        self.app_controller=ApplicationController()
        self.app_snapshots=[]
        self.dns_valid=False
        self.dns_proxy=None
        self.erased_event=threading.Event()
        if self.queue.erased:
            self.erased_event.set();self.time_runtime.suspend_deleted()
        self.visible=lambda:False
        self.lock_adapter=self.windows_lock

    @staticmethod
    def windows_lock():
        return sys.platform=='win32' and bool(ctypes.windll.user32.LockWorkStation())

    def notify(self, message: str) -> None:
        self.callback(message, self.policy or None)

    def flush_queue(self) -> None:
        deadline=time.monotonic()+2
        for item_id, payload in self.queue.items():
            try:
                self.client.event(payload)
                self.queue.remove(item_id)
                if time.monotonic() >= deadline: break
            except (OSError, urllib.error.URLError, urllib.error.HTTPError):
                break

    def send_event(self, event_type: str, subject: str, duration_sec: int = 0) -> None:
        if self.erased_event.is_set(): return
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

    def queue_app_event(self,event_type,subject):
        self.queue.put({'idempotency_key':uuid.uuid4().hex,'event_type':event_type,'subject':subject[:128].lower(),'duration_sec':0,'occurred_at':datetime.now(timezone.utc).isoformat()})

    def scan_apps(self):
        snapshots=self.apps.snapshots(self.config.child_windows_user)
        if not self.erased_event.is_set(): self.app_snapshots=snapshots
        else: self.apps.cache.clear()

    def delete_if_requested(self):
        receipt=self.queue.get_state('deletion_receipt')
        if receipt:
            self.client._request('POST','/api/agent/deletion/'+receipt['deletion_id']+'/ack',{})
            self.queue.set_state('deletion_receipt',None)
            self.config=replace(self.config,device_token='');self.client=ApiClient(self.config)
            self.notify('Server đã xác nhận cache được xóa. Agent ngừng thu thập; đóng cửa sổ khi kết thúc.')
            return True
        if self.erased_event.is_set(): return True
        command=self.client._request('GET','/api/agent/deletion')
        body=dict(command);signature=body.pop('signature','')
        expected=hmac.new(self.config.device_token.encode(),json.dumps(body,sort_keys=True,separators=(',',':')).encode(),hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature,expected) or body.get('device_id')!=self.config.device_id:
            raise ValueError('Deletion signature mismatch')
        if body.get('command')!='delete_cache': return False
        self.erased_event.set();self.dns_valid=False
        self.time_runtime.suspend_deleted();self.policy={};self.app_snapshots=[]
        self.counter=ActiveCounter();self.app_controller=ApplicationController()
        self.apps.cache.clear()
        self.queue.wipe({'deletion_id':body['deletion_id'],'device_id':self.config.device_id,'device_token':self.config.device_token})
        if self.dns_proxy:
            self.dns_proxy.stop();self.dns_proxy=None
        self.notify('Đã xóa cache cục bộ. Đang gửi xác nhận tới server.')
        return self.delete_if_requested()

    def refresh(self) -> None:
        if self.delete_if_requested(): return
        self.client.heartbeat()
        incoming=self.client.policy()
        self.time_runtime.accept(incoming,time.time(),time.monotonic())
        self.policy = incoming
        self.flush_queue()

    def check_policy_notice(self, process_name: str) -> None:
        blocked = set(self.policy.get("blocked_apps", []))
        signed=bool(self.policy.get('signature') or self.policy.get('issued_at'))
        out_of_time = not signed and self.policy.get("remaining_minutes", 1) <= 0
        local = datetime.now(timezone.utc).astimezone(timezone(timedelta(minutes=420)))
        slots = self.policy.get('weekly_slots')
        outside = bool(not signed and slots and not schedule_allows(slots,local))
        if process_name in blocked or out_of_time or outside:
            reason = "ứng dụng nằm trong danh sách giới hạn" if process_name in blocked else ("ngoài lịch tuần" if outside else "đã hết thời gian hôm nay")
            marker = f"{process_name}:{reason}"
            if marker != self.last_subject:
                self.notify(f"CẢNH BÁO MINH BẠCH: {process_name} — {reason}. Agent lab không tự đóng ứng dụng.")
                self.send_event("policy_notice", process_name)
                self.last_subject = marker
        else:
            self.last_subject = None
        if signed: return
        remaining=self.policy.get('remaining_minutes',1440)
        for threshold in (10,5,1):
            marker=(local.date().isoformat(),threshold)
            if 0 < remaining <= threshold and marker not in self.warning_markers:
                self.warning_markers.add(marker)
                self.notify(f"Còn không quá {threshold} phút sử dụng hôm nay.")

    def run_once(self) -> None:
        try:
            self.refresh()
            if self.erased_event.is_set(): return
            process_name = foreground_process_name()
            self.notify(
                f"Đã kết nối. Còn {self.policy.get('remaining_minutes', '?')} phút; "
                f"cache chờ gửi: {self.queue.count()} sự kiện."
            )
            if process_name:
                self.check_policy_notice(process_name)
        except (OSError, urllib.error.URLError, urllib.error.HTTPError, ValueError) as exc:
            if self.erased_event.is_set(): self.notify('Cache đã xóa; đang chờ kết nối để server nhận xác nhận.')
            else: self.notify(f"Server chưa sẵn sàng; đang dùng cache offline ({type(exc).__name__}).")

    def run_forever(self, stop_event: threading.Event | None = None) -> None:
        if psutil is None:
            raise RuntimeError("Thiếu psutil. Hãy cài requirements.txt trước khi chạy Agent.")
        stop = stop_event or threading.Event()
        if self.config.dns_enabled and not self.erased_event.is_set():
            from .dns_proxy import DNSProxy,LabResolver
            if not self.config.dns_upstream: raise RuntimeError('Set OGK_DNS_UPSTREAM to the approved lab DNS IPv4 address.')
            self.dns_proxy=DNSProxy(LabResolver(lambda:(self.time_runtime.policy or {},self.dns_valid and self.visible() and not self.erased_event.is_set()),self.config.dns_upstream,record=self.queue_app_event,notify=self.notify),port=self.config.dns_port)
            self.dns_proxy.start()
            self.notify(f'DNS lab đang nghe 127.0.0.1:{self.config.dns_port}; không tự đổi DNS adapter.')
        self.notify(
            "OGK Agent đang chạy công khai. Chỉ ghi tên tiến trình, thời lượng và thời điểm; "
            "không đọc phím, tiêu đề cửa sổ hoặc chụp màn hình."
        )
        self.send_event("agent_started", f"ogk-agent/{__version__}")
        next_sync=0.0
        sync_thread=None
        app_thread=None
        next_app_scan=0.0
        while not stop.is_set():
            now=time.monotonic()
            if self.erased_event.is_set():
                if now>=next_sync and (sync_thread is None or not sync_thread.is_alive()):
                    sync_thread=threading.Thread(target=self.run_once,daemon=True);sync_thread.start();next_sync=now+self.config.poll_seconds
                stop.wait(1);continue
            before=sum(self.counter.pending.values())
            self.counter.sample(now,active_session(),foreground_process_name())
            active_delta=max(0,sum(self.counter.pending.values())-before)
            decision=self.time_runtime.tick(time.time(),now,active_delta)
            self.dns_valid=decision['valid']
            rules=(self.time_runtime.policy or {}).get('application_rules',[])
            if decision['valid'] and self.visible() and rules and now>=next_app_scan and (app_thread is None or not app_thread.is_alive()):
                app_thread=threading.Thread(target=self.scan_apps,daemon=True);app_thread.start();next_app_scan=now+2
            self.app_controller.tick(self.app_snapshots,rules,now,username=self.config.child_windows_user,valid=decision['valid'],visible=self.visible() and not self.erased_event.is_set(),enabled=self.config.application_enforcement,notify=self.notify,terminate=lambda snapshot:False if self.erased_event.is_set() else self.apps.terminate(snapshot),record=self.queue_app_event)
            for message in decision['notices']:
                if 'đồng hồ lùi' not in message or not self.rollback_seen: self.notify(message)
            if decision['rollback'] and not self.rollback_seen:
                self.queue.put({'idempotency_key':uuid.uuid4().hex,'event_type':'policy_notice','subject':'clock_rollback','duration_sec':0,'occurred_at':datetime.now(timezone.utc).isoformat()})
            self.rollback_seen=decision['rollback']
            if decision['reason'] and decision['reason']!=self.last_decision:
                self.reason_since=now
                self.notify(f"{decision['reason']} · Người đặt: parent@ogk.local · {'khóa opt-in' if self.config.enforcement_enabled else 'preview'}")
            if not decision['valid'] and self.last_decision!='offline':
                self.notify('Policy chưa xác minh hoặc cache hết hạn/khác phiên Windows. Không áp hạn chế.')
            self.last_decision=decision['reason'] if decision['valid'] else 'offline'
            if decision['reason'] and self.reason_since is not None and now-self.reason_since>=2:
                self.time_runtime.enforce(decision,self.config.enforcement_enabled,self.visible(),self.lock_adapter)
            if now >= next_sync:
                for subject,seconds in self.counter.drain():
                    self.queue.put({'idempotency_key':uuid.uuid4().hex,'event_type':'app_usage','subject':subject,'duration_sec':seconds,'occurred_at':datetime.now(timezone.utc).isoformat()})
                if sync_thread is None or not sync_thread.is_alive():
                    sync_thread=threading.Thread(target=self.run_once,daemon=True)
                    sync_thread.start()
                next_sync=now+self.config.poll_seconds
            stop.wait(1)
        for subject, seconds in self.counter.drain():
            self.queue.put({'idempotency_key':uuid.uuid4().hex,'event_type':'app_usage','subject':subject,'duration_sec':seconds,'occurred_at':datetime.now(timezone.utc).isoformat()})
        self.dns_valid=False
        if self.dns_proxy: self.dns_proxy.stop()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="OGK transparent Windows Agent (lab MVP)")
    parser.add_argument("--once", action="store_true", help="Đồng bộ một lần rồi thoát")
    parser.add_argument('--pair-code',help='Redeem an eight-character lab pairing code, then exit')
    args = parser.parse_args()
    agent = TransparentAgent()
    try:
        if args.pair_code:
            if agent.queue.get_state('deletion_receipt'): agent.delete_if_requested()
            result=agent.client._request('POST','/api/agent/enroll',{'code':args.pair_code.strip().upper()})
            agent.queue.enroll(result,current_device_id=agent.config.device_id)
            print('Pairing complete. Restart the visible Agent window. Device: '+result['device_id'])
            return 0
        if args.once:
            agent.send_event("agent_started", f"ogk-agent/{__version__}")
            agent.run_once()
        else:
            agent.run_forever()
    except KeyboardInterrupt:
        print("Đã dừng OGK Agent.")
    except (RuntimeError,OSError,urllib.error.URLError,ValueError) as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

