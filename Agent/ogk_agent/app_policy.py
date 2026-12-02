"""Transparent SHA-256 app rules; termination requires explicit adapter opt-in."""
import hashlib
import os
import sys
from dataclasses import dataclass
from pathlib import Path

PROTECTED={'system','registry','idle','csrss.exe','winlogon.exe','wininit.exe','services.exe','lsass.exe','svchost.exe','smss.exe','dwm.exe','explorer.exe','taskmgr.exe','sihost.exe','fontdrvhost.exe','conhost.exe','python.exe','pythonw.exe','powershell.exe','pwsh.exe'}
APP_GROUP_LABELS={'education':'Học tập','entertainment':'Giải trí','social':'Mạng xã hội','games':'Trò chơi','age_inappropriate':'Không phù hợp lứa tuổi','unclassified':'Chưa phân loại'}


def file_sha256(path):
    result=hashlib.sha256()
    with open(path,'rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''): result.update(block)
    return result.hexdigest()


@dataclass(frozen=True)
class AppSnapshot:
    pid:int
    created:float
    name:str
    username:str
    path:str
    sha256:str


def protected(snapshot):
    if snapshot.pid<=4 or snapshot.pid==os.getpid() or snapshot.name.lower() in PROTECTED: return True
    windows=os.getenv('WINDIR',r'C:\Windows').lower().rstrip('\\/')
    return snapshot.path.lower().replace('/','\\').startswith(windows+'\\')


def resolve_rule(rules,digest):
    matches=[rule for rule in rules if rule.get('sha256','').lower()==digest.lower()]
    return next((rule for rule in matches if rule.get('action')=='allow'),matches[0] if matches else None)


class ApplicationController:
    def __init__(self):
        self.pending={}
        self.previewed=set()
        self.completed=set()

    def tick(self,snapshots,rules,now,*,username,valid,visible,enabled,notify,terminate,record,updated_by='Phụ huynh',exhausted_groups=None):
        current={}
        for snapshot in snapshots:
            if not valid or not visible or not username or snapshot.username.casefold()!=username.casefold() or protected(snapshot): continue
            rule=resolve_rule(rules,snapshot.sha256)
            group=(rule or {}).get('group','unclassified')
            if group in (exhausted_groups or set()) and (not rule or rule['action']!='block'):
                rule={**(rule or {}),'action':'block','reason':'Đã hết ngân sách thời gian của nhóm '+APP_GROUP_LABELS.get(group,group)}
            if not rule or rule['action']!='block': continue
            key=(snapshot.pid,snapshot.created,snapshot.sha256,rule['reason'])
            current[key]=self.pending.get(key,now)
            if key not in self.pending:
                notify(f"Ứng dụng {snapshot.name}: {rule['reason']} · Người đặt: {updated_by} · {'đóng sau 5 giây' if enabled else 'preview, chưa đóng ứng dụng'}")
            if not enabled:
                if key not in self.previewed:
                    record('policy_notice',snapshot.name);self.previewed.add(key)
            elif key not in self.completed and now-current[key]>=5:
                if terminate(snapshot):
                    record('blocked_app',snapshot.name)
                    self.completed.add(key)
        self.pending=current
        self.previewed.intersection_update(current)
        self.completed.intersection_update(current)


class WindowsApps:
    def __init__(self): self.cache={}

    def snapshots(self,username):
        if sys.platform!='win32' or not username: return []
        import psutil
        rows=[];active_paths=set()
        for proc in psutil.process_iter(['pid','create_time','name','username','exe']):
            try:
                info=proc.info
                if not info['exe'] or (info['username'] or '').casefold()!=username.casefold(): continue
                candidate=AppSnapshot(info['pid'],info['create_time'],info['name'] or '',info['username'],info['exe'],'')
                if protected(candidate): continue
                path=Path(info['exe']);stat=path.stat()
                marker=(str(path),stat.st_size,stat.st_mtime_ns)
                active_paths.add(marker)
                if marker not in self.cache: self.cache[marker]=file_sha256(path)
                rows.append(AppSnapshot(candidate.pid,candidate.created,candidate.name,candidate.username,candidate.path,self.cache[marker]))
            except (OSError,psutil.Error): continue
        self.cache={key:value for key,value in self.cache.items() if key in active_paths}
        return rows

    def terminate(self,snapshot):
        if sys.platform!='win32' or protected(snapshot): return False
        import psutil
        try:
            proc=psutil.Process(snapshot.pid)
            # Revalidate PID reuse, owner, executable and bytes after notice delay.
            if proc.create_time()!=snapshot.created or proc.username().casefold()!=snapshot.username.casefold(): return False
            path=proc.exe()
            if path.casefold()!=snapshot.path.casefold() or file_sha256(path)!=snapshot.sha256: return False
            proc.terminate()
            return True
        except (OSError,psutil.Error): return False
