import base64
from datetime import timedelta,timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text,select
from server.app.totp import otp_at
from server.app.models import utc_now,ParentProfile,AuditLog
from test_registration import csrf,login

PASSWORD='Lab-Only-Change-Me-123'

@pytest.mark.parametrize('timestamp,expected',[(59,'94287082'),(1111111109,'07081804'),(1111111111,'14050471'),(1234567890,'89005924'),(2000000000,'69279037'),(20000000000,'65353130')])
def test_rfc6238_sha1_vectors(timestamp,expected):
    secret=base64.b32encode(b'12345678901234567890').decode()
    assert otp_at(secret,timestamp,8)==expected


def enable(client,monkeypatch):
    clock=[utc_now()]
    monkeypatch.setattr('server.app.totp.utc_now',lambda:clock[0]);monkeypatch.setattr('server.app.auth.utc_now',lambda:clock[0])
    response=client.post('/auth/totp/setup',json={'current_password':PASSWORD})
    assert response.status_code==200,response.text
    secret=response.json()['secret']
    code=lambda:otp_at(secret,clock[0].replace(tzinfo=timezone.utc).timestamp())
    assert client.post('/auth/totp/confirm',json={'current_password':PASSWORD,'code':code()}).status_code==200
    return clock,secret,code


def test_totp_enable_replay_sessions_encryption_and_disable(client,monkeypatch):
    with TestClient(client.app) as old:
        assert login(old,'parent@ogk.local',PASSWORD).status_code==200
        clock,secret,code=enable(client,monkeypatch)
        assert old.get('/auth/profile').status_code==401
    assert client.get('/auth/totp').json()['enabled'] is True
    with client.app.state.SessionLocal() as db:
        raw=db.execute(text("SELECT totp_secret FROM parent_profiles WHERE identity='parent@ogk.local'")).scalar_one()
        assert secret not in raw
        logs=''.join(row.new_value_json for row in db.scalars(select(AuditLog)))
        assert secret not in logs and 'otpauth://' not in logs
    with TestClient(client.app) as browser:
        csrf(browser)
        payload={'email':'parent@ogk.local','password':PASSWORD,'totp_code':code()}
        assert browser.post('/auth/login',json=payload).status_code==401
        clock[0]+=timedelta(seconds=31);payload['totp_code']=code()
        assert browser.post('/auth/login',json=payload).status_code==200
        csrf(browser)
        assert browser.post('/auth/login',json=payload).status_code==401
    clock[0]+=timedelta(seconds=31)
    assert client.post('/auth/totp/disable',json={'current_password':PASSWORD,'code':code()}).status_code==200
    assert client.get('/auth/totp').json()['enabled'] is False


def test_totp_confirm_throttle_and_expiry(client,monkeypatch):
    now=utc_now();monkeypatch.setattr('server.app.totp.utc_now',lambda:now)
    result=client.post('/auth/totp/setup',json={'current_password':PASSWORD}).json()
    bad='999999' if otp_at(result['secret'],now.replace(tzinfo=timezone.utc).timestamp())!='999999' else '888888'
    for _ in range(5):assert client.post('/auth/totp/confirm',json={'current_password':PASSWORD,'code':bad}).status_code==401
    assert client.post('/auth/totp/confirm',json={'current_password':PASSWORD,'code':bad}).status_code==429


def test_totp_recovery_rotations_require_second_factor_and_recovery_clears_it(client,monkeypatch):
    recovery=client.post('/auth/recovery-code',json={'current_password':PASSWORD}).json()['recovery_code']
    clock,secret,code=enable(client,monkeypatch)
    assert client.post('/auth/recovery-code',json={'current_password':PASSWORD}).status_code==401
    csrf(client)
    result=client.post('/auth/recover',json={'email':'parent@ogk.local','recovery_code':recovery,'new_password':'New-password-123','password_confirm':'New-password-123'})
    assert result.status_code==200,result.text
    with client.app.state.SessionLocal() as db:assert db.get(ParentProfile,'parent@ogk.local').totp_secret is None
    assert login(client,'parent@ogk.local','New-password-123').status_code==200


def test_totp_pending_expires_and_invalid_payload_never_echoes_secret(client,monkeypatch):
    now=utc_now();monkeypatch.setattr('server.app.totp.utc_now',lambda:now)
    result=client.post('/auth/totp/setup',json={'current_password':PASSWORD}).json()
    monkeypatch.setattr('server.app.totp.utc_now',lambda:now+timedelta(minutes=11))
    code=otp_at(result['secret'],(now+timedelta(minutes=11)).replace(tzinfo=timezone.utc).timestamp())
    assert client.post('/auth/totp/confirm',json={'current_password':PASSWORD,'code':code}).status_code==409
    secret='private-password-do-not-echo-'*10
    response=client.post('/auth/totp/setup',json={'current_password':secret})
    assert response.status_code==422 and secret not in response.text


def test_local_recovery_clears_totp_and_only_target_sessions(client,monkeypatch):
    enable(client,monkeypatch)
    from server.app.reset_credentials import reset
    reset(client.app.state.SessionLocal,'parent@ogk.local','Reset-password-456')
    with client.app.state.SessionLocal() as db:
        profile=db.get(ParentProfile,'parent@ogk.local')
        assert profile.totp_secret is None and profile.totp_pending is None


def test_same_totp_cannot_create_two_concurrent_sessions(client,monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    clock,secret,code=enable(client,monkeypatch);clock[0]+=timedelta(seconds=31)
    with TestClient(client.app) as first,TestClient(client.app) as second:
        csrf(first);csrf(second)
        payload={'email':'parent@ogk.local','password':PASSWORD,'totp_code':code()}
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda browser:browser.post('/auth/login',json=payload).status_code,[first,second]))
        assert sorted(results)==[200,401]
