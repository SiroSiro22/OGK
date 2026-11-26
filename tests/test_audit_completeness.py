import json
import pytest
from sqlalchemy import select,text
from server.app.models import AuditLog,LoginAccount,ParentProfile,Device
from test_app import DEVICE_HEADERS
from test_registration import register


def latest(client,action):
    with client.app.state.SessionLocal() as db:
        row=db.scalar(select(AuditLog).where(AuditLog.action==action).order_by(AuditLog.id.desc()))
        assert row is not None
        assert row.actor and row.source_ip and row.created_at
        return json.loads(row.old_value_json),json.loads(row.new_value_json)


def test_avatar_profile_and_pin_have_before_after_without_credentials(client):
    assert client.put('/api/children/1/avatar',json={'avatar':'fox'}).status_code==200
    assert latest(client,'avatar_updated')==({'avatar':'cat'},{'avatar':'fox'})
    assert client.put('/auth/profile',json={'full_name':'Mẹ An','phone':'0912345678','relationship':'mother'}).status_code==200
    old,new=latest(client,'parent_profile_updated')
    assert old['full_name']=='Phụ huynh demo' and new['full_name']=='Mẹ An'
    assert old['phone_configured'] is False and new['phone_configured'] is True
    assert '0912345678' not in json.dumps([old,new])
    assert client.post('/api/children/1/pin',json={'pin':'123456'}).status_code==200
    old,new=latest(client,'child_pin_reset')
    assert old['credential_revision']==1 and new['credential_revision']==2
    assert new['sessions_revoked'] is True
    with client.app.state.SessionLocal() as db:
        account=db.get(LoginAccount,'child:1')
        raw=' '.join(str(row) for row in db.execute(text('SELECT old_value_json,new_value_json FROM audit_logs')))
        decoded=' '.join(row.old_value_json+row.new_value_json for row in db.scalars(select(AuditLog)))
        assert 'Mẹ An' not in raw and account.password_hash not in decoded and '123456' not in decoded


def test_password_and_recovery_code_revisions(client):
    assert client.post('/auth/recovery-code',json={'current_password':'Lab-Only-Change-Me-123'}).status_code==200
    assert latest(client,'recovery_code_rotated')==({'recovery_revision':0},{'recovery_revision':1})
    assert client.post('/auth/change-password',json={'current_password':'Lab-Only-Change-Me-123','new_password':'New-password-123!'}).status_code==200
    old,new=latest(client,'password_changed')
    assert old['credential_revision']==1 and new['credential_revision']==2
    assert 'New-password-123!' not in json.dumps([old,new])


def test_contact_change_has_revision_but_never_duplicates_phone_in_audit(client):
    payload={'full_name':'Mẹ An','phone':'0912345678','relationship':'mother'}
    assert client.put('/auth/profile',json=payload).status_code==200
    payload['phone']='0987654321'
    assert client.put('/auth/profile',json=payload).status_code==200
    old,new=latest(client,'parent_profile_updated')
    assert new['profile_revision']==old['profile_revision']+1
    assert old['phone_configured'] and new['phone_configured']
    with client.app.state.SessionLocal() as db:
        before=len(list(db.scalars(select(AuditLog).where(AuditLog.action=='parent_profile_updated'))))
        history=' '.join(row.old_value_json+row.new_value_json for row in db.scalars(select(AuditLog)))
        assert '0912345678' not in history and '0987654321' not in history
    assert client.put('/auth/profile',json=payload).status_code==200
    with client.app.state.SessionLocal() as db:assert len(list(db.scalars(select(AuditLog).where(AuditLog.action=='parent_profile_updated'))))==before


def test_local_recovery_invalidates_old_recovery_code(client):
    from server.app.reset_credentials import reset
    from test_registration import csrf
    from fastapi.testclient import TestClient
    created=register(client).json()
    reset(client.app.state.SessionLocal,'alice@example.com','Local-password-123!')
    with TestClient(client.app) as guest:
        csrf(guest)
        result=guest.post('/auth/recover',json={'email':'alice@example.com','recovery_code':created['recovery_code'],'new_password':'Replay-password-123!','password_confirm':'Replay-password-123!'})
        assert result.status_code==401
    old,new=latest(client,'credential_recovered')
    assert new['recovery_revision']==old['recovery_revision']+1 and new['recovery_configured'] is False


def test_add_time_audits_policy_and_ack_only_once(client):
    payload={'idempotency_key':'audit-command-000001','kind':'add_time','reason':'Làm bài thêm'}
    assert client.post('/api/devices/demo-device-001/commands',json=payload).status_code==200
    old,new=latest(client,'command_policy_updated')
    assert new['extra_minutes_today']==old['extra_minutes_today']+15
    assert new['version']==old['version']+1
    assert client.post('/api/devices/demo-device-001/commands',json=payload).status_code==200
    url='/api/agent/commands/audit-command-000001/ack'
    assert client.post(url,headers=DEVICE_HEADERS,json={'status':'applied'}).status_code==200
    assert client.post(url,headers=DEVICE_HEADERS,json={'status':'applied'}).status_code==200
    before,after=latest(client,'command_ack')
    assert before['status']=='pending' and after['status']=='applied'
    with client.app.state.SessionLocal() as db:
        assert len(list(db.scalars(select(AuditLog).where(AuditLog.action=='command_ack'))))==1
        assert len(list(db.scalars(select(AuditLog).where(AuditLog.action=='command_policy_updated'))))==1


def test_device_rotation_and_revoke_explain_state_without_secrets(client):
    pairing=client.post('/api/devices/demo-device-001/pair-code').json()
    old,new=latest(client,'pairing_consent')
    assert old['pairing_pending'] is False and new['pairing_pending'] is True
    first=client.post('/api/agent/enroll',json={'code':pairing['code']}).json()
    old,new=latest(client,'device_credentials_issued')
    assert new['credential_revision']==old['credential_revision']+1
    result=client.post('/api/agent/token/refresh',json={'device_id':first['device_id'],'refresh_token':first['refresh_token']})
    assert result.status_code==200
    second=result.json()
    old,new=latest(client,'device_token_rotated')
    assert new['credential_revision']==old['credential_revision']+1
    assert client.post('/api/devices/demo-device-001/revoke').status_code==200
    old,new=latest(client,'device_revoked')
    assert old['access_enabled'] is True and new['access_enabled'] is False
    with client.app.state.SessionLocal() as db:
        values=' '.join(row.old_value_json+row.new_value_json for row in db.scalars(select(AuditLog)))
        for secret in [pairing['code'],first['device_token'],first['refresh_token'],first['policy_key'],second['refresh_token']]:assert secret not in values


def test_revocation_also_invalidates_outstanding_pairing_consent(client):
    old=client.post('/api/devices/demo-device-001/pair-code').json()['code']
    assert client.post('/api/devices/demo-device-001/revoke').status_code==200
    assert client.post('/api/agent/enroll',json={'code':old}).status_code==401
    row=client.get('/api/family').json()['children'][0]
    assert row['devices'][0]['paired'] is False
    new=client.post('/api/devices/demo-device-001/pair-code').json()['code']
    assert client.post('/api/agent/enroll',json={'code':new}).status_code==200


def test_revisions_upgrade_old_database_without_resetting_credentials(client):
    assert register(client).status_code==201
    engine=client.app.state.SessionLocal.kw['bind'];url=str(engine.url)
    with engine.begin() as connection:
        for table,column in [('login_accounts','credential_revision'),('devices','credential_revision'),('parent_profiles','recovery_revision')]:connection.exec_driver_sql(f'ALTER TABLE {table} DROP COLUMN {column}')
    engine.dispose()
    from server.app.database import make_session_factory
    factory=make_session_factory(url)
    try:
        with factory() as db:
            assert db.get(LoginAccount,'alice@example.com').credential_revision==1
            assert db.get(ParentProfile,'alice@example.com').recovery_revision==1
            assert db.get(ParentProfile,'parent@ogk.local').recovery_revision==0
            assert db.get(Device,'demo-device-001').credential_revision==0
    finally:factory.kw['bind'].dispose()


@pytest.mark.parametrize('field',['password_hash','refresh_token','recovery_code','policy_key'])
def test_audit_snapshot_rejects_secret_fields(client,field):
    from server.app.audit import change
    with client.app.state.SessionLocal() as db,pytest.raises(ValueError,match='Secret fields'):
        change(db,actor='parent@ogk.local',action='test',entity='account',entity_id='parent@ogk.local',old={},new={'nested':[{field:'never-record'}]})
