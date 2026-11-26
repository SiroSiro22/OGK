"""Unprivileged tray session client. It cannot read the service cache or device token."""
import http.client
import json
import os
import queue
import time
import math
from dataclasses import replace
from pathlib import Path
from .active_time import active_session
from .main import foreground_process_name,TransparentAgent


class ServiceUIProxy:
    def __init__(self,config,callback):
        path=Path(os.getenv('OGK_SERVICE_UI_CONFIG',str(Path(os.environ.get('PROGRAMDATA','C:/ProgramData'))/'OGKLab'/'ui'/'client.json')))
        settings=json.loads(path.read_text(encoding='utf-8-sig'))
        self.config=replace(config,server_url=settings['server_url'])
        self.port=int(settings['port']);self.token=settings['token'];self.callback=callback
        self.policy={};self.visible=lambda:False;self.actions=queue.Queue(maxsize=1)
        self.lock_ack=None;self.seen=set()
        self.connected=False;self.last_success=None

    def disconnect(self):
        self.connected=False;self.last_success=None;self.policy={};self.lock_ack=None
        while True:
            try:self.actions.get_nowait()
            except queue.Empty:break

    def session_sample(self):
        now=time.monotonic();visible=bool(self.visible())
        fresh=self.connected and self.last_success is not None and 0<=now-self.last_success<1.5
        active=bool(visible and fresh and active_session())
        return {'sequence':time.monotonic_ns(),'visible':visible,'active':active,'subject':foreground_process_name() if active else None}

    def accept_response(self,result):
        if not isinstance(result,dict) or set(result)!={'message','policy','action'}:raise ValueError('Invalid IPC response')
        message,policy,action=result['message'],result['policy'],result['action']
        if not isinstance(message,str) or len(message)>4096 or not isinstance(policy,dict) or set(policy)-{'child_id','remaining_minutes','version'}:raise ValueError('Invalid IPC display data')
        if any(type(value) is not int or value<0 for value in policy.values()):raise ValueError('Invalid IPC policy metadata')
        now=time.monotonic()
        if action is not None:
            if not isinstance(action,dict) or set(action)!={'id','kind','expires_mono'} or action['kind']!='lock' or not isinstance(action['id'],str) or not 1<=len(action['id'])<=80:raise ValueError('Invalid UI action')
            expires=action['expires_mono']
            if type(expires) not in (int,float) or (type(expires) is float and not math.isfinite(expires)) or expires>now+2:raise ValueError('Invalid UI action deadline')
        self.policy=dict(policy);self.connected=True;self.last_success=now
        if action and action['expires_mono']>now and action['id'] not in self.seen:
            self.actions.put_nowait(action);self.seen.add(action['id'])
            if len(self.seen)>256:self.seen={action['id']}
        self.callback(message,self.policy)

    def perform_ui_actions(self):
        try:action=self.actions.get_nowait()
        except queue.Empty:return
        now=time.monotonic()
        ok=bool(self.connected and self.last_success is not None and 0<=now-self.last_success<1.5 and self.visible() and now<action.get('expires_mono',0) and TransparentAgent.windows_lock())
        self.lock_ack={'id':action['id'],'ok':ok}

    def run_forever(self,stop):
        while not stop.is_set():
            connection=http.client.HTTPConnection('127.0.0.1',self.port,timeout=2)
            try:
                payload=self.session_sample()
                if self.lock_ack:payload['lock_ack']=dict(self.lock_ack)
                encoded=json.dumps(payload).encode()
                connection.request('POST','/session',encoded,{'Authorization':'Bearer '+self.token,'Content-Type':'application/json'})
                response=connection.getresponse();raw=response.read(65537)
                if response.status!=200 or len(raw)>65536:raise ValueError('IPC refused')
                self.accept_response(json.loads(raw))
            except (OSError,ValueError,queue.Full,http.client.HTTPException):
                self.disconnect()
                self.callback('Không kết nối được OGK Service; không thu thập hay thực thi trong UI.',None)
            finally:connection.close()
            stop.wait(.25)
        # Explicitly withdraw UI presence; service also fails closed to collection after timeout.
        self.disconnect()
        try:
            connection=http.client.HTTPConnection('127.0.0.1',self.port,timeout=1)
            connection.request('POST','/session',json.dumps({'sequence':time.monotonic_ns(),'visible':False,'active':False,'subject':None}),{'Authorization':'Bearer '+self.token,'Content-Type':'application/json'})
            connection.getresponse().read()
        except (OSError,http.client.HTTPException):pass
        finally:connection.close()


if __name__=='__main__':
    from tray.main import AgentWindow
    AgentWindow(agent_factory=ServiceUIProxy).run()
