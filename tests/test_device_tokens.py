from datetime import timedelta
from sqlalchemy import select
from server.app.models import DeviceCredential,utc_now
from ogk_agent.time_runtime import verify_policy
from test_agent import AgentConfig
from ogk_agent.main import ApiClient
from ogk_agent.transport import ApiHTTPError


def enroll(client):
    code=client.post('/api/devices/demo-device-001/pair-code').json()['code']
    return client.post('/api/agent/enroll',json={'code':code}).json()


def headers(credential):return {'X-Device-ID':credential['device_id'],'X-Device-Token':credential['device_token']}


def test_access_expiry_refresh_rotation_policy_key_and_revoke(client):
    first=enroll(client)
    assert first['expires_in']==900
    policy=client.get('/api/agent/policy',headers=headers(first)).json()
    assert verify_policy(policy,first['policy_key'],first['device_id'])['version']>=1
    with client.app.state.SessionLocal() as db:
        db.get(DeviceCredential,first['device_id']).access_expires=utc_now()-timedelta(seconds=1);db.commit()
    assert client.get('/api/agent/policy',headers=headers(first)).status_code==401
    payload={'device_id':first['device_id'],'refresh_token':first['refresh_token']}
    second=client.post('/api/agent/token/refresh',json=payload).json()
    assert second['refresh_token']!=first['refresh_token'] and second['policy_key']==first['policy_key']
    assert client.post('/api/agent/token/refresh',json=payload).status_code==401
    assert client.get('/api/agent/policy',headers=headers(second)).status_code==200
    client.post('/api/devices/demo-device-001/revoke')
    assert client.post('/api/agent/token/refresh',json={'device_id':second['device_id'],'refresh_token':second['refresh_token']}).status_code==401


def test_client_rotates_and_persists_credentials(monkeypatch):
    config=AgentConfig(device_token='old',refresh_token='r'*48,policy_key='stable')
    api=ApiClient(config);persisted=[];api.on_credentials=persisted.append
    def request(config,method,path,payload=None):
        if path.endswith('/refresh'):return {'device_token':'new','refresh_token':'n'*48,'policy_key':'stable'}
        if config.device_token=='old':raise ApiHTTPError(401)
        return {'ok':True}
    monkeypatch.setattr('ogk_agent.main.request_json',request)
    assert api._request('GET','/api/agent/policy')=={'ok':True}
    assert api.config.device_token=='new' and len(persisted)==1


def test_new_enrolled_device_deletion_removes_refresh(client):
    credential=enroll(client)
    client.delete('/api/children/1',headers={'X-Confirm-Delete':'1'})
    with client.app.state.SessionLocal() as db:assert db.get(DeviceCredential,credential['device_id']) is None
    cleanup_headers={'X-Device-ID':credential['device_id'],'X-Device-Token':credential['cleanup_token']}
    assert client.get('/api/agent/deletion',headers=cleanup_headers).json()['command']=='delete_cache'


def test_cleanup_token_survives_rotation_but_cannot_read_policy(client):
    credential=enroll(client)
    cleanup={'X-Device-ID':credential['device_id'],'X-Device-Token':credential['cleanup_token']}
    assert client.get('/api/agent/policy',headers=cleanup).status_code==401
    assert client.post('/api/agent/token/refresh',json={'device_id':credential['device_id'],'refresh_token':credential['refresh_token']}).status_code==200
    client.delete('/api/children/1',headers={'X-Confirm-Delete':'1'})
    command=client.get('/api/agent/deletion',headers=cleanup).json()
    assert command['command']=='delete_cache'
    assert client.post('/api/agent/deletion/'+command['deletion_id']+'/ack',headers=cleanup).status_code==200
