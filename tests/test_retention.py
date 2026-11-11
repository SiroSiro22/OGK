from datetime import timedelta
from sqlalchemy import select
from server.app.models import UsageEvent, EventReceipt, utc_now
from server.app.retention import purge_expired
from test_app import DEVICE_HEADERS


def test_retention_removes_old_event_and_receipt_keeps_boundary(client):
    now=utc_now()
    for key,days in [('old-event-00000001',91),('boundary-event-001',90)]:
        payload={'idempotency_key':key,'event_type':'app_usage','subject':'code.exe','duration_sec':10,'occurred_at':(now-timedelta(days=days)).isoformat()}
        assert client.post('/api/agent/events',headers=DEVICE_HEADERS,json=payload).status_code==202
    with client.app.state.SessionLocal() as db:
        counts=purge_expired(db,now)
        assert counts['events']==1
        assert db.get(EventReceipt,('demo-device-001','old-event-00000001')) is None
        receipt=db.get(EventReceipt,('demo-device-001','boundary-event-001'))
        assert db.get(UsageEvent,receipt.event_id) is not None
