import hashlib
import hmac
import json
import threading
import time
from datetime import datetime,timedelta,timezone
from dataclasses import replace
import pytest
from test_app import DEVICE_HEADERS
from test_agent import AgentConfig,TransparentAgent
from ogk_agent.commands import CommandConsumer


def command(identity='command-0000000001',kind='lock'):
    body={'id':identity,'device_id':'lab','kind':kind,'reason':'Nghỉ ngơi theo thỏa thuận','expires_at':(datetime.now(timezone.utc)+timedelta(minutes=2)).isoformat()}
    body['signature']=hmac.new(b'token',json.dumps(body,sort_keys=True,separators=(',',':')).encode(),hashlib.sha256).hexdigest()
    return body


def agent(tmp_path,enabled=False):
    result=TransparentAgent(AgentConfig(device_id='lab',device_token='token',cache_path=tmp_path/'commands.db',enforcement_enabled=enabled),callback=lambda *_:None)
    result.visible=lambda:True
    now=datetime.now(timezone.utc)
    policy={'device_id':'lab','version':1,'weekly_slots':[[True]*48 for _ in range(7)],'daily_limit_minutes':120,'weekend_limit_minutes':120,'issued_at':now.isoformat(),'valid_until':(now+timedelta(days=3)).isoformat()}
    policy['signature']=hmac.new(b'token',json.dumps(policy,sort_keys=True,separators=(',',':')).encode(),hashlib.sha256).hexdigest()
    result.time_runtime.accept(policy,time.time(),time.monotonic())
    return result


def test_command_api_idempotency_ws_and_ack(client):
    policy=client.get('/api/children/1/policy').json()
    payload={'idempotency_key':'command-add-000001','kind':'add_time','reason':'Hoàn thành bài học'}
    assert client.post('/api/devices/demo-device-001/commands',json=payload).status_code==200
    assert client.post('/api/devices/demo-device-001/commands',json=payload).status_code==200
    assert client.get('/api/children/1/policy').json()['extra_minutes_today']==policy['extra_minutes_today']+15
    with client.websocket_connect('/api/agent/commands/ws') as websocket:
        websocket.send_json({'device_id':DEVICE_HEADERS['X-Device-ID'],'device_token':DEVICE_HEADERS['X-Device-Token']})
        message=websocket.receive_json();row=message['commands'][0]
        signature=row.pop('signature')
        assert signature==hmac.new(b'demo-device-token',json.dumps(row,sort_keys=True,separators=(',',':')).encode(),hashlib.sha256).hexdigest()
    endpoint='/api/agent/commands/'+payload['idempotency_key']+'/ack'
    assert client.post(endpoint,headers=DEVICE_HEADERS,json={'status':'applied'}).status_code==200
    assert client.post(endpoint,headers=DEVICE_HEADERS,json={'status':'applied'}).status_code==200
    assert client.post(endpoint,headers=DEVICE_HEADERS,json={'status':'failed'}).status_code==409


def test_ws_rejects_wrong_device_token(client):
    from starlette.websockets import WebSocketDisconnect
    with client.websocket_connect('/api/agent/commands/ws') as websocket:
        websocket.send_json({'device_id':'demo-device-001','device_token':'wrong'})
        with pytest.raises(WebSocketDisconnect):websocket.receive_json()


def test_ws_rejects_cross_origin_browser(client):
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect('/api/agent/commands/ws',headers={'Origin':'https://untrusted.example'}):pass


def test_preview_command_and_receipt_retry(tmp_path):
    target=agent(tmp_path);consumer=CommandConsumer(target)
    target.lock_adapter=lambda:(_ for _ in ()).throw(AssertionError('No actual lock in preview'))
    consumer.apply(command(),threading.Event())
    receipts=target.queue.get_state('commands');assert receipts['command-0000000001']['status']=='preview'
    consumer.apply(command(),threading.Event())
    calls=[];target.client._request=lambda *args:calls.append(args) or {'ok':True}
    consumer.acknowledge();consumer.acknowledge()
    assert len(calls)==1


def test_optin_uses_fake_adapter_and_unlock_clears_manual_flag(tmp_path):
    target=agent(tmp_path,True);calls=[];target.lock_adapter=lambda:calls.append('lock') or True
    consumer=CommandConsumer(target);consumer.apply(command(),threading.Event())
    assert calls==['lock'] and target.time_runtime.state['manual_lock']
    consumer.apply(command('command-unlock-0001','unlock'),threading.Event())
    assert not target.time_runtime.state['manual_lock']


def test_bad_command_signature_never_applies(tmp_path):
    target=agent(tmp_path);message=command();message['reason']='tampered'
    with pytest.raises(ValueError):CommandConsumer(target).apply(message,threading.Event())
    assert target.queue.get_state('commands') is None


def test_wss_pin_checked_before_auth_message(tmp_path,monkeypatch):
    import ssl
    from websockets.sync.server import serve
    from websockets.exceptions import ConnectionClosed
    from server.app.lab_tls import create_certificate
    cert=create_certificate(tmp_path/'tls');received=[]
    for pin in (cert['sha256'],'0'*64):
        stop=threading.Event()
        context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);context.load_cert_chain(cert['certificate'],cert['private_key'])
        def handler(connection):
            try:received.append(json.loads(connection.recv(timeout=2)));connection.send('{"commands":[]}')
            except (ConnectionClosed,TimeoutError):pass
            finally:stop.set()
        with serve(handler,'127.0.0.1',0,ssl=context) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            target=agent(tmp_path/(pin[:2]))
            target.config=replace(target.config,server_url=f'https://127.0.0.1:{server.socket.getsockname()[1]}',tls_ca_file=cert['certificate'],tls_pin=pin)
            target.client.heartbeat=lambda:None
            worker=threading.Thread(target=CommandConsumer(target).run,args=(stop,),daemon=True);worker.start();worker.join(8)
            stop.set();assert not worker.is_alive();server.shutdown();thread.join(2)
    assert len(received)==1 and received[0]['device_token']=='token'
