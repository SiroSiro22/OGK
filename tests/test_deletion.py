import json
import urllib.error
from fastapi.testclient import TestClient
from sqlalchemy import select,func
from sqlalchemy.exc import IntegrityError
import pytest
from server.app.models import Child,Device,Policy,UsageEvent,EventReceipt,ChildRequest,AuditLog,PairingCode,LoginAccount,DataDeletion
from server.app.main import create_app
from server.app.auth import digest
from test_app import DEVICE_HEADERS
from test_agent import AgentConfig,TransparentAgent


def remove_profile(client):
    return client.delete('/api/children/1',headers={'X-Confirm-Delete':'1'})


def test_delete_server_rows_revoke_and_ack(client):
    client.post('/api/devices/demo-device-001/pair-code')
    result=remove_profile(client)
    assert result.status_code==200 and result.json()['agent_cache_status']=='pending'
    with client.app.state.SessionLocal() as db:
        for model in (Child,Device,Policy,UsageEvent,EventReceipt,ChildRequest,AuditLog,PairingCode):
            assert db.scalar(select(func.count()).select_from(model))==0
        assert db.get(LoginAccount,'child:1') is None
    assert client.get('/api/agent/policy',headers=DEVICE_HEADERS).status_code==401
    assert client.post('/api/agent/events',headers=DEVICE_HEADERS,json={'idempotency_key':'erased-event-000001','event_type':'app_usage','subject':'code.exe'}).status_code==401
    command=client.get('/api/agent/deletion',headers=DEVICE_HEADERS).json()
    assert command['command']=='delete_cache'
    assert client.get('/api/deletions').json()[0]['status']=='pending'
    endpoint='/api/agent/deletion/'+command['deletion_id']+'/ack'
    assert client.post(endpoint,headers=DEVICE_HEADERS).status_code==200
    assert client.post(endpoint,headers=DEVICE_HEADERS).status_code==200
    assert client.get('/api/deletions').json()[0]['status']=='confirmed'
    assert 'token_hash' not in client.get('/api/deletions').text


def test_confirmation_csrf_child_and_wrong_device_denied(client):
    assert client.delete('/api/children/1').status_code==422
    saved=client.headers.pop('X-CSRF-Token')
    assert remove_profile(client).status_code==403
    client.headers['X-CSRF-Token']=saved
    remove_profile(client)
    assert client.get('/api/agent/deletion',headers=dict(DEVICE_HEADERS,**{'X-Device-Token':'wrong'})).status_code==401


def test_restart_does_not_reseed_deleted_profile_and_can_create_new(client):
    remove_profile(client)
    url=str(client.app.state.SessionLocal.kw['bind'].url)
    restarted=create_app(url,seed=True,loopback_only=False)
    with TestClient(restarted) as browser:
        browser.headers['X-CSRF-Token']=browser.get('/auth/csrf').json()['csrf_token']
        browser.post('/auth/login',json={'email':'parent@ogk.local','password':'Lab-Only-Change-Me-123'})
        assert 'Chưa có hồ sơ trẻ' in browser.get('/').text
        browser.headers['X-CSRF-Token']=digest('csrf:'+browser.cookies.get('ogk_session'))
        result=browser.post('/api/children',json={'name':'Hồ sơ mới','age':10,'pin':'123456'})
        assert result.status_code==201
        assert 'Hồ sơ mới' in browser.get('/').text
        assert result.json()['device_id']!='demo-device-001'


def wire_agent(agent,client,lost_ack=False):
    def request(method,path,payload=None):
        response=client.request(method,path,headers={'X-Device-ID':agent.config.device_id,'X-Device-Token':agent.config.device_token},json=payload)
        if response.status_code>=400: raise urllib.error.URLError(str(response.status_code))
        if lost_ack and path.endswith('/ack'): raise urllib.error.URLError('ACK response lost')
        return response.json()
    agent.client._request=request


def test_agent_offline_wipe_lost_ack_restart_and_late_queue(client,tmp_path):
    config=AgentConfig(cache_path=tmp_path/'cache.db')
    agent=TransparentAgent(config,callback=lambda *_:None)
    agent.queue.put({'event_type':'app_usage','subject':'private.exe','duration_sec':15})
    agent.queue.set_state('signed_policy',{'private':'cached data'})
    remove_profile(client)
    wire_agent(agent,client,lost_ack=True)
    try:agent.refresh()
    except urllib.error.URLError:pass
    assert agent.queue.count()==0 and agent.queue.get_state('signed_policy') is None
    assert agent.erased_event.is_set() and agent.time_runtime.deleted
    assert agent.queue.get_state('deletion_receipt')
    agent.queue.put({'subject':'late_event'})
    agent.queue.set_state('time',{'used':999})
    assert agent.queue.count()==0 and agent.queue.get_state('time') is None
    agent.queue.connection.close()
    restarted=TransparentAgent(config,callback=lambda *_:None)
    wire_agent(restarted,client)
    restarted.refresh()
    assert restarted.queue.get_state('deletion_receipt') is None
    assert restarted.queue.get_state('credential') is None
    assert restarted.erased_event.is_set()
    assert client.get('/api/deletions').json()[0]['status']=='confirmed'


def test_bad_deletion_signature_preserves_queue(tmp_path):
    agent=TransparentAgent(AgentConfig(cache_path=tmp_path/'cache.db'),callback=lambda *_:None)
    agent.queue.put({'subject':'keep.exe'})
    agent.client._request=lambda *_:{'command':'delete_cache','device_id':agent.config.device_id,'deletion_id':'fake','signature':'bad'}
    try:agent.refresh()
    except ValueError:pass
    assert agent.queue.count()==1 and not agent.erased_event.is_set()


def test_revoke_then_delete_can_still_deliver_cleanup(client):
    client.post('/api/devices/demo-device-001/revoke')
    remove_profile(client)
    assert client.get('/api/agent/deletion',headers=DEVICE_HEADERS).json()['command']=='delete_cache'


def test_child_cannot_delete_profile(client):
    client.post('/auth/login',json={'role':'child','child_id':1,'password':'246810'})
    client.headers['X-CSRF-Token']=digest('csrf:'+client.cookies.get('ogk_session'))
    assert remove_profile(client).status_code==403
    assert client.get('/api/deletions').status_code==403


def test_same_device_reenrollment_preserves_unsent_usage(tmp_path):
    agent=TransparentAgent(AgentConfig(cache_path=tmp_path/'cache.db'),callback=lambda *_:None)
    agent.queue.put({'subject':'keep.exe'})
    agent.queue.set_state('time',{'used':15})
    agent.queue.set_state('signed_policy',{'old':'signature'})
    agent.queue.enroll({'device_id':agent.config.device_id,'device_token':'new-token'},current_device_id=agent.config.device_id)
    assert agent.queue.count()==1 and agent.queue.get_state('time')['used']==15
    assert agent.queue.get_state('signed_policy') is None


def test_deleted_profile_cannot_be_resurrected_by_late_event(client):
    remove_profile(client)
    with client.app.state.SessionLocal() as db:
        db.add(UsageEvent(child_id=1,device_id='demo-device-001',event_type='app_usage',subject='late.exe',duration_sec=10))
        with pytest.raises(IntegrityError): db.commit()
        db.rollback()
        assert db.scalar(select(func.count()).select_from(UsageEvent))==0
