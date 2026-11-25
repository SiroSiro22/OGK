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


def test_batch_retry_and_duplicate_within_batch_only_count_once(client):
    from sqlalchemy import select,func
    from server.app.models import EventReceipt
    first=envelope(client)
    second=dict(first,idempotency_key='business-event-000002')
    body={'items':[first,second,first]}
    for _ in range(2):
        result=client.post('/api/agent/events/batch',headers=DEVICE_HEADERS,json=body)
        assert result.status_code==202 and len(result.json()['accepted_keys'])==3
    with client.app.state.SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(EventReceipt))==2


def test_batch_conflict_rolls_back_whole_batch(client):
    from sqlalchemy import select,func
    from server.app.models import EventReceipt
    first=envelope(client)
    changed={**first,'event':dict(first['event'],duration_sec=16)}
    assert client.post('/api/agent/events/batch',headers=DEVICE_HEADERS,json={'items':[first,changed]}).status_code==409
    with client.app.state.SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(EventReceipt))==0


def test_batch_limit_and_foreign_child_refused(client):
    first=envelope(client)
    assert client.post('/api/agent/events/batch',headers=DEVICE_HEADERS,json={'items':[first]*51}).status_code==422
    first['event']['child_id']=999
    assert client.post('/api/agent/events/batch',headers=DEVICE_HEADERS,json={'items':[first]}).status_code==403
