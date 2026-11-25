import json
import sqlite3
import urllib.error

from sqlalchemy import select, func
from server.app.models import UsageEvent, EventReceipt
from test_app import DEVICE_HEADERS
from test_agent import AgentConfig, OfflineQueue, TransparentAgent


def test_duplicate_and_conflict_and_timezone(client):
    payload={'idempotency_key':'delivery-00000001','event_type':'app_usage','subject':'code.exe','duration_sec':60,'occurred_at':'2026-11-11T07:00:00+07:00'}
    assert client.post('/api/agent/events',headers=DEVICE_HEADERS,json=payload).json()['duplicate'] is False
    assert client.post('/api/agent/events',headers=DEVICE_HEADERS,json=payload).json()['duplicate'] is True
    changed=dict(payload,duration_sec=120)
    assert client.post('/api/agent/events',headers=DEVICE_HEADERS,json=changed).status_code==409
    with client.app.state.SessionLocal() as db:
        receipt=db.scalar(select(EventReceipt).where(EventReceipt.idempotency_key==payload['idempotency_key']))
        event=db.get(UsageEvent,receipt.event_id)
        assert event.occurred_at.hour==0
        assert event.duration_sec==60
        assert db.scalar(select(func.count()).select_from(EventReceipt))==1


def test_missing_key_rejected(client):
    assert client.post('/api/agent/events',headers=DEVICE_HEADERS,json={'event_type':'app_usage','subject':'code.exe'}).status_code==422


def test_lost_ack_retries_same_event_after_restart(tmp_path,monkeypatch):
    config=AgentConfig(cache_path=tmp_path/'queue.db')
    agent=TransparentAgent(config,callback=lambda *_:None)
    received=[]
    def lost_ack(payload):
        received.append(dict(payload))
        raise urllib.error.URLError('response lost')
    monkeypatch.setattr(agent.client,'event',lost_ack)
    agent.send_event('app_usage','code.exe',15)
    assert agent.queue.count()==1
    agent.queue.connection.close()
    restarted=TransparentAgent(config,callback=lambda *_:None)
    def batch_ack(payloads):
        received.extend(dict(payload) for payload in payloads)
        return {'accepted_keys':[payload['idempotency_key'] for payload in payloads]}
    monkeypatch.setattr(restarted.client,'events_batch',batch_ack)
    restarted.flush_queue()
    assert received[0]==received[1]
    assert restarted.queue.count()==0


def test_legacy_queue_gets_stable_key(tmp_path):
    path=tmp_path/'legacy.db'
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE pending_events (id INTEGER PRIMARY KEY AUTOINCREMENT,payload TEXT NOT NULL,created_at TEXT NOT NULL)')
        db.execute('INSERT INTO pending_events(payload,created_at) VALUES (?,?)',(json.dumps({'event_type':'app_usage','subject':'code.exe'}),'2026-11-11'))
    queue=OfflineQueue(path)
    key=queue.items()[0][1]['idempotency_key']
    queue.connection.close()
    restarted=OfflineQueue(path)
    assert restarted.items()[0][1]['idempotency_key']==key
