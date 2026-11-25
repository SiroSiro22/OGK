"""Unprivileged tray session client. It cannot read the service cache or device token."""
import http.client
import json
import os
import queue
import time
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

    def perform_ui_actions(self):
        try:action=self.actions.get_nowait()
        except queue.Empty:return
        ok=bool(self.visible() and time.monotonic()<action.get('expires_mono',0) and TransparentAgent.windows_lock())
        self.lock_ack={'id':action['id'],'ok':ok}

    def run_forever(self,stop):
        while not stop.is_set():
            connection=http.client.HTTPConnection('127.0.0.1',self.port,timeout=2)
            try:
                payload={'sequence':time.monotonic_ns(),'visible':bool(self.visible()),'active':bool(active_session()),'subject':foreground_process_name()}
                if self.lock_ack:payload['lock_ack']=dict(self.lock_ack)
                encoded=json.dumps(payload).encode()
                connection.request('POST','/session',encoded,{'Authorization':'Bearer '+self.token,'Content-Type':'application/json'})
                response=connection.getresponse();raw=response.read(65537)
                if response.status!=200 or len(raw)>65536:raise ValueError('IPC refused')
                result=json.loads(raw);self.policy=result['policy'];self.callback(result['message'],self.policy)
                action=result.get('action')
                if action and action['id'] not in self.seen:
                    if action['kind']!='lock':raise ValueError('Unsupported UI action')
                    self.actions.put_nowait(action);self.seen.add(action['id'])
                    if len(self.seen)>256:self.seen={action['id']}
            except (OSError,ValueError,queue.Full):
                self.callback('Không kết nối được OGK Service; không thu thập hay thực thi trong UI.',None)
            finally:connection.close()
            stop.wait(.25)
        # Explicitly withdraw UI presence; service also fails closed to collection after timeout.
        try:
            connection=http.client.HTTPConnection('127.0.0.1',self.port,timeout=1)
            connection.request('POST','/session',json.dumps({'sequence':time.monotonic_ns(),'visible':False,'active':False,'subject':None}),{'Authorization':'Bearer '+self.token,'Content-Type':'application/json'})
            connection.getresponse().read()
        except OSError:pass
        finally:connection.close()


if __name__=='__main__':
    from tray.main import AgentWindow
    AgentWindow(agent_factory=ServiceUIProxy).run()
