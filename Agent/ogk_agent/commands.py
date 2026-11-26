"""WS/WSS command consumer; credentials follow TLS pin verification."""
import hashlib
import hmac
import json
import re
import ssl
import time
from datetime import datetime
from urllib.parse import urlsplit
from websockets.sync.client import connect
from websockets.exceptions import ConnectionClosed,InvalidHandshake


class CommandConsumer:
    def __init__(self,agent):self.agent=agent

    def apply(self,command,stop):
        agent=self.agent;body=dict(command);signature=body.pop('signature','')
        key=agent.config.policy_key or agent.config.device_token
        expected=hmac.new(key.encode(),json.dumps(body,sort_keys=True,separators=(',',':')).encode(),hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature,expected) or body.get('device_id')!=agent.config.device_id:raise ValueError('Invalid command signature')
        receipts=agent.queue.get_state('commands',{})
        if body['id'] in receipts:return
        trusted=max(time.time(),agent.time_runtime.state['wall'])
        if datetime.fromisoformat(body['expires_at'].replace('Z','+00:00')).timestamp()<trusted:raise ValueError('Expired command')
        status='failed';kind=body['kind']
        if not agent.erased_event.is_set():
            agent.notify(f"Lệnh {kind}: {body['reason']} · Người đặt: {body.get('set_by','Phụ huynh')}")
            if kind=='add_time':
                agent.refresh();status='applied'
            elif kind=='unlock':
                with agent.time_runtime.mutex:
                    agent.time_runtime.state['manual_lock']=False;agent.time_runtime.state['locked']=False;agent.time_runtime.save()
                status='applied'
            elif kind=='lock' and agent.visible():
                if not agent.config.enforcement_enabled:status='preview'
                else:
                    with agent.time_runtime.mutex:
                        agent.time_runtime.state['manual_lock']=True;agent.time_runtime.state['locked']=False;agent.time_runtime.save()
                    if not stop.wait(2) and agent.visible() and not agent.erased_event.is_set():
                        decision=agent.time_runtime.tick(time.time(),time.monotonic())
                        did_lock=agent.time_runtime.enforce(decision,True,True,agent.lock_adapter)
                        if did_lock:agent.queue_app_event('locked','')
                        if did_lock or agent.time_runtime.state.get('locked'):status='applied'
                    if status!='applied':
                        with agent.time_runtime.mutex:
                            agent.time_runtime.state['manual_lock']=False;agent.time_runtime.save()
        receipts[body['id']]={'status':status,'acknowledged':False}
        if len(receipts)>256:receipts=dict(list(receipts.items())[-200:])
        agent.queue.set_state('commands',receipts)

    def acknowledge(self):
        agent=self.agent
        receipts=agent.queue.get_state('commands',{})
        for identity,receipt in receipts.items():
            if not receipt['acknowledged']:
                agent.client._request('POST','/api/agent/commands/'+identity+'/ack',{'status':receipt['status']})
                receipt['acknowledged']=True;agent.queue.set_state('commands',receipts)

    def run(self,stop):
        agent=self.agent
        while not stop.is_set() and not agent.erased_event.is_set():
            try:
                self.acknowledge()
                base=urlsplit(agent.config.server_url)
                if base.username or base.password or base.query or base.fragment or base.path not in ('','/'):raise ValueError('Invalid WS server URL')
                if base.scheme not in ('http','https') or (base.scheme=='http' and base.hostname not in ('localhost','127.0.0.1','::1')):raise ValueError('WSS is required outside loopback')
                tls=None
                if base.scheme=='https':
                    if not re.fullmatch('[a-fA-F0-9:]{64,95}',agent.config.tls_pin):raise ValueError('WSS requires a certificate pin')
                    tls=ssl.create_default_context(cafile=agent.config.tls_ca_file or None);tls.minimum_version=ssl.TLSVersion.TLSv1_2
                uri=('wss' if tls else 'ws')+'://'+base.netloc+'/api/agent/commands/ws'
                with connect(uri,ssl=tls,proxy=None,open_timeout=4,close_timeout=2,max_size=65536,compression=None) as connection:
                    if tls:
                        fingerprint=hashlib.sha256(connection.socket.getpeercert(binary_form=True)).hexdigest()
                        if not hmac.compare_digest(fingerprint,agent.config.tls_pin.lower().replace(':','')):raise ValueError('WSS certificate pin mismatch')
                    connection.send(json.dumps({'device_id':agent.config.device_id,'device_token':agent.config.device_token}))
                    while not stop.is_set() and not agent.erased_event.is_set():
                        try:message=json.loads(connection.recv(timeout=1))
                        except TimeoutError:continue
                        if not isinstance(message,dict) or not isinstance(message.get('commands'),list) or len(message['commands'])>10:raise ValueError('Invalid command message')
                        for command in message.get('commands',[]):self.apply(command,stop)
                        self.acknowledge()
            except (OSError,ValueError,ConnectionClosed,InvalidHandshake):
                if not stop.is_set() and not agent.erased_event.is_set():
                    try:agent.client.heartbeat()
                    except (OSError,ValueError):pass
                    stop.wait(2)
