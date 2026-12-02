import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta,date
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select,func
from server.app.models import FamilyTask,Policy,UsageEvent,Device,AppGroupUsage,AuditLog,utc_now
from test_app import DEVICE_HEADERS
from test_registration import register,login,csrf
from test_request_workflow import configure


def new_task(client,**changes):
    payload={'title':'Đọc sách','description':'15 phút cùng con','reward_minutes':15,'idempotency_key':'task-create-12345678',**changes}
    result=client.post('/api/children/1/tasks',json=payload)
    assert result.status_code==201,result.text
    return result.json()


def submit_task(client,task):
    browser=TestClient(client.app);browser.__enter__();csrf(browser)
    assert browser.post('/auth/login',json={'role':'child','child_id':1,'password':'246810'}).status_code==200
    from server.app.auth import digest
    browser.headers['X-CSRF-Token']=digest('csrf:'+browser.cookies.get('ogk_session'))
    assert browser.post(f"/api/children/1/tasks/{task['id']}",json={'action':'submit','note':'Con đã đọc xong'}).status_code==200
    return browser


def test_task_reward_exactly_once_and_parent_child_visibility(client):
    task=new_task(client)
    assert new_task(client)['duplicate'] is True
    assert client.post(f"/api/children/1/tasks/{task['id']}",json={'action':'approve'}).status_code==409
    child=submit_task(client,task)
    try:
        assert child.get('/api/children/1/tasks').json()['items'][0]['status']=='submitted'
        assert client.get('/api/family').json()['pending_tasks'][0]['id']==task['id']
        assert child.post(f"/api/children/1/tasks/{task['id']}",json={'action':'approve'}).status_code==403
        assert child.post('/api/children/1/tasks',json={'title':'Fake','reward_minutes':120,'idempotency_key':'fake-create-123456'}).status_code==403
        before=client.get('/api/children/1/policy').json()
        url=f"/api/children/1/tasks/{task['id']}"
        assert client.post(url,json={'action':'approve','note':'Con làm tốt lắm'}).status_code==200
        assert client.post(url,json={'action':'approve'}).json()['duplicate'] is True
        after=client.get('/api/children/1/policy').json()
        assert client.get('/api/family').json()['pending_tasks']==[]
        assert after['extra_minutes_today']==before['extra_minutes_today']+15
        assert after['version']==before['version']+1
        audit=child.get('/api/children/1/audit').json()['items']
        assert any(row['action']=='task_reward_granted' for row in audit)
        assert child.post(url,json={'action':'submit'}).status_code==409
    finally:child.__exit__(None,None,None)


def test_task_concurrent_approval_and_rejection_flow(client):
    task=new_task(client);child=submit_task(client,task)
    try:
        url=f"/api/children/1/tasks/{task['id']}"
        assert client.post(url,json={'action':'reject','note':'Con đọc thêm nhé'}).status_code==200
        assert child.post(url,json={'action':'submit'}).status_code==200
        before=client.get('/api/children/1/policy').json()['extra_minutes_today']
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _:client.post(url,json={'action':'approve'}),range(2)))
        assert all(row.status_code==200 for row in results)
        assert sum(row.json()['duplicate'] for row in results)==1
        assert client.get('/api/children/1/policy').json()['extra_minutes_today']==before+15
    finally:child.__exit__(None,None,None)


def test_advanced_household_isolation(client):
    task=new_task(client)
    with TestClient(client.app) as other:
        register(other);login(other,'alice@example.com')
        for path in ('tasks','budgets','audit','report'):
            assert other.get('/api/children/1/'+path).status_code==404
        assert other.post(f"/api/children/1/tasks/{task['id']}",json={'action':'approve'}).status_code==404


def test_group_snapshots_monotonic_and_signed(client):
    today=(utc_now()+timedelta(hours=7)).date().isoformat()
    payload={'day':today,'seconds':{'games':120,'education':300}}
    for seconds in [120,120,60]:
        payload['seconds']['games']=seconds
        assert client.post('/api/agent/budgets',json=payload,headers=DEVICE_HEADERS).status_code==200
    data=client.get('/api/children/1/budgets').json()
    assert data['used_seconds']=={'games':120,'education':300}
    policy=client.get('/api/agent/policy',headers=DEVICE_HEADERS).json()
    assert policy['group_usage']['totals']==data['used_seconds']
    assert policy['group_usage']['own']['games']==120
    from ogk_agent.time_runtime import verify_policy
    assert verify_policy(policy,'demo-device-token','demo-device-001')['group_usage_day']==today
    for invalid in [{'games':True},{'games':1.5},{'fake':1},{'games':86401}]:
        assert client.post('/api/agent/budgets',json={'day':today,'seconds':invalid},headers=DEVICE_HEADERS).status_code==422
    tomorrow=(date.fromisoformat(today)+timedelta(days=1)).isoformat()
    assert client.post('/api/agent/budgets',json={'day':tomorrow,'seconds':{}},headers=DEVICE_HEADERS).status_code==422


def test_group_budget_policy_validation_and_legacy_rules(client):
    result=configure(client,application_budgets={'education':None,'games':45},application_rules=[{'name':'Game','sha256':'a'*64,'action':'allow','reason':'Giờ chơi có giới hạn','group':'games'}])
    assert result['application_budgets']=={'education':None,'games':45}
    for value in [{'games':True},{'bad':10},{'games':0},{'games':1441}]:
        assert client.put('/api/children/1/policy',json={**result,'application_budgets':value}).status_code==422


def test_weekly_report_ranges_and_total_consistency(client):
    with client.app.state.SessionLocal() as db:
        device=db.scalar(select(Device).where(Device.child_id==1))
        db.add(UsageEvent(child_id=1,device_id=device.id,event_type='app_usage',subject='old-app.exe',duration_sec=600,occurred_at=utc_now()-timedelta(days=20)));db.commit()
    short=client.get('/api/children/1/report').json()
    today=client.get('/api/children/1/report?period_days=1').json()
    assert len(today['days'])==1 and today['total_seconds']==sum(day['duration_sec'] for day in today['days'])
    long=client.get('/api/children/1/report?period_days=28').json()
    assert long['total_seconds']-short['total_seconds']==600
    assert len(long['days'])==28 and sum(week['duration_sec'] for week in long['weeks'])==long['total_seconds']
    assert all(date.fromisoformat(week['week_start']).weekday()==0 for week in long['weeks'])
    assert client.get('/api/children/1/report?period_days=500').status_code==422


def test_profile_delete_removes_tasks_group_usage_and_task_audit(client):
    task=new_task(client)
    today=(utc_now()+timedelta(hours=7)).date().isoformat()
    assert client.post('/api/agent/budgets',json={'day':today,'seconds':{'games':30}},headers=DEVICE_HEADERS).status_code==200
    assert client.delete('/api/children/1',headers={'X-Confirm-Delete':'1'}).status_code==200
    with client.app.state.SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(FamilyTask))==0
        assert db.scalar(select(func.count()).select_from(AppGroupUsage))==0
        assert not db.scalar(select(AuditLog).where(AuditLog.entity=='task',AuditLog.entity_id==str(task['id'])))


def test_child_audit_metadata_and_pagination(client):
    client.put('/api/children/1/profile',json={'name':'Bé Mây','age':10,'expected_revision':1})
    task=new_task(client);child=submit_task(client,task)
    try:
        first=child.get('/api/children/1/audit?limit=1').json()
        second=child.get('/api/children/1/audit?limit=1&offset=1').json()
        assert first['total_count']>=3 and first['items'][0]['id']!=second['items'][0]['id']
        assert any(row['action']=='child_profile_updated' for row in child.get('/api/children/1/audit').json()['items'])
        assert child.get('/api/children/1/budgets').status_code==200
    finally:child.__exit__(None,None,None)


def test_task_pagination_and_namespaced_submission_keys(client):
    first=new_task(client)
    new_task(client,title='Việc khác',idempotency_key='task-other-12345678')
    page=client.get('/api/children/1/tasks?limit=1').json()
    assert page['total_count']==2 and len(page['items'])==1
    assert client.get('/api/children/1/tasks?limit=1&offset=1').json()['items'][0]['id']!=page['items'][0]['id']
    assert client.post('/api/children/1/tasks',json={'title':'Sai nội dung','reward_minutes':5,'idempotency_key':'task-create-12345678'}).status_code==409


def test_group_aggregate_across_devices_and_retention(client):
    from server.app.auth import digest
    today=(utc_now()+timedelta(hours=7)).date().isoformat()
    with client.app.state.SessionLocal() as db:
        db.add(Device(id='budget-second',child_id=1,name='Second',token_hash=digest('second-token')));db.commit()
    headers={'X-Device-Id':'budget-second','X-Device-Token':'second-token'}
    for source,seconds in [(DEVICE_HEADERS,30),(headers,40)]:
        assert client.post('/api/agent/budgets',headers=source,json={'day':today,'seconds':{'games':seconds}}).status_code==200
    assert client.get('/api/children/1/budgets').json()['used_seconds']['games']==70
    with client.app.state.SessionLocal() as db:
        db.add(AppGroupUsage(device_id='budget-second',child_id=1,group='games',day='2020-01-01',seconds=10));db.commit()
        from server.app.retention import purge_expired
        purge_expired(db)
        assert db.get(AppGroupUsage,('budget-second','2020-01-01','games')) is None


def test_added_budget_column_migrates_legacy_and_detects_tampering(client):
    from server.app.database import make_session_factory
    from sqlalchemy import text
    engine=client.app.state.SessionLocal.kw['bind']
    with engine.begin() as connection:
        connection.execute(text('ALTER TABLE policies DROP COLUMN application_budgets_json'))
        connection.execute(text("DELETE FROM app_settings WHERE key='encryption_app_budgets_v1'"))
    upgraded=make_session_factory(str(engine.url))
    try:
        with upgraded() as db:
            assert json.loads(db.scalar(select(Policy)).application_budgets_json)=={}
            raw=db.execute(text('SELECT application_budgets_json FROM policies LIMIT 1')).scalar_one()
            assert raw!='{}'
        with upgraded.kw['bind'].begin() as connection:connection.execute(text("UPDATE policies SET application_budgets_json='{}'"))
        with upgraded() as db:
            with pytest.raises(ValueError):db.scalar(select(Policy)).application_budgets_json
    finally:upgraded.kw['bind'].dispose()
