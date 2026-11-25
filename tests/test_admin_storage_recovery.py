import pytest
from sqlalchemy import text,select
from cryptography.exceptions import InvalidTag
from server.app.models import Child,LoginAccount
from server.app.auth import digest,verify
from server.app.reset_credentials import reset


def test_admin_status_only_and_own_password(client):
    assert client.get('/admin').status_code==403
    result=client.post('/auth/login',json={'role':'admin','email':'admin@ogk.local','password':'System-Admin-Lab-123'})
    assert result.status_code==200 and result.json()['redirect']=='/admin'
    client.headers['X-CSRF-Token']=digest('csrf:'+client.cookies.get('ogk_session'))
    assert client.get('/admin').status_code==200
    for path in ('/','/api/children','/child-view/1','/api/children/1/export'):
        assert client.get(path).status_code==403
    assert client.post('/auth/change-password',json={'current_password':'System-Admin-Lab-123','new_password':'New-admin-pass-123'}).status_code==200
    with client.app.state.SessionLocal() as db:
        assert verify('Lab-Only-Change-Me-123',db.get(LoginAccount,'parent@ogk.local').password_hash)
        assert verify('New-admin-pass-123',db.get(LoginAccount,'admin@ogk.local').password_hash)


def test_parent_pin_reset_and_no_pin_in_audit(client):
    assert client.post('/api/children/1/pin',json={'pin':'654321'}).status_code==200
    assert '654321' not in client.get('/api/audit').text
    assert client.post('/auth/login',json={'role':'child','child_id':1,'password':'246810'}).status_code==401
    assert client.post('/auth/login',json={'role':'child','child_id':1,'password':'654321'}).status_code==200


def test_local_credential_recovery_revokes_sessions(client):
    reset(client.app.state.SessionLocal,'parent@ogk.local','Recovered-parent-123')
    assert client.get('/api/children').status_code==401
    client.headers['X-CSRF-Token']=client.get('/auth/csrf').json()['csrf_token']
    assert client.post('/auth/login',json={'email':'parent@ogk.local','password':'Recovered-parent-123'}).status_code==200


def test_sensitive_sqlite_fields_encrypted_and_tamper_rejected(client):
    factory=client.app.state.SessionLocal
    with factory() as db:
        db.get(Child,1).name='Private test name';db.commit()
        encoded=db.execute(text('SELECT name FROM children WHERE id=1')).scalar()
        assert encoded.startswith('ogk-aesgcm-v1:') and 'Private test name' not in encoded
        db.execute(text('UPDATE children SET name=:name WHERE id=1'),{'name':encoded[:-4]+'AAAA'});db.commit()
    with factory() as db:
        with pytest.raises((InvalidTag,ValueError)):db.get(Child,1)
