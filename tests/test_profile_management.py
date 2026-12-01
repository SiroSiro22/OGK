import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, func, text

from server.app.models import Child, Device, Policy, AuditLog
from test_family import add_child
from test_registration import register, login, csrf


def test_update_child_preserves_device_policy_and_audits_once(client):
    child = add_child(client)
    url = f"/api/children/{child['id']}/profile"
    before = client.get(url).json()
    with client.app.state.SessionLocal() as db:
        device = db.scalar(select(Device).where(Device.child_id == child['id']))
        device_id, credential = device.id, device.token_hash
        policy = db.scalar(select(Policy).where(Policy.child_id == child['id']))
        policy_id, policy_version = policy.id, policy.version
    payload = {'name':'  Bé Mây  ', 'age':10, 'expected_revision':before['profile_revision']}
    result = client.put(url, json=payload)
    assert result.status_code == 200, result.text
    assert result.json()['name'] == 'Bé Mây' and result.json()['profile_revision'] == 2
    assert client.put(url, json=payload).json()['duplicate'] is True
    assert 'Bé Mây' in client.get(f"/child-view/{child['id']}").text
    with client.app.state.SessionLocal() as db:
        assert db.get(Device,device_id).token_hash == credential
        assert db.get(Policy,policy_id).version == policy_version
        logs = list(db.scalars(select(AuditLog).where(AuditLog.action == 'child_profile_updated')))
        assert len(logs) == 1
        assert json.loads(logs[0].old_value_json)['name'] == before['name']
        assert json.loads(logs[0].new_value_json)['profile_revision'] == 2


def test_stale_child_revision_is_rejected_and_get_can_recover(client):
    url = '/api/children/1/profile'
    assert client.put(url,json={'name':'Bé Hoa','age':10,'expected_revision':1}).status_code == 200
    assert client.put(url,json={'name':'Bé Nam','age':9,'expected_revision':1}).status_code == 409
    latest = client.get(url).json()
    assert latest['name'] == 'Bé Hoa'
    assert client.put(url,json={'name':'Bé Nam','age':9,'expected_revision':latest['profile_revision']}).status_code == 200


def test_concurrent_edits_do_not_overwrite_each_other(client):
    def update(name):
        return client.put('/api/children/1/profile',json={'name':name,'age':11,'expected_revision':1}).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(update, ['Bé Mai','Bé Lan'])) == [200,409]
    assert client.get('/api/children/1/profile').json()['profile_revision'] == 2


def test_device_rename_preserves_credentials_and_rejects_stale(client):
    with client.app.state.SessionLocal() as db:
        device = db.scalar(select(Device).where(Device.child_id == 1))
        device_id = device.id
        before = (device.token_hash,device.fingerprint_hash,device.credential_revision,device.child_id)
    url = f'/api/devices/{device_id}/profile'
    result = client.put(url,json={'name':' Laptop học tập ', 'expected_revision':1})
    assert result.status_code == 200 and result.json()['name'] == 'Laptop học tập'
    assert client.put(url,json={'name':'Laptop học tập','expected_revision':1}).json()['duplicate'] is True
    assert client.put(url,json={'name':'Tên cũ','expected_revision':1}).status_code == 409
    with client.app.state.SessionLocal() as db:
        device = db.get(Device,device_id)
        assert (device.token_hash,device.fingerprint_hash,device.credential_revision,device.child_id) == before
        assert db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == 'device_profile_updated')) == 1


def test_metadata_roles_household_scope_and_csrf(client):
    child = add_child(client)
    with client.app.state.SessionLocal() as db:
        device_id = db.scalar(select(Device.id).where(Device.child_id == child['id']))
    urls = [f"/api/children/{child['id']}/profile", f'/api/devices/{device_id}/profile']
    with TestClient(client.app) as other:
        for url in urls: assert other.get(url).status_code == 401
        register(other); login(other,'alice@example.com')
        for url in urls:
            assert other.get(url).status_code == 404
            assert other.put(url,json={'name':'Khác','age':10,'expected_revision':1} if 'children' in url else {'name':'Khác','expected_revision':1}).status_code == 404
        csrf(other)
        assert other.post('/auth/login',json={'role':'child','child_id':child['id'],'password':'123456'}).status_code == 200
        for url in urls: assert other.get(url).status_code == 403
    original = client.headers['X-CSRF-Token'];client.headers['X-CSRF-Token'] = 'bad'
    assert client.put(urls[0],json={'name':'Khác','age':10,'expected_revision':1}).status_code == 403
    client.headers['X-CSRF-Token'] = original


@pytest.mark.parametrize('changes', [
    {'name':'   '}, {'name':'x'*81}, {'name':'Bé\nAn'}, {'age':5},
    {'age':18}, {'age':True}, {'expected_revision':True}, {'pin':'123456'},
])
def test_profile_validation(client, changes):
    assert client.put('/api/children/1/profile',json={'name':'Bé An','age':11,'expected_revision':1,**changes}).status_code == 422


def test_profile_name_is_escaped_and_navigation_targets_exist(client):
    assert client.put('/api/children/1/profile',json={'name':'<script>alert(1)</script>','age':11,'expected_revision':1}).status_code == 200
    page = client.get('/').text
    assert '&lt;script&gt;alert(1)&lt;/script&gt;' in page
    assert '<script>alert(1)</script>' not in page
    for target in ['overview-section','policy-panel','requests-panel','shared-report','settings-heading','child-profile-settings','agent-status-panel']:
        assert f'id="{target}"' in page
    child_page = client.get('/child-view/1').text
    assert 'id="rules-section"' in child_page and 'data-metadata-form' not in child_page


def test_existing_database_upgrades_metadata_revisions(client):
    from server.app.database import make_session_factory
    factory = client.app.state.SessionLocal
    engine = factory.kw['bind']
    with engine.begin() as connection:
        connection.execute(text('ALTER TABLE children DROP COLUMN profile_revision'))
        connection.execute(text('ALTER TABLE devices DROP COLUMN profile_revision'))
    upgraded = make_session_factory(str(engine.url))
    try:
        with upgraded() as db:
            assert db.get(Child,1).profile_revision == 1
            assert db.scalar(select(Device).where(Device.child_id == 1)).profile_revision == 1
    finally: upgraded.kw['bind'].dispose()


def test_registered_parent_metadata_audit_stays_in_own_household(client):
    with TestClient(client.app) as other:
        register(other); login(other,'alice@example.com')
        child = add_child(other)
        assert other.put(f"/api/children/{child['id']}/profile",json={'name':'Bé Hạ','age':12,'expected_revision':1}).status_code == 200
        rows = [row for row in other.get('/api/audit').json() if row['action'] == 'child_profile_updated']
        assert len(rows) == 1 and rows[0]['actor'] == 'alice@example.com'
        assert rows[0]['new_value']['name'] == 'Bé Hạ'
    assert not any(row['action'] == 'child_profile_updated' for row in client.get('/api/audit').json())


@pytest.mark.parametrize('path',['/login','/register','/forgot-password','/account','/','/child-view/1'])
def test_mutation_forms_never_put_credentials_in_fallback_url(client,path):
    from html.parser import HTMLParser
    class Forms(HTMLParser):
        def __init__(self):
            super().__init__();self.forms=[];self.current=None
        def handle_starttag(self,tag,attrs):
            attributes=dict(attrs)
            if tag=='form':
                self.current={'method':attributes.get('method','get').lower(),'names':[]};self.forms.append(self.current)
            if tag=='input' and self.current is not None:self.current['names'].append(attributes.get('name',''))
        def handle_endtag(self,tag):
            if tag=='form':self.current=None
    page=client.get(path)
    assert page.status_code==200
    parser=Forms();parser.feed(page.text)
    assert parser.forms
    for form in parser.forms:
        if form['method']=='get':assert set(form['names']).issubset({'child_id','device_id'})
        else:assert form['method']=='post'
