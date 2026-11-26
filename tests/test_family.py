from datetime import timedelta
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from server.app.models import Device, Policy, ChildRequest, utc_now
from server.app.family import presence
from test_request_workflow import configure, request, decide
from test_registration import register, login


def add_child(client,name='Bé Bình',avatar='dog'):
    result=client.post('/api/children',json={'name':name,'age':9,'pin':'123456','avatar':avatar})
    assert result.status_code==201,result.text
    return result.json()


def test_shared_domain_approval_selected_children_only_and_idempotent(client):
    second=add_child(client);third=add_child(client,'Bé Chi','rabbit')
    configure(client,blocked_domains=['games.example'],safe_domains=[])
    item=request(client)
    payload={'apply_to_child_ids':[second['id']]}
    response=decide(client,item,**payload)
    assert response.status_code==200,response.text
    result=response.json()
    assert result['resolution']['applied_children'][0]['child_id']==second['id']
    for child_id in (1,second['id']):
        policy=client.get(f'/api/children/{child_id}/policy').json()
        assert 'games.example' in policy['safe_domains'] and 'games.example' not in policy['blocked_domains']
    assert 'games.example' not in client.get(f"/api/children/{third['id']}/policy").json()['safe_domains']
    version=client.get(f"/api/children/{second['id']}/policy").json()['version']
    assert decide(client,item,**payload).json()['duplicate'] is True
    assert client.get(f"/api/children/{second['id']}/policy").json()['version']==version
    assert decide(client,item,apply_to_child_ids=[third['id']]).status_code==409
    assert 'shared_unblock' in client.get('/api/audit').text


def test_shared_unblock_rejects_other_household_atomically(client):
    with TestClient(client.app) as other:
        register(other);login(other,'alice@example.com')
        stranger=add_child(other)
        assert other.put('/api/children/1/avatar',json={'avatar':'fox'}).status_code==404
    second=add_child(client)
    configure(client,blocked_domains=['games.example'],safe_domains=[])
    item=request(client)
    assert decide(client,item,apply_to_child_ids=[second['id'],stranger['id']]).status_code==404
    assert 'games.example' in client.get('/api/children/1/policy').json()['blocked_domains']
    assert 'games.example' not in client.get(f"/api/children/{second['id']}/policy").json()['safe_domains']
    with client.app.state.SessionLocal() as db:assert db.get(ChildRequest,item['id']).status=='pending'
    assert client.get('/api/family').status_code==200
    assert stranger['id'] not in [row['id'] for row in client.get('/api/family').json()['children']]


def test_shared_application_hash_uses_exact_file_and_rolls_back_on_full_policy(client):
    second=add_child(client)
    hash='a'*64
    configure(client,application_rules=[{'name':'scratch.exe','sha256':hash,'action':'block','reason':'Giờ nghỉ'}])
    item=request(client,'scratch.exe',target_type='application')
    result=decide(client,item,application_sha256=hash,apply_to_child_ids=[second['id']])
    assert result.status_code==200,result.text
    rules=client.get(f"/api/children/{second['id']}/policy").json()['application_rules']
    assert next(row for row in rules if row['sha256']==hash)['action']=='allow'
    # Domain failure for a selected child must roll back the primary child's allow.
    item=request(client,'schoolwork.example')
    with client.app.state.SessionLocal() as db:
        import json
        row=db.scalar(select(Policy).where(Policy.child_id==second['id']))
        row.safe_domains_json=json.dumps([f'host{i}.example' for i in range(100)]);db.commit()
    assert decide(client,item,apply_to_child_ids=[second['id']]).status_code==409
    assert 'schoolwork.example' not in client.get('/api/children/1/policy').json()['safe_domains']


@pytest.mark.parametrize('seconds,expected',[(None,'Chưa kết nối Agent'),(35,'Hoạt động vừa xong'),(300,'Hoạt động 5 phút trước'),(7200,'Hoạt động 2 giờ trước'),(172800,'Hoạt động 2 ngày trước')])
def test_presence_human_units(seconds,expected):
    now=utc_now();device=Device(online=False,activity='unknown',last_seen_at=None if seconds is None else now-timedelta(seconds=seconds))
    assert presence(device,now)['text']==expected


def test_second_child_agent_usage_decrements_only_its_quota(client,tmp_path):
    from ogk_agent.main import AgentConfig,TransparentAgent
    from test_deletion import wire_agent
    second=add_child(client)
    start=client.get('/api/children/1/requests').json()['remaining_minutes']
    code=client.post(f"/api/devices/{second['device_id']}/pair-code").json()['code']
    credentials=client.post('/api/agent/enroll',json={'code':code}).json()
    config=AgentConfig(device_id=credentials['device_id'],device_token=credentials['device_token'],policy_key=credentials['policy_key'],cache_path=tmp_path/'second.db')
    agent=TransparentAgent(config,callback=lambda *_:None)
    wire_agent(agent,client);agent.activity='active';agent.refresh()
    before=client.get(f"/api/children/{second['id']}/requests").json()['remaining_minutes']
    agent.queue.put({'idempotency_key':'second-child-usage-0001','event_type':'app_usage','subject':'scratch.exe','duration_sec':120,'occurred_at':utc_now().isoformat()+'Z'})
    agent.flush_queue()
    assert client.get(f"/api/children/{second['id']}/requests").json()['remaining_minutes']==before-2
    assert client.get('/api/children/1/requests').json()['remaining_minutes']==start
    # Retry and heartbeat totals are not counted as a second usage stream.
    agent.flush_queue();agent.last_heartbeat=float('-inf');agent.refresh()
    assert client.get(f"/api/children/{second['id']}/requests").json()['remaining_minutes']==before-2
    row=next(row for row in client.get('/api/family').json()['children'] if row['id']==second['id'])
    assert row['online'] and row['status']=='Đang sử dụng máy'
    assert row['devices'][0]['current_app']=='scratch.exe'
    agent.queue.connection.close()


def test_avatar_validation_child_role_and_dashboard_compatibility(client,monkeypatch):
    second=add_child(client,avatar='robot')
    assert client.put(f"/api/children/{second['id']}/avatar",json={'avatar':'fox'}).status_code==200
    assert client.put(f"/api/children/{second['id']}/avatar",json={'avatar':'<script>'}).status_code==422
    row=next(row for row in client.get('/api/family').json()['children'] if row['id']==second['id'])
    assert row['avatar']=='fox' and not row['online'] and row['used_seconds']==0
    assert row['devices'][0]['paired'] is False
    from server.app.main import TEMPLATES
    monkeypatch.delitem(TEMPLATES.env.globals,'avatar_icons')
    original=TEMPLATES.TemplateResponse
    def old_context(*args,**kwargs):
        kwargs.get('context',{}).pop('device_presence',None)
        return original(*args,**kwargs)
    monkeypatch.setattr(TEMPLATES,'TemplateResponse',old_context)
    assert client.get('/').status_code==200
    assert client.get('/child-view/1').status_code==200
    from test_registration import csrf
    csrf(client)
    assert client.post('/auth/login',json={'role':'child','child_id':1,'password':'246810'}).status_code==200
    assert client.get('/api/family').status_code==403
