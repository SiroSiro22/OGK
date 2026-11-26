import http.client
import json
import threading
import time
from sqlalchemy import text
from test_agent import AgentConfig,TransparentAgent
from ogk_agent.service_bridge import SessionBridge,ipc_server


def sample(sequence=1,**extra):
    return {'sequence':sequence,'visible':True,'active':True,'subject':'sample.exe',**extra}


def test_service_bridge_visibility_replay_and_no_private_data():
    now=[100.0];bridge=SessionBridge('t'*48,lambda:now[0])
    assert not bridge.visible() and bridge.probe()==(False,None)
    bridge.notify('test',{'child_id':1,'remaining_minutes':5,'signature':'secret','device_token':'secret'})
    result=bridge.exchange(sample())
    assert bridge.visible() and bridge.probe()==(True,'sample.exe')
    assert 'secret' not in json.dumps(result)
    import pytest
    with pytest.raises(ValueError):bridge.exchange(sample())
    with pytest.raises(ValueError):bridge.exchange(sample(2,subject='C:/secret.exe'))
    with pytest.raises(ValueError):bridge.exchange(sample(2,window_title='private'))
    now[0]+=4
    assert not bridge.visible() and bridge.probe()==(False,None)
    assert not bridge.lock_session()


def test_bridge_lock_only_succeeds_after_matching_ui_ack():
    bridge=SessionBridge('t'*48);bridge.exchange(sample())
    outcome=[];worker=threading.Thread(target=lambda:outcome.append(bridge.lock_session()))
    worker.start()
    deadline=time.monotonic()+1
    while bridge.pending is None and time.monotonic()<deadline:time.sleep(.005)
    action=bridge.exchange(sample(2))['action']
    assert action['kind']=='lock'
    bridge.exchange(sample(3,lock_ack={'id':'wrong','ok':True}))
    assert not bridge.completed.is_set()
    bridge.exchange(sample(4,lock_ack={'id':action['id'],'ok':True}))
    worker.join(2)
    assert outcome==[True]


def test_real_loopback_ipc_rejects_bad_token_origin_and_oversize():
    bridge=SessionBridge('t'*48);server=ipc_server(bridge,0)
    worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
    def request(headers,body=None):
        connection=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=2)
        try:
            connection.request('POST','/session',body or json.dumps(sample()),headers)
            response=connection.getresponse();response.read();return response.status
        finally:connection.close()
    try:
        assert request({})==403
        assert request({'Authorization':'Bearer '+'t'*48,'Origin':'http://evil.example'})==403
        assert request({'Authorization':'Bearer '+'t'*48},'x'*2049)==400
        assert request({'Authorization':'Bearer '+'t'*48})==200
    finally:server.shutdown();server.server_close();worker.join(2)


def test_rotation_preserves_session_and_lock_adapters(tmp_path):
    agent=TransparentAgent(AgentConfig(cache_path=tmp_path/'cache.db'),callback=lambda *_:None)
    assert not agent.visible() and callable(agent.lock_adapter)
    visible=lambda:True;lock=lambda:True;probe=lambda:(False,None)
    agent.visible=visible;agent.lock_adapter=lock;agent.session_probe=probe
    agent.credentials_rotated({'device_id':'test','device_token':'token','refresh_token':'refresh'})
    assert agent.visible is visible and agent.lock_adapter is lock and agent.session_probe is probe


def test_audit_peer_ip_is_recorded_encrypted_not_forwarded(client):
    client.post('/api/children/1/pin',json={'pin':'654321'},headers={'X-Forwarded-For':'203.0.113.99'})
    row=next(row for row in client.get('/api/audit').json() if row['action']=='child_pin_reset')
    assert row['source_ip']=='testclient'
    with client.app.state.SessionLocal() as db:
        value=db.execute(text('SELECT source_ip FROM audit_logs WHERE id=:id'),{'id':row['id']}).scalar()
        assert value.startswith('ogk-aesgcm-v1:') and 'testclient' not in value


def test_heartbeat_carries_policy_version_and_pending_commands(client):
    headers={'X-Device-ID':'demo-device-001','X-Device-Token':'demo-device-token'}
    command=client.post('/api/devices/demo-device-001/commands',json={'idempotency_key':'heartbeat_command_0001','kind':'add_time','reason':'Lab grant'}).json()
    response=client.post('/api/agent/heartbeat',headers=headers,json={'agent_version':'test','used_seconds_today':60,'policy_version':1})
    assert response.status_code==200
    assert response.json()['policy_version']>=2 and command['id'] in response.json()['pending_commands']


def test_service_waits_for_tray_then_stops_on_visibility_loss(tmp_path,monkeypatch):
    from dataclasses import replace
    from ogk_agent import windows_service
    config=tmp_path/'service.json'
    import socket
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    config.write_text(json.dumps({'ipc_token':'t'*48,'port':port,'server_url':'http://127.0.0.1:8000','child_windows_user':'LAB\\child'}))
    constructed=[];running=threading.Event()
    class FakeAgent:
        def __init__(self,settings,callback):
            self.config=replace(settings,refresh_token='enrolled');self.dns_proxy=None
            constructed.append(self)
        def run_forever(self,stop):running.set();stop.wait(5)
    monkeypatch.setattr(windows_service,'TransparentAgent',FakeAgent)
    stop=threading.Event();worker=threading.Thread(target=windows_service.run_service,args=(stop,config))
    worker.start()
    def exchange(payload):
        connection=http.client.HTTPConnection('127.0.0.1',port,timeout=1)
        try:
            connection.request('POST','/session',json.dumps(payload),{'Authorization':'Bearer '+'t'*48})
            response=connection.getresponse();response.read();assert response.status==200
        finally:connection.close()
    try:
        deadline=time.monotonic()+3
        while True:
            try:exchange(sample(1,visible=False));break
            except OSError:
                if time.monotonic()>deadline:raise
                time.sleep(.02)
        assert not constructed
        exchange(sample(2));assert running.wait(2)
        assert constructed[0].config.cache_path==tmp_path/'cache'/'agent-cache.db'
        assert not constructed[0].config.enforcement_enabled
        assert constructed[0].session_probe()==(True,'sample.exe')
        exchange(sample(3,visible=False));worker.join(3)
        assert not worker.is_alive() and stop.is_set()
    finally:stop.set();worker.join(3)


def test_fingerprint_is_random_installation_scoped_and_bound_on_enrollment(client,tmp_path):
    import hashlib
    from server.app.models import Device
    agent=TransparentAgent(AgentConfig(cache_path=tmp_path/'cache.db'),callback=lambda *_:None)
    code=client.post('/api/devices/demo-device-001/pair-code').json()['code']
    payload=agent.enrollment_payload(code)
    assert len(payload['fingerprint'])==64
    assert agent.enrollment_payload(code)==payload
    credential=client.post('/api/agent/enroll',json=payload).json()
    agent.queue.enroll(credential,current_device_id=agent.config.device_id)
    assert agent.enrollment_payload(code)['fingerprint']==payload['fingerprint']
    with client.app.state.SessionLocal() as db:
        assert db.get(Device,'demo-device-001').fingerprint_hash==hashlib.sha256(payload['fingerprint'].encode()).hexdigest()
    agent.credentials_rotated({key:value for key,value in credential.items() if key!='fingerprint'})
    assert agent.queue.get_state('credential')['fingerprint']==payload['fingerprint']


def test_child_report_checks_scope_in_database_query(client):
    client.post('/auth/login',json={'role':'child','child_id':1,'password':'246810'})
    route=next(route for route in client.app.routes if getattr(route,'path','')=='/api/children/{child_id}/report')
    dependency=next(item.call for item in route.dependant.dependencies if item.call.__name__=='get_db')
    def restricted_database():
        with client.app.state.SessionLocal() as db:
            db.info.update(role='child',child_id=999)
            yield db
    client.app.dependency_overrides[dependency]=restricted_database
    try:assert client.get('/api/children/1/report').status_code==404
    finally:client.app.dependency_overrides.clear()


def test_service_ui_only_calls_lock_adapter_while_visible(tmp_path,monkeypatch):
    from ogk_agent.service_ui import ServiceUIProxy
    path=tmp_path/'ui.json';path.write_text(json.dumps({'server_url':'http://127.0.0.1:8000','port':12345,'token':'t'*48}))
    monkeypatch.setenv('OGK_SERVICE_UI_CONFIG',str(path))
    proxy=ServiceUIProxy(AgentConfig(),lambda *_:None)
    proxy.accept_response({'message':'Connected','policy':{'child_id':1,'remaining_minutes':5,'version':1},'action':None})
    calls=[];monkeypatch.setattr(TransparentAgent,'windows_lock',lambda:calls.append(True) or True)
    proxy.actions.put({'id':'first'});proxy.perform_ui_actions()
    assert proxy.lock_ack=={'id':'first','ok':False} and calls==[]
    proxy.visible=lambda:True
    proxy.actions.put({'id':'second','expires_mono':time.monotonic()+1});proxy.perform_ui_actions()
    assert proxy.lock_ack=={'id':'second','ok':True} and calls==[True]
    proxy.actions.put({'id':'expired','expires_mono':time.monotonic()-1});proxy.perform_ui_actions()
    assert proxy.lock_ack=={'id':'expired','ok':False} and calls==[True]


def test_foreground_ui_stops_when_tray_fails_without_starting_collection():
    from tray.main import AgentWindow
    from types import SimpleNamespace
    window=AgentWindow.__new__(AgentWindow);closed=[]
    window.tray_ready=False;window.start_deadline=0;window.close=lambda:closed.append(True)
    window.start_worker()
    assert closed==[True]
    window.worker=SimpleNamespace(is_alive=lambda:True)
    window.heartbeat()
    assert closed==[True,True]


def test_global_peer_limit_cannot_be_bypassed_by_forwarded_header(client):
    from server.app.rate_limit import RequestLimiter
    client.app.state.request_limiter=RequestLimiter(capacity=1,refill=0)
    assert client.get('/api/children').status_code==200
    response=client.get('/api/children',headers={'X-Forwarded-For':'203.0.113.8'})
    assert response.status_code==429 and response.headers['Retry-After']=='1'


def test_peer_limiter_recovers_and_bounds_memory():
    from server.app.rate_limit import RequestLimiter
    now=[0.0];limiter=RequestLimiter(capacity=1,refill=1,clock=lambda:now[0])
    assert limiter.allow('peer') and not limiter.allow('peer')
    now[0]+=1
    assert limiter.allow('peer')
    for index in range(3000):limiter.allow(str(index))
    assert len(limiter.buckets)==2048


def test_offline_queue_retention_keeps_boundary_and_removes_older(tmp_path):
    from datetime import datetime,timedelta,timezone
    from ogk_agent.main import OfflineQueue
    queue=OfflineQueue(tmp_path/'queue.db');now=datetime.now(timezone.utc)
    old=queue.put({'subject':'old.exe'});boundary=queue.put({'subject':'boundary.exe'})
    queue.connection.execute('UPDATE pending_events SET created_at=? WHERE id=?',((now-timedelta(days=90,seconds=1)).isoformat(),old))
    queue.connection.execute('UPDATE pending_events SET created_at=? WHERE id=?',((now-timedelta(days=90)).isoformat(),boundary));queue.connection.commit()
    queue.purge_expired(now)
    assert [(key,payload['subject']) for key,payload in queue.items()]==[(boundary,'boundary.exe')]


def test_three_minute_quota_required_by_rubric_can_be_configured(client):
    profile=client.post('/api/children',json={'name':'Three-minute lab','age':10,'pin':'123456'}).json()
    policy=client.get('/api/children/'+str(profile['id'])+'/policy').json()
    policy.update(daily_limit_minutes=3,weekend_limit_minutes=3,warning_minutes=1,weekly_slots=[[True]*48 for _ in range(7)])
    response=client.put('/api/children/'+str(profile['id'])+'/policy',json=policy)
    assert response.status_code==200 and response.json()['daily_limit_minutes']==3
    assert 'min="1"' in client.get('/?child_id='+str(profile['id'])).text
