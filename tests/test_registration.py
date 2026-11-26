import json
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient
from sqlalchemy import select, text

from server.app.auth import digest
from server.app.models import ParentProfile, AuditLog, Child, WebSession


PASSWORD = 'Parent-password-123!'


def csrf(browser):
    browser.headers['X-CSRF-Token'] = browser.get('/auth/csrf').json()['csrf_token']


def register(browser, email='alice@example.com', **changes):
    csrf(browser)
    data = dict(email=email, full_name='Nguyễn An', phone='0912345678', relationship='mother',
                password=PASSWORD, password_confirm=PASSWORD, consent=True)
    data.update(changes)
    return browser.post('/auth/register', json=data)


def login(browser, email, password=PASSWORD):
    csrf(browser)
    response = browser.post('/auth/login', json=dict(email=email, password=password))
    if response.status_code == 200:
        browser.headers['X-CSRF-Token'] = digest('csrf:' + browser.cookies.get('ogk_session'))
    return response


def test_registration_profile_encryption_and_pages(client):
    with TestClient(client.app) as browser:
        for path in ('/register', '/forgot-password', '/privacy'):
            assert browser.get(path).status_code == 200
        result = register(browser, ' Alice@Example.COM ')
        assert result.status_code == 201
        code = result.json()['recovery_code']
        assert result.json()['email'] == 'alice@example.com'
        assert browser.get('/auth/profile').status_code == 401
        assert register(browser).status_code == 409
        assert login(browser, 'ALICE@example.com').status_code == 200
        assert browser.get('/account').status_code == 200
        profile = browser.get('/auth/profile').json()
        assert profile['full_name'] == 'Nguyễn An' and profile['email_verified'] is False
        assert profile['recovery_configured'] is True
        assert browser.get('/api/children').json() == []
        assert 'Chưa có hồ sơ trẻ' in browser.get('/').text
        assert browser.put('/auth/profile', json=dict(full_name='Mẹ An', phone='', relationship='guardian')).status_code == 200
        assert browser.get('/auth/profile').json()['full_name'] == 'Mẹ An'
        with client.app.state.SessionLocal() as db:
            raw = db.execute(text('SELECT full_name, phone, recovery_hash FROM parent_profiles WHERE identity=:email'), {'email':'alice@example.com'}).one()
            assert raw.full_name != 'Mẹ An' and raw.phone != ''
            assert raw.recovery_hash == digest(code.replace('-', ''))
            audits = list(db.scalars(select(AuditLog).where(AuditLog.owner_identity == 'alice@example.com')))
            serialized = json.dumps([row.new_value_json for row in audits])
            assert PASSWORD not in serialized and code not in serialized and '0912345678' not in serialized


def test_register_validation_csrf_and_rate(client):
    with TestClient(client.app) as browser:
        assert browser.post('/auth/register', json={}).status_code == 403
        for changes in ({'consent':False}, {'phone':'abc'}, {'password_confirm':'secret-not-echoed'}, {'email':'not-email'}, {'relationship':'admin'}):
            response = register(browser, **changes)
            assert response.status_code == 422
            assert 'secret-not-echoed' not in response.text and PASSWORD not in response.text
        response = register(browser)
        assert response.status_code == 429 and response.headers['Retry-After'] == '900'
        assert browser.post('/auth/register', headers={'Origin':'https://other.example'}, json={}).status_code == 403


def test_household_isolation_reads_writes_audit_and_deletion(client):
    with TestClient(client.app) as a, TestClient(client.app) as b:
        assert register(a).status_code == 201
        assert register(b, 'bob@example.com').status_code == 201
        login(a, 'alice@example.com'); login(b, 'bob@example.com')
        own = a.post('/api/children', json=dict(name='Minh', age=10, pin='123456')).json()
        other = b.post('/api/children', json=dict(name='Lan', age=9, pin='654321')).json()
        child_id, device = other['id'], other['device_id']
        assert [row['id'] for row in a.get('/api/children').json()] == [own['id']]
        for path in (f'/child-view/{child_id}', f'/?child_id={child_id}',
                     f'/api/children/{child_id}/policy', f'/api/children/{child_id}/report',
                     f'/api/children/{child_id}/export', f'/api/children/{child_id}/requests',
                     f'/api/devices/{device}/commands'):
            assert a.get(path).status_code == 404, path
        for path, data in ((f'/api/children/{child_id}/pin', {'pin':'111111'}),
                           (f'/api/devices/{device}/pair-code', {}),
                           (f'/api/devices/{device}/revoke', {}),
                           (f'/api/devices/{device}/commands', {'kind':'lock','reason':'test','idempotency_key':'cross-household-lock-001'})):
            assert a.post(path, json=data).status_code == 404, path
        assert a.delete(f'/api/children/{child_id}', headers={'X-Confirm-Delete':str(child_id)}).status_code == 404
        update = dict(daily_limit_minutes=150, warning_minutes=10, allowed_start='07:00', allowed_end='21:00', blocked_apps=[], blocked_domains=[], safe_domains=[])
        assert a.put(f'/api/children/{child_id}/policy', json=update).status_code == 404
        item = b.post(f'/api/children/{child_id}/requests', json={'kind':'extra_time','requested_minutes':15,'reason':'Học thêm'}).json()
        assert a.post(f"/api/requests/{item['id']}/decision", json={'decision':'approved'}).status_code == 404
        assert a.get('/api/requests').json() == []
        assert 'bob@example.com' not in a.get('/api/audit').text
        policy = a.get(f"/api/children/{own['id']}/policy").json()
        assert policy['updated_by'] == 'alice@example.com'
        assert 'Chào bé Minh, hôm nay con còn' in a.get(f"/child-view/{own['id']}").text
        assert b.delete(f'/api/children/{child_id}', headers={'X-Confirm-Delete':str(child_id)}).status_code == 200
        assert a.get('/api/deletions').json() == []
        assert len(b.get('/api/deletions').json()) == 1
        # Device authentication must not inherit the parent's unrelated household scope.
        assert a.get('/api/agent/policy', headers={'X-Device-ID':'demo-device-001','X-Device-Token':'demo-device-token'}).status_code == 200


def test_recovery_single_use_revokes_only_own_sessions(client):
    with TestClient(client.app) as a, TestClient(client.app) as b, TestClient(client.app) as guest:
        code = register(a).json()['recovery_code']
        register(b, 'bob@example.com')
        login(a, 'alice@example.com'); login(b, 'bob@example.com')
        csrf(guest)
        payload = dict(email='alice@example.com', recovery_code=code, new_password='Recovered-password-456!', password_confirm='Recovered-password-456!')
        result = guest.post('/auth/recover', json=payload)
        assert result.status_code == 200
        assert result.json()['recovery_code'] != code
        assert a.get('/auth/profile').status_code == 401
        assert b.get('/auth/profile').status_code == 200
        assert guest.post('/auth/recover', json=payload).status_code == 401
        assert login(a, 'alice@example.com').status_code == 401
        assert login(a, 'alice@example.com', payload['new_password']).status_code == 200
        assert a.post('/auth/recovery-code', json={'current_password':'wrong'}).status_code == 401
        rotated = a.post('/auth/recovery-code', json={'current_password':payload['new_password']})
        assert rotated.status_code == 200
        assert rotated.json()['recovery_code'] != result.json()['recovery_code']
        payload['recovery_code'] = result.json()['recovery_code']
        assert guest.post('/auth/recover', json=payload).status_code == 401


def test_change_password_is_scoped_and_child_cannot_manage_parent(client):
    with TestClient(client.app) as a, TestClient(client.app) as b:
        register(a); register(b, 'bob@example.com')
        login(a, 'alice@example.com'); login(b, 'bob@example.com')
        assert a.post('/auth/change-password', json={'current_password':PASSWORD, 'new_password':'Replacement-password-123!'}).status_code == 200
        assert a.get('/auth/profile').status_code == 401
        assert b.get('/auth/profile').status_code == 200
    csrf(client)
    assert client.post('/auth/login', json={'role':'child','child_id':1,'password':'246810'}).status_code == 200
    client.headers['X-CSRF-Token'] = digest('csrf:' + client.cookies.get('ogk_session'))
    for path in ('/account', '/auth/profile'):
        assert client.get(path).status_code == 403
    assert client.post('/auth/recovery-code', json={'current_password':'246810'}).status_code == 403


def test_concurrent_signup_and_single_use_recovery(client):
    with TestClient(client.app) as a, TestClient(client.app) as b:
        csrf(a); csrf(b)
        payload = dict(email='race@example.com',full_name='Nguyễn Bình',phone='',relationship='father',password=PASSWORD,password_confirm=PASSWORD,consent=True)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda browser:browser.post('/auth/register',json=payload), (a,b)))
        assert sorted(row.status_code for row in results) == [201,409]
        code = next(row.json()['recovery_code'] for row in results if row.status_code == 201)
        payload = dict(email='race@example.com',recovery_code=code,new_password='Recovered-password-123!',password_confirm='Recovered-password-123!')
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda browser:browser.post('/auth/recover',json=payload), (a,b)))
        assert sorted(row.status_code for row in results) == [200,401]


def test_local_operator_recovery_preserves_other_household_sessions(client):
    from server.app.reset_credentials import reset
    with TestClient(client.app) as a, TestClient(client.app) as b:
        register(a); register(b,'bob@example.com')
        login(a,'alice@example.com');login(b,'bob@example.com')
        reset(client.app.state.SessionLocal,'alice@example.com','Local-password-456!')
        assert a.get('/auth/profile').status_code == 401
        assert b.get('/auth/profile').status_code == 200
        assert login(a,'alice@example.com','Local-password-456!').status_code == 200
        assert 'credential_recovered' in a.get('/api/audit').text
        assert 'credential_recovered' not in b.get('/api/audit').text


def test_legacy_database_migrates_ownership_and_session_identity(client):
    from server.app.database import make_session_factory
    engine = client.app.state.SessionLocal.kw['bind']
    url = str(engine.url)
    with engine.begin() as connection:
        for table,column in (('children','parent_identity'),('audit_logs','owner_identity'),('data_deletions','owner_identity')):
            connection.exec_driver_sql(f'DROP INDEX ix_{table}_{column}')
        for table,column in (('children','parent_identity'),('policies','updated_by'),('audit_logs','owner_identity'),('data_deletions','owner_identity'),('web_sessions','identity')):
            connection.exec_driver_sql(f'ALTER TABLE {table} DROP COLUMN {column}')
    engine.dispose()
    factory = make_session_factory(url)
    try:
        with factory() as db:
            assert db.get(Child,1).parent_identity == 'parent@ogk.local'
            assert db.get(WebSession,digest(client.cookies.get('ogk_session'))).identity == 'parent@ogk.local'
        assert client.get('/api/children').status_code == 200
    finally:factory.kw['bind'].dispose()
