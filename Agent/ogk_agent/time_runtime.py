"""Signed policy verification and persistent F1 decisions; adapters own OS effects."""
import hashlib
import hmac
import json
import threading
from functools import wraps
from datetime import datetime, timedelta, timezone

from .active_time import schedule_allows


def synchronized(method):
    @wraps(method)
    def wrapped(self,*args,**kwargs):
        with self.mutex: return method(self,*args,**kwargs)
    return wrapped


def verify_policy(payload, token, device_id):
    body=dict(payload); signature=body.pop('signature', '')
    expected=hmac.new(token.encode(),json.dumps(body,sort_keys=True,separators=(',',':')).encode(),hashlib.sha256).hexdigest()
    if not token or not hmac.compare_digest(signature,expected) or body.get('device_id')!=device_id:
        raise ValueError('Policy signature/device mismatch')
    slots=body.get('weekly_slots',[])
    if len(slots)!=7 or any(len(day)!=48 or any(type(value) is not bool for value in day) for day in slots):
        raise ValueError('Invalid weekly schedule')
    if int(body.get('version',0))<1:
        raise ValueError('Invalid policy version')
    return body


class TimeRuntime:
    def __init__(self,store,token,device_id,boot_id):
        self.mutex=threading.RLock()
        self.deleted=False
        self.store=store;self.token=token;self.device_id=device_id;self.boot_id=boot_id
        self.state=store.get_state('time',{'day':'','used':0,'wall':0,'grace':None,'warnings':[],'locked':False})
        self.cache=store.get_state('signed_policy',None)
        self.policy=None
        if self.cache:
            try: self.policy=verify_policy(self.cache['payload'],token,device_id)
            except (ValueError,TypeError,KeyError): self.cache=None

    @synchronized
    def accept(self,payload,wall,mono):
        if self.deleted: return
        body=verify_policy(payload,self.token,self.device_id)
        if self.policy and int(body['version'])<int(self.policy['version']):
            raise ValueError('Older policy version refused')
        expires=datetime.fromisoformat(body['valid_until'].replace('Z','+00:00')).timestamp()
        issued=datetime.fromisoformat(body['issued_at'].replace('Z','+00:00')).timestamp()
        if not issued <= wall+60 or not wall < expires <= issued+259200:
            raise ValueError('Policy is expired or has invalid validity')
        self.policy=body
        self.cache={'payload':payload,'wall':wall,'mono':mono,'boot':self.boot_id}
        self.store.set_state('signed_policy',self.cache)
        local=datetime.fromtimestamp(wall,timezone(timedelta(hours=7)))
        self._day(local.date().isoformat())
        self.state['used']=max(self.state['used'],int(body.get('used_seconds_today',0)))
        self.save()

    def _day(self,day):
        # Never reset quota on a date going backwards, including across restart.
        if day>self.state['day']:
            self.state.update(day=day,used=0,grace=None,warnings=[],locked=False)

    def save(self):
        if self.deleted: return
        self.store.set_state('time',self.state)

    @synchronized
    def suspend_deleted(self):
        self.deleted=True;self.policy=None;self.cache=None
        self.state={'day':'','used':0,'wall':0,'grace':None,'warnings':[],'locked':False}

    @synchronized
    def tick(self,wall,mono,active_seconds=0):
        if self.deleted: return {'valid':False,'reason':None,'remaining_seconds':None,'notices':[],'rollback':False}
        rollback=wall+2<self.state['wall']
        elapsed=max(0,mono-self.state.get('mono',mono)) if self.state.get('boot')==self.boot_id else 0
        trusted=max(wall,self.state['wall']+elapsed)
        local=datetime.fromtimestamp(trusted,timezone(timedelta(hours=7)))
        self._day(local.date().isoformat())
        self.state['wall']=trusted
        self.state['mono']=mono;self.state['boot']=self.boot_id
        self.state['used']+=max(0,active_seconds)
        notices=[]
        if rollback: notices.append('Phát hiện đồng hồ lùi; không cấp lại quota.')
        valid=False
        if self.policy and self.cache:
            age=mono-self.cache['mono']
            valid=(self.cache['boot']==self.boot_id and 0<=age<=259200 and self.state['wall']<datetime.fromisoformat(self.policy['valid_until'].replace('Z','+00:00')).timestamp())
        reason=None
        remaining=None
        if valid:
            quota=self.policy['weekend_limit_minutes'] if local.weekday()>=5 else self.policy['daily_limit_minutes']
            remaining=max(0,(quota+self.policy.get('extra_minutes_today',0))*60-self.state['used'])
            # A time grant is scoped to the signed server date.
            issued_day=datetime.fromisoformat(self.policy['issued_at'].replace('Z','+00:00')).astimezone(timezone(timedelta(hours=7))).date()
            if issued_day != local.date():
                remaining=max(0,quota*60-self.state['used'])
            thresholds=sorted({10,5,1,int(self.policy.get('warning_minutes',10))},reverse=True)
            for threshold in thresholds:
                if threshold<quota+self.policy.get('extra_minutes_today',0) and 0<remaining<=threshold*60 and threshold not in self.state['warnings']:
                    self.state['warnings'].append(threshold);notices.append(f'Còn không quá {threshold} phút.')
            if not schedule_allows(self.policy['weekly_slots'],local): reason='Ngoài lịch tuần'
            elif remaining<=0:
                if self.state['grace'] is None:
                    self.state['grace']=self.state['wall'];notices.append('Đã hết quota. Còn 60 giây ân hạn.')
                if self.state['wall']-self.state['grace']>=60: reason='Hết quota sau 60 giây ân hạn'
            else:
                self.state['grace']=None
            if self.state.get('manual_lock'):reason='Khóa theo yêu cầu phụ huynh'
        else:
            reason=None
        if not reason: self.state['locked']=False
        self.save()
        return {'valid':valid,'reason':reason,'remaining_seconds':remaining,'notices':notices,'rollback':rollback}

    @synchronized
    def enforce(self,decision,enabled,visible,lock):
        if self.deleted: return False
        if enabled and visible and decision['valid'] and decision['reason'] and not self.state['locked']:
            if lock():
                self.state['locked']=True;self.save();return True
        return False
