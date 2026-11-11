from datetime import timedelta
from sqlalchemy import select
from server.app.models import PairingCode,utc_now
from server.app.auth import digest
from test_app import DEVICE_HEADERS


def test_pair_once_rotates_token_and_revocation(client):
    result=client.post('/api/devices/demo-device-001/pair-code')
    assert result.status_code==200
    code=result.json()['code'];assert len(code)==8
    enrolled=client.post('/api/agent/enroll',json={'code':code})
    assert enrolled.status_code==200
    assert client.post('/api/agent/enroll',json={'code':code}).status_code==401
    assert client.get('/api/agent/policy',headers=DEVICE_HEADERS).status_code==401
    headers={'X-Device-ID':enrolled.json()['device_id'],'X-Device-Token':enrolled.json()['device_token']}
    assert client.get('/api/agent/policy',headers=headers).status_code==200
    assert client.post('/api/devices/demo-device-001/revoke').status_code==200
    assert client.get('/api/agent/policy',headers=headers).status_code==401


def test_pair_expiry(client):
    code=client.post('/api/devices/demo-device-001/pair-code').json()['code']
    with client.app.state.SessionLocal() as db:
        db.scalar(select(PairingCode)).expires_at=utc_now()-timedelta(seconds=1);db.commit()
    assert client.post('/api/agent/enroll',json={'code':code}).status_code==401


def test_shared_report_and_child_ownership(client):
    parent=client.get('/api/children/1/report').json()
    assert len(parent['days'])==7 and len(parent['top_apps'])<=10
    assert client.post('/auth/login',json={'role':'child','child_id':1,'password':'246810'}).status_code==200
    assert client.get('/api/children/1/report').json()==parent
    assert client.get('/api/children/2/report').status_code==403
    assert client.post('/api/devices/demo-device-001/pair-code').status_code==403


def test_system_fonts(client):
    css=client.get('/static/style.css').text
    assert '"Segoe UI", "Noto Sans", Arial' in css
    assert 'Georgia' not in css and '@import' not in css
