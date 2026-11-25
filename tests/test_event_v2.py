from datetime import datetime,timezone
from test_app import DEVICE_HEADERS
from test_agent import AgentConfig
from ogk_agent.main import ApiClient


def envelope(client):
    policy=client.get('/api/agent/policy',headers=DEVICE_HEADERS).json()
    return {'idempotency_key':'business-event-000001','event':{'ts':datetime.now(timezone.utc).isoformat(),'device_id':'demo-device-001','child_id':policy['child_id'],'type':'app_stop','subject':'code.exe','duration_sec':15,'policy_id':policy['id']}}


def test_exact_seven_fields_receipt_and_ownership(client):
    payload=envelope(client)
    assert len(payload['event'])==7
    assert client.post('/api/agent/events/v2',headers=DEVICE_HEADERS,json=payload).status_code==202
    assert client.post('/api/agent/events/v2',headers=DEVICE_HEADERS,json=payload).json()['duplicate']
    payload['event']['duration_sec']=16
    assert client.post('/api/agent/events/v2',headers=DEVICE_HEADERS,json=payload).status_code==409
    payload['event']['child_id']=999
    assert client.post('/api/agent/events/v2',headers=DEVICE_HEADERS,json=payload).status_code==403


def test_extra_data_and_invalid_type_refused(client):
    payload=envelope(client);payload['event']['window_title']='not permitted'
    assert client.post('/api/agent/events/v2',headers=DEVICE_HEADERS,json=payload).status_code==422
    payload=envelope(client);payload['event']['type']='policy_notice'
    assert client.post('/api/agent/events/v2',headers=DEVICE_HEADERS,json=payload).status_code==422


def test_new_agent_separates_event_metadata_and_diagnostics():
    api=ApiClient(AgentConfig());api.policy_metadata={'child_id':1,'id':2}
    calls=[];api._request=lambda method,path,payload=None:calls.append((path,payload)) or {'accepted':True}
    event={'idempotency_key':'transport-00000001','event_type':'app_usage','subject':'code.exe','duration_sec':15,'occurred_at':'2026-11-25T05:00:00+00:00'}
    api.event(event)
    path,payload=calls[-1]
    assert path.endswith('/events/v2') and set(payload)=={'idempotency_key','event'}
    assert len(payload['event'])==7 and payload['event']['type']=='app_stop'
    api.event(dict(event,event_type='policy_notice',subject='clock_rollback'))
    assert calls[-1][0].endswith('/diagnostics') and calls[-1][1]['kind']=='clock_rollback'


def test_diagnostic_idempotent(client):
    payload={'idempotency_key':'diagnostic-0000001','kind':'clock_rollback','subject':'clock_rollback'}
    assert client.post('/api/agent/diagnostics',headers=DEVICE_HEADERS,json=payload).status_code==202
    assert client.post('/api/agent/diagnostics',headers=DEVICE_HEADERS,json=payload).json()['duplicate']
    assert sum(row['action']=='clock_rollback' for row in client.get('/api/audit').json())==1
