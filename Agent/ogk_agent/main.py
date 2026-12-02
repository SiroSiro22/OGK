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
from .group_budgets import GroupBudgets
from .cache_crypto import CacheCipher,cache_key
from .transport import request_json,ApiHTTPError


StatusCallback = Callable[[str, dict | None], None]


@dataclass(frozen=True)
class AgentConfig:
    cleanup_token: str = ''
    refresh_token: str = os.getenv('OGK_REFRESH_TOKEN','')
    policy_key: str = os.getenv('OGK_POLICY_KEY','')
    tls_ca_file: str = os.getenv('OGK_TLS_CA_FILE','')
    tls_pin: str = os.getenv('OGK_TLS_CERT_SHA256','')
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
    def __init__(self, path: Path, key=None):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.cipher=CacheCipher(key if key is not None else cache_key(path))
        self.connection = sqlite3.connect(path, check_same_thread=False)
        self.connection.execute('PRAGMA secure_delete=ON')
        self.connection.execute(
            "CREATE TABLE IF NOT EXISTS pending_events ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, payload TEXT NOT NULL, created_at TEXT NOT NULL)"
        )
        self.connection.commit()
        self.lock = threading.Lock()
        self.connection.execute('CREATE TABLE IF NOT EXISTS agent_state (key TEXT PRIMARY KEY,value TEXT NOT NULL)')
        self.connection.execute('CREATE TABLE IF NOT EXISTS cache_meta (key TEXT PRIMARY KEY,value TEXT NOT NULL)')
        self.connection.commit()
        legacy=self.connection.execute("SELECT value FROM cache_meta WHERE key='encryption'").fetchone() is None
        # Upgrade plaintext only once; subsequent plaintext/tampering is refused.
        for item_id, encoded in self.connection.execute("SELECT id, payload FROM pending_events").fetchall():
            payload = json.loads(self.cipher.decode(encoded,'event',legacy))
            if "idempotency_key" not in payload:
                payload["idempotency_key"] = uuid.uuid4().hex
            self.connection.execute("UPDATE pending_events SET payload=? WHERE id=?", (self.cipher.encode(json.dumps(payload,ensure_ascii=False),'event'), item_id))
        for state_key,encoded in self.connection.execute('SELECT key,value FROM agent_state').fetchall():
            decoded=self.cipher.decode(encoded,'state:'+state_key,legacy)
            json.loads(decoded)
            self.connection.execute('UPDATE agent_state SET value=? WHERE key=?',(self.cipher.encode(decoded,'state:'+state_key),state_key))
        self.connection.execute("INSERT OR REPLACE INTO cache_meta(key,value) VALUES ('encryption','1')")
        self.connection.commit()
        if legacy: self.connection.execute('VACUUM')
        self.erased=bool(self.get_state('erased',False))
        self.purge_expired()

    def purge_expired(self,now=None):
        cutoff=((now or datetime.now(timezone.utc))-timedelta(days=90)).isoformat()
        with self.lock:
            self.connection.execute('DELETE FROM pending_events WHERE julianday(created_at)<julianday(?)',(cutoff,))
            self.connection.commit()

    def put(self, payload: dict) -> int:
        payload = dict(payload)
        payload.setdefault("idempotency_key", uuid.uuid4().hex)
        with self.lock:
            if self.erased: return None
            cursor = self.connection.execute(
                "INSERT INTO pending_events(payload, created_at) VALUES (?, ?)",
                (self.cipher.encode(json.dumps(payload,ensure_ascii=False),'event'), datetime.now(timezone.utc).isoformat()),
            )
            self.connection.commit()
            return cursor.lastrowid

    def get_state(self,key,default=None):
        with self.lock:
            row=self.connection.execute('SELECT value FROM agent_state WHERE key=?',(key,)).fetchone()
            return json.loads(self.cipher.decode(row[0],'state:'+key)) if row else default

    def set_state(self,key,value):
        with self.lock:
            if self.erased and key not in ('erased','deletion_receipt'): return
            self.connection.execute('INSERT OR REPLACE INTO agent_state(key,value) VALUES (?,?)',(key,self.cipher.encode(json.dumps(value),'state:'+key)))
            self.connection.commit()

    def wipe(self,receipt):
        with self.lock:
            self.erased=True
            self.connection.execute('PRAGMA secure_delete=ON')
            with self.connection:
                self.connection.execute('DELETE FROM pending_events')
                self.connection.execute('DELETE FROM agent_state')
                for key,value in [('erased',True),('deletion_receipt',receipt)]:
                    self.connection.execute('INSERT INTO agent_state(key,value) VALUES (?,?)',(key,self.cipher.encode(json.dumps(value),'state:'+key)))
            self.connection.execute('PRAGMA wal_checkpoint(TRUNCATE)')
            self.connection.execute('VACUUM')

    def enroll(self,credential,current_device_id=None):
        with self.lock:
            with self.connection:
                same_device=not self.erased and current_device_id==credential['device_id']
                if not same_device: self.connection.execute('DELETE FROM pending_events')
                if same_device: self.connection.execute("DELETE FROM agent_state WHERE key!='time'")
                else: self.connection.execute('DELETE FROM agent_state')
                self.connection.execute('INSERT INTO agent_state(key,value) VALUES (?,?)',('credential',self.cipher.encode(json.dumps(credential),'state:credential')))
            self.erased=False

    def items(self, limit: int = 100) -> list[tuple[int, dict]]:
        with self.lock:
            rows = self.connection.execute(
                "SELECT id, payload FROM pending_events ORDER BY id LIMIT ?", (limit,)
            ).fetchall()
        return [(row[0], json.loads(self.cipher.decode(row[1],'event'))) for row in rows]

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
        self.policy_metadata=None
        self.on_credentials=lambda _value:None
        self.refresh_lock=threading.RLock()

    def _request(self, method: str, path: str, payload: dict | None = None) -> dict:
        attempted=self.config
        try:return request_json(attempted,method,path,payload)
        except ApiHTTPError as exc:
            if exc.status!=401 or not self.config.refresh_token or path.startswith('/api/agent/deletion') or path in ('/api/agent/enroll','/api/agent/token/refresh'):raise
            with self.refresh_lock:
                if self.config.device_token==attempted.device_token:
                    result=request_json(self.config,'POST','/api/agent/token/refresh',{'device_id':self.config.device_id,'refresh_token':self.config.refresh_token})
                    result['cleanup_token']=result.get('cleanup_token') or self.config.cleanup_token
                    self.config=replace(self.config,device_token=result['device_token'],refresh_token=result['refresh_token'],policy_key=result['policy_key'],cleanup_token=result['cleanup_token'])
                    self.on_credentials(result)
            return request_json(self.config,method,path,payload)

    def policy(self) -> dict:
        result=self._request('GET','/api/agent/policy')
        self.policy_metadata=result
        return result

    def heartbeat(self) -> dict:
        return self._request(
            "POST", "/api/agent/heartbeat", {"agent_version": __version__, "status": "online",**getattr(self,'heartbeat_state',{})}
        )

    def event(self, payload: dict) -> dict:
        kind=payload['event_type']
        if kind in ('agent_started','policy_notice'):
            diagnostic_kind='agent_started' if kind=='agent_started' else ('clock_rollback' if payload['subject']=='clock_rollback' else 'preview_notice')
            return self._request('POST','/api/agent/diagnostics',{'idempotency_key':payload['idempotency_key'],'kind':diagnostic_kind,'subject':payload['subject']})
        return self._request('POST','/api/agent/events/v2',self.envelope(payload))

    def envelope(self,payload):
        if not self.policy_metadata: raise urllib.error.URLError('Policy metadata is required before uploading events')
        kind=payload['event_type']
        business={'ts':payload['occurred_at'],'device_id':self.config.device_id,'child_id':self.policy_metadata['child_id'],'type':'app_stop' if kind=='app_usage' else kind,'subject':payload['subject'],'duration_sec':payload['duration_sec'],'policy_id':self.policy_metadata['id']}
        return {'idempotency_key':payload['idempotency_key'],'event':business}

    def events_batch(self,payloads):
        return self._request('POST','/api/agent/events/batch',{'items':[self.envelope(payload) for payload in payloads]})


def foreground_process_name() -> str | None:
    """Return only the foreground process name; never read a window title."""
    if sys.platform != "win32" or psutil is None:
        return None
    try:
        from ctypes import wintypes
        user32=ctypes.windll.user32
        user32.GetForegroundWindow.restype=wintypes.HWND
        user32.GetWindowThreadProcessId.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)]
        user32.GetWindowThreadProcessId.restype=wintypes.DWORD
        hwnd = user32.GetForegroundWindow()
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
            self.config=replace(self.config,device_id=credential['device_id'],device_token=credential['device_token'],refresh_token=credential.get('refresh_token',''),policy_key=credential.get('policy_key',''),cleanup_token=credential.get('cleanup_token',''))
            self.client=ApiClient(self.config)
        self.callback = callback or (lambda message, policy=None: print(message, flush=True))
        self.policy: dict = {}
        self.last_subject: str | None = None
        self.counter = ActiveCounter()
        self.group_budgets=GroupBudgets(self.queue)
        self.warning_markers = set()
        boot=str(int(psutil.boot_time())) if psutil else 'unknown'
        self.time_runtime=TimeRuntime(self.queue,self.config.policy_key or self.config.device_token,self.config.device_id,boot)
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
        self.client.on_credentials=self.credentials_rotated
        self.last_heartbeat=float('-inf')
        self.visible=lambda:False
        self.lock_adapter=self.windows_lock
        self.session_probe=lambda:(active_session(),foreground_process_name())

    def credentials_rotated(self,result):
        if self.erased_event.is_set():return
        previous=self.queue.get_state('credential',{})
        if previous.get('fingerprint'):result['fingerprint']=previous['fingerprint']
        self.config=self.client.config
        self.queue.set_state('credential',result)

    def enrollment_payload(self,code):
        credential=self.queue.get_state('credential',{})
        fingerprint=credential.get('fingerprint') or self.queue.get_state('installation_fingerprint')
        if not fingerprint:
            fingerprint=hashlib.sha256(uuid.uuid4().bytes).hexdigest()
            self.queue.set_state('installation_fingerprint',fingerprint)
        return {'code':code.strip().upper(),'fingerprint':fingerprint}

    @staticmethod
    def windows_lock():
        if sys.platform!='win32':return False
        from ctypes import wintypes
        lock=ctypes.windll.user32.LockWorkStation
        lock.argtypes=[];lock.restype=wintypes.BOOL
        return bool(lock())

    def notify(self, message: str) -> None:
        self.callback(message, self.policy or None)

    def flush_queue(self) -> None:
        self.queue.purge_expired()
        deadline=time.monotonic()+2
        batch=[]
        for item_id, payload in self.queue.items(50):
            if payload['event_type'] not in ('agent_started','policy_notice'):
                batch.append((item_id,payload));continue
            try:
                self.client.event(payload)
                self.queue.remove(item_id)
                if time.monotonic() >= deadline: break
            except (OSError, urllib.error.URLError, urllib.error.HTTPError):
                break
        if batch:
            try:
                response=self.client.events_batch([payload for _,payload in batch])
                accepted=set(response['accepted_keys'])
                for item_id,payload in batch:
                    if payload['idempotency_key'] in accepted:self.queue.remove(item_id)
            except (OSError,ValueError,KeyError,urllib.error.URLError):pass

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
        username=self.config.child_windows_user or (psutil.Process().username() if psutil and sys.platform=='win32' else '')
        snapshots=self.apps.snapshots(username)
        if not self.erased_event.is_set(): self.app_snapshots=snapshots
        else: self.apps.cache.clear()

    def delete_if_requested(self):
        receipt=self.queue.get_state('deletion_receipt')
        if receipt:
            self.client._request('POST','/api/agent/deletion/'+receipt['deletion_id']+'/ack',{})
            self.queue.set_state('deletion_receipt',None)
            self.config=replace(self.config,device_token='',refresh_token='',policy_key='',cleanup_token='');self.client=ApiClient(self.config)
            self.notify('Server đã xác nhận cache được xóa. Agent ngừng thu thập; đóng cửa sổ khi kết thúc.')
            return True
        if self.erased_event.is_set(): return True
        command=self.client._request('GET','/api/agent/deletion')
        body=dict(command);signature=body.pop('signature','')
        expected=hmac.new((self.config.cleanup_token or self.config.device_token).encode(),json.dumps(body,sort_keys=True,separators=(',',':')).encode(),hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature,expected) or body.get('device_id')!=self.config.device_id:
            raise ValueError('Deletion signature mismatch')
        if body.get('command')!='delete_cache': return False
        self.erased_event.set();self.dns_valid=False
        self.time_runtime.suspend_deleted();self.policy={};self.app_snapshots=[]
        self.counter=ActiveCounter();self.app_controller=ApplicationController()
        self.group_budgets.clear()
        self.apps.cache.clear()
        self.queue.wipe({'deletion_id':body['deletion_id'],'device_id':self.config.device_id,'device_token':self.config.device_token if not self.config.cleanup_token else '', 'cleanup_token':self.config.cleanup_token})
        if self.dns_proxy:
            self.dns_proxy.stop();self.dns_proxy=None
        self.notify('Đã xóa cache cục bộ. Đang gửi xác nhận tới server.')
        return self.delete_if_requested()

    def refresh(self) -> None:
        if self.delete_if_requested(): return
        self.client.heartbeat_state={'used_seconds_today':int(self.time_runtime.state['used']),'policy_version':int(self.policy.get('version',0)),'activity':getattr(self,'activity','unknown')}
        try:
            if time.monotonic()-self.last_heartbeat>=60:
                self.client.heartbeat();self.last_heartbeat=time.monotonic()
            incoming=self.client.policy()
        except ApiHTTPError as exc:
            if exc.status==401:
                with self.time_runtime.mutex:
                    self.time_runtime.policy=None;self.time_runtime.cache=None
                    self.queue.set_state('signed_policy',None)
                self.policy={}
            raise
        self.time_runtime.accept(incoming,time.time(),time.monotonic())
        self.policy = incoming
        for day,groups in self.group_budgets.snapshots(self.time_runtime.state['day']):
            if groups and not self.erased_event.is_set():
                try:self.client._request('POST','/api/agent/budgets',{'day':day,'seconds':groups})
                except ApiHTTPError as exc:
                    if exc.status!=422:raise
                    self.notify('Counter nhóm ngoài ngày hợp lệ chưa được nhận; sự kiện thường vẫn đồng bộ.')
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
        if not self.erased_event.is_set():
            from .commands import CommandConsumer
            threading.Thread(target=CommandConsumer(self).run,args=(stop,),daemon=True).start()
        next_sync=0.0
        sync_thread=None
        app_thread=None
        next_app_scan=0.0
        previous_event_subject=None
        while not stop.is_set():
            now=time.monotonic()
            if self.erased_event.is_set():
                if now>=next_sync and (sync_thread is None or not sync_thread.is_alive()):
                    sync_thread=threading.Thread(target=self.run_once,daemon=True);sync_thread.start();next_sync=now+self.config.poll_seconds
                stop.wait(1);continue
            before=sum(self.counter.pending.values())
            counted_subject=self.counter.previous_subject
            active,subject=self.session_probe()
            self.activity='active' if active else 'idle'
            self.counter.sample(now,active,subject)
            if active and subject and subject!=previous_event_subject:self.queue_app_event('app_start',subject)
            previous_event_subject=subject if active else None
            active_delta=max(0,sum(self.counter.pending.values())-before)
            decision=self.time_runtime.tick(time.time(),now,active_delta)
            self.dns_valid=decision['valid']
            rules=(self.time_runtime.policy or {}).get('application_rules',[])
            budget_policy=self.time_runtime.policy or {}
            exhausted=self.group_budgets.sample(self.time_runtime.state['day'],active_delta,counted_subject,self.app_snapshots,budget_policy) if decision['valid'] else set()
            if decision['valid'] and self.visible() and (rules or budget_policy.get('application_budgets')) and now>=next_app_scan and (app_thread is None or not app_thread.is_alive()):
                app_thread=threading.Thread(target=self.scan_apps,daemon=True);app_thread.start();next_app_scan=now+2
            controller_user=self.config.child_windows_user or (self.app_snapshots[0].username if not self.config.application_enforcement and self.app_snapshots else '')
            self.app_controller.tick(self.app_snapshots,rules,now,username=controller_user,valid=decision['valid'],visible=self.visible() and not self.erased_event.is_set(),enabled=self.config.application_enforcement,notify=self.notify,terminate=lambda snapshot:False if self.erased_event.is_set() else self.apps.terminate(snapshot),record=self.queue_app_event,updated_by=(self.time_runtime.policy or {}).get('updated_by','Phụ huynh'),exhausted_groups=exhausted)
            for message in decision['notices']:
                if 'đồng hồ lùi' not in message or not self.rollback_seen: self.notify(message)
                if 'Còn không quá' in message:self.queue_app_event('quota_warning','')
            if decision['rollback'] and not self.rollback_seen:
                self.queue.put({'idempotency_key':uuid.uuid4().hex,'event_type':'policy_notice','subject':'clock_rollback','duration_sec':0,'occurred_at':datetime.now(timezone.utc).isoformat()})
            self.rollback_seen=decision['rollback']
            if decision['reason'] and decision['reason']!=self.last_decision:
                self.reason_since=now
                self.notify(f"{decision['reason']} · Người đặt: {self.policy.get('updated_by','Phụ huynh')} · {'khóa opt-in' if self.config.enforcement_enabled else 'preview'}")
            if not decision['valid'] and self.last_decision!='offline':
                self.notify('Policy chưa xác minh hoặc cache hết hạn/khác phiên Windows. Không áp hạn chế.')
            self.last_decision=decision['reason'] if decision['valid'] else 'offline'
            if decision['reason'] and self.reason_since is not None and now-self.reason_since>=2:
                if self.time_runtime.enforce(decision,self.config.enforcement_enabled,self.visible(),self.lock_adapter):self.queue_app_event('locked','')
            if now >= next_sync:
                self.queue.purge_expired()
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
            result=agent.client._request('POST','/api/agent/enroll',agent.enrollment_payload(args.pair_code))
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

