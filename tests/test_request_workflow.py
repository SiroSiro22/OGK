from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import json
import pytest
from sqlalchemy import select,func,text
from server.app.models import ChildRequest,RequestSubmission,AuditLog,utc_now
from server.app.auth import digest
from test_app import DEVICE_HEADERS
from ogk_agent.dns_proxy import decide_domain
from ogk_agent.app_policy import resolve_rule
from ogk_agent.time_runtime import verify_policy


def configure(client,**changes):
    policy=client.get('/api/children/1/policy').json()
    policy.update(changes)
    response=client.put('/api/children/1/policy',json=policy)
    assert response.status_code==200,response.text
    return response.json()


def request(client,subject='games.example',**changes):
    payload={'kind':'wrong_block','target_type':'domain','subject':subject,'reason':'Con cần dùng để làm bài.'}
    payload.update(changes)
    response=client.post('/api/children/1/requests',json=payload)
    assert response.status_code in (200,201),response.text
    return response.json()


def decide(client,item,**changes):
    payload={'decision':'approved'};payload.update(changes)
    return client.post(f"/api/requests/{item['id']}/decision",json=payload)


def test_domain_approval_removes_blocks_adds_allow_and_signed_policy(client):
    before=configure(client,blocked_domains=['games.example','sub.games.example','other.example'],safe_domains=[],category_actions={'games':'block'})
    item=request(client,' Games.Example. ')
    assert item['subject']=='games.example'
    result=decide(client,item)
    assert result.status_code==200 and result.json()['status']=='approved'
    policy=client.get('/api/agent/policy',headers=DEVICE_HEADERS).json()
    verify_policy(policy,'demo-device-token','demo-device-001')
    assert policy['version']==before['version']+1
    assert policy['blocked_domains']==['other.example'] and policy['safe_domains']==['games.example']
    assert decide_domain('sub.games.example',policy,{'games.example':'games'})[0]=='allow'
    assert decide_domain('other.example',policy,{})[0]=='block'
    assert result.json()['resolution']['removed_domains']==['games.example','sub.games.example']
    assert result.json()['parent_response']
    audit=next(row for row in client.get('/api/audit').json() if row['action']=='resolve_request_policy')
    assert audit['old_value']['blocked_domains']==before['blocked_domains']
    assert audit['new_value']['safe_domains']==['games.example'] and audit['source_ip']=='testclient'


def test_subdomain_exception_preserves_parent_and_siblings(client):
    configure(client,blocked_domains=['games.example','deep.portal.games.example'],safe_domains=[])
    item=request(client,'portal.games.example');assert decide(client,item).status_code==200
    policy=client.get('/api/children/1/policy').json()
    assert policy['blocked_domains']==['games.example']
    assert decide_domain('portal.games.example',policy,{})[0]=='allow'
    assert decide_domain('deep.portal.games.example',policy,{})[0]=='allow'
    assert decide_domain('sibling.games.example',policy,{})[0]=='block'


def test_category_only_block_is_overridden_without_allowing_entire_category(client):
    configure(client,blocked_domains=[],safe_domains=[],category_actions={'games':'block'})
    assert decide(client,request(client)).status_code==200
    policy=client.get('/api/children/1/policy').json()
    assert decide_domain('games.example',policy,{'games.example':'games'})[0]=='allow'
    assert decide_domain('other.example',policy,{'other.example':'games'})[0]=='block'


@pytest.mark.parametrize('subject',['https://games.example/private?q=secret','games.example/path','*.example','C:\\Lab\\game.exe','127.0.0.1','not a domain','example..com'])
def test_invalid_domain_or_full_url_never_enters_request_history(client,subject):
    result=client.post('/api/children/1/requests',json={'kind':'wrong_block','target_type':'domain','subject':subject,'reason':'Lab request'})
    assert result.status_code==422


def test_domain_idna_and_blank_reason_validation(client):
    item=request(client,'học.example')
    assert item['subject']=='xn--hc-68s.example'
    result=client.post('/api/children/1/requests',json={'kind':'wrong_block','subject':'x.example','reason':'   '})
    assert result.status_code==422


def test_rejection_keeps_rules_and_provides_feedback(client):
    before=configure(client,blocked_domains=['games.example'],safe_domains=[])
    result=decide(client,request(client),decision='denied')
    assert result.status_code==200 and result.json()['parent_response']
    assert result.json()['resolution']['action']=='denied'
    assert client.get('/api/children/1/policy').json()==before


def test_time_grant_retries_are_idempotent_and_conflicting_decisions_refused(client):
    item=request(client,'',kind='extra_time',target_type=None,requested_minutes=15)
    before=client.get('/api/children/1/policy').json()
    first=decide(client,item,response='Đồng ý cho hôm nay.');second=decide(client,item,response='Đồng ý cho hôm nay.')
    assert first.status_code==second.status_code==200 and second.json()['duplicate']
    after=client.get('/api/children/1/policy').json()
    assert after['extra_minutes_today']==before['extra_minutes_today']+15
    assert after['version']==before['version']+1
    assert decide(client,item,decision='denied').status_code==409
    assert decide(client,item,response='Khác nội dung').status_code==409


def test_concurrent_decision_and_independent_grants_do_not_double_or_lose_time(client):
    first=request(client,'',kind='extra_time',target_type=None,requested_minutes=15)
    second=request(client,'',kind='extra_time',target_type=None,requested_minutes=20)
    before=client.get('/api/children/1/policy').json()
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(lambda item:decide(client,item),[first,first,second,second]))
    assert all(result.status_code==200 for result in results)
    after=client.get('/api/children/1/policy').json()
    assert after['extra_minutes_today']==before['extra_minutes_today']+35
    assert after['version']==before['version']+2
    with client.app.state.SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action=='request_approved'))==2


def test_hash_application_approval_removes_only_selected_rule(client):
    a,b='a'*64,'b'*64
    configure(client,blocked_apps=['renamed.exe','other.exe'],application_rules=[{'name':'Friendly game','sha256':a,'action':'block','reason':'Giới hạn lab'},{'name':'Other game','sha256':b,'action':'block','reason':'Giới hạn khác'}])
    item=request(client,'RENAMED.EXE',target_type='application')
    result=decide(client,item,application_sha256=a)
    assert result.status_code==200
    policy=client.get('/api/children/1/policy').json()
    assert policy['blocked_apps']==['other.exe']
    assert resolve_rule(policy['application_rules'],a)['action']=='allow'
    assert resolve_rule(policy['application_rules'],b)['action']=='block'


def test_application_approval_requires_known_hash_or_matching_name_rule(client):
    configure(client,blocked_apps=[],application_rules=[{'name':'game.exe','sha256':'a'*64,'action':'block','reason':'Giới hạn lab'}])
    item=request(client,'game.exe',target_type='application')
    assert decide(client,item).status_code==422
    assert decide(client,item,application_sha256='b'*64).status_code==409
    assert client.get('/api/requests?request_status=pending').json()[-1]['status']=='pending'


def test_legacy_name_warning_can_be_removed_without_changing_hash_rules(client):
    configure(client,blocked_apps=['game.exe'],application_rules=[])
    item=request(client,'game.exe',target_type=None)
    assert item['target_type']=='application'
    result=decide(client,item)
    assert result.status_code==200
    assert 'cảnh báo theo tên' in result.json()['resolution']['summary']
    assert client.get('/api/children/1/policy').json()['blocked_apps']==[]


def test_submission_retries_and_pending_aliases_keep_one_request_after_decision(client):
    payload={'kind':'wrong_block','subject':'games.example','reason':'Lab request','client_request_id':'request-submit-00001'}
    first=client.post('/api/children/1/requests',json=payload).json()
    alias=client.post('/api/children/1/requests',json={**payload,'client_request_id':'request-submit-00002'}).json()
    assert first['id']==alias['id'] and alias['duplicate']
    assert decide(client,first).status_code==200
    retry=client.post('/api/children/1/requests',json=payload).json()
    assert retry['id']==first['id'] and retry['status']=='approved'
    changed=client.post('/api/children/1/requests',json={**payload,'subject':'different.example'})
    assert changed.status_code==409


def test_concurrent_submissions_share_pending_request(client):
    def submit(index):
        return client.post('/api/children/1/requests',json={'kind':'wrong_block','subject':'games.example','reason':'Same intent','client_request_id':f'parallel-submit-{index:04d}'})
    with ThreadPoolExecutor(max_workers=3) as pool:responses=list(pool.map(submit,range(3)))
    assert all(result.status_code in (200,201) for result in responses)
    assert len({result.json()['id'] for result in responses})==1


def test_stale_policy_form_cannot_undo_approved_exception(client):
    original=configure(client,blocked_domains=['games.example'],safe_domains=[])
    assert decide(client,request(client)).status_code==200
    stale={**original,'expected_version':original['version']}
    assert client.put('/api/children/1/policy',json=stale).status_code==409
    assert client.get('/api/children/1/policy').json()['safe_domains']==['games.example']


def test_full_allowlist_rolls_back_decision_instead_of_false_approval(client):
    before=configure(client,safe_domains=[f'safe{i}.example' for i in range(100)],blocked_domains=['games.example'])
    item=request(client);assert decide(client,item).status_code==409
    assert client.get('/api/children/1/policy').json()==before
    assert next(row for row in client.get('/api/requests').json() if row['id']==item['id'])['status']=='pending'


def test_request_feed_pagination_status_scope_and_child_permissions(client):
    first=request(client);second=request(client,'other.example');decide(client,first)
    feed=client.get('/api/children/1/requests?request_status=approved&limit=1').json()
    assert feed['total_count']==1 and len(feed['items'])==1 and feed['items'][0]['id']==first['id']
    assert feed['pending_count']>=1 and feed['audits']
    assert client.get('/api/children/1/requests?request_status=unknown').status_code==422
    assert client.post('/auth/login',json={'role':'child','child_id':1,'password':'246810'}).status_code==200
    client.headers['X-CSRF-Token']=digest('csrf:'+client.cookies.get('ogk_session'))
    assert client.get('/api/children/1/requests').status_code==200
    assert client.get('/api/children/2/requests').status_code==403
    assert decide(client,second).status_code==403


def test_legacy_approval_needs_explicit_repair_but_time_is_not_granted_twice(client):
    configure(client,blocked_domains=['legacy.example'],safe_domains=[])
    with client.app.state.SessionLocal() as db:
        domain=ChildRequest(child_id=1,kind='wrong_block',subject='legacy.example',reason='Legacy report',status='approved',parent_response='Đồng ý cũ')
        time=ChildRequest(child_id=1,kind='extra_time',requested_minutes=15,reason='Legacy time',status='approved')
        db.add_all([domain,time]);db.commit();domain_id,time_id=domain.id,time.id
    feed=client.get('/api/children/1/requests').json()
    assert next(item for item in feed['items'] if item['id']==domain_id)['needs_policy_resolution']
    assert client.get('/api/children/1/policy').json()['safe_domains']==[]
    result=decide(client,{'id':domain_id})
    assert result.status_code==200 and result.json()['resolution']['repaired_legacy_approval']
    assert result.json()['parent_response']=='Đồng ý cũ'
    assert decide(client,{'id':time_id}).status_code==409


def test_submission_receipts_are_deleted_with_retention_and_profile(client):
    from server.app.retention import purge_expired
    item=request(client,client_request_id='request-retention-0001')
    with client.app.state.SessionLocal() as db:
        db.get(ChildRequest,item['id']).created_at=utc_now()-timedelta(days=91);db.commit();purge_expired(db)
        assert db.get(RequestSubmission,(1,'request-retention-0001')) is None
    request(client,client_request_id='request-delete-000001')
    assert client.delete('/api/children/1',headers={'X-Confirm-Delete':'1'}).status_code==200
    with client.app.state.SessionLocal() as db:assert db.scalar(select(func.count()).select_from(RequestSubmission))==0


def test_resolution_encrypted_at_rest(client):
    item=request(client);assert decide(client,item).status_code==200
    with client.app.state.SessionLocal() as db:
        raw=db.execute(text('SELECT resolution_json FROM child_requests WHERE id=:id'),{'id':item['id']}).scalar()
        assert raw.startswith('ogk-aesgcm-v1:') and 'games.example' not in raw


def test_long_domain_is_not_truncated_when_reported_or_approved(client):
    domain='.'.join(['a'*63,'b'*63,'c'*63,'d'*61])
    assert len(domain)==253
    item=request(client,domain)
    assert item['subject']==domain
    assert decide(client,item).status_code==200
    assert domain in client.get('/api/children/1/policy').json()['safe_domains']


def test_old_database_adds_request_columns_and_encrypts_legacy_resolution(tmp_path):
    from server.app.main import create_app
    from server.app.database import make_session_factory
    from server.app.request_workflow import request_payload
    url='sqlite:///'+(tmp_path/'upgrade.db').as_posix()
    app=create_app(url)
    engine=app.state.SessionLocal.kw['bind']
    with app.state.SessionLocal() as db:
        item=ChildRequest(child_id=1,kind='wrong_block',subject='legacy.example',reason='Old report',status='approved')
        db.add(item);db.commit();identity=item.id
    with engine.begin() as connection:
        for column in ('target_type','resolution_json','decision_fingerprint'):
            connection.exec_driver_sql('ALTER TABLE child_requests DROP COLUMN '+column)
        connection.exec_driver_sql("DELETE FROM app_settings WHERE key='encryption_v4'")
    engine.dispose()
    factory=make_session_factory(url)
    try:
        with factory() as db:
            item=db.get(ChildRequest,identity)
            assert request_payload(item)['needs_policy_resolution']
            raw=db.execute(text('SELECT resolution_json FROM child_requests WHERE id=:id'),{'id':identity}).scalar()
            assert raw.startswith('ogk-aesgcm-v1:')
    finally:factory.kw['bind'].dispose()
