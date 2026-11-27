import json
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, func

from server.app.models import Device, Policy, UsageEvent, AuditLog, utc_now
from test_family import add_child
from test_registration import register, login, csrf


def test_exact_seconds_and_no_usage_from_page_views(client):
    second = add_child(client)
    with client.app.state.SessionLocal() as db:
        device = db.scalar(select(Device).where(Device.child_id == second['id']))
        device.online = True; device.activity = 'active'; device.last_seen_at = utc_now()
        policy = db.scalar(select(Policy).where(Policy.child_id == second['id']))
        policy.daily_limit_minutes = 10; policy.weekend_limit_minutes = 10
        policy.weekly_slots_json = json.dumps([[True] * 48 for _ in range(7)])
        db.add(UsageEvent(child_id=second['id'], device_id=device.id, event_type='app_usage', subject='scratch.exe', duration_sec=61))
        db.commit()
        before = db.scalar(select(func.count()).select_from(UsageEvent))
        audit_before = db.scalar(select(func.count()).select_from(AuditLog))
    for _ in range(3):
        response = client.get(f"/api/children/{second['id']}/time-status")
        assert response.status_code == 200
        data = response.json()
        assert data['used_seconds'] == 61 and data['remaining_seconds'] == 539
        assert data['active_devices'] == 1 and data['online'] is True
        assert data['allowed_now'] is True and 0 < data['estimate_valid_seconds'] <= 15
        assert response.headers['cache-control'] == 'no-store'
        assert set(data).isdisjoint({'token', 'subject', 'email', 'ipc_token'})
    assert client.get('/api/children/1/time-status').json()['used_seconds'] != 61
    with client.app.state.SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(UsageEvent)) == before
        assert db.scalar(select(func.count()).select_from(AuditLog)) == audit_before


@pytest.mark.parametrize('activity,online,age,expected', [
    ('idle', True, 0, 0), ('active', False, 0, 0),
    ('active', True, 121, 0), ('active', True, 0, 1),
])
def test_counter_only_estimates_fresh_active_devices(client, activity, online, age, expected):
    with client.app.state.SessionLocal() as db:
        device = db.scalar(select(Device).where(Device.child_id == 1))
        device.activity = activity; device.online = online
        device.last_seen_at = utc_now() - timedelta(seconds=age); db.commit()
    data = client.get('/api/children/1/time-status').json()
    assert data['active_devices'] == expected


def test_schedule_boundary_and_quota_exhaustion(client, monkeypatch):
    # Sunday 23:59:59.5 in UTC+7: interpolation cannot cross the quota reset.
    now = datetime(2026, 11, 29, 16, 59, 59, 500000)
    monkeypatch.setattr('server.app.time_status.utc_now', lambda: now)
    monkeypatch.setattr('server.app.main.utc_now', lambda: now)
    with client.app.state.SessionLocal() as db:
        policy = db.scalar(select(Policy).where(Policy.child_id == 1))
        policy.weekend_limit_minutes = 3
        policy.weekly_slots_json = json.dumps([[False] * 48 for _ in range(7)])
        device = db.scalar(select(Device).where(Device.child_id == 1))
        db.add(UsageEvent(child_id=1, device_id=device.id, event_type='app_usage', subject='scratch.exe', duration_sec=181, occurred_at=now))
        db.commit()
    data = client.get('/api/children/1/time-status').json()
    assert data['remaining_seconds'] == 0 and data['allowed_now'] is False
    assert data['estimate_valid_seconds'] == .5


def test_countdown_access_matches_child_and_household(client):
    second = add_child(client)
    with TestClient(client.app) as other:
        assert other.get('/api/children/1/time-status').status_code == 401
        register(other); login(other, 'alice@example.com')
        assert other.get('/api/children/1/time-status').status_code == 404
        csrf(other)
        assert other.post('/auth/login', json={'role':'child', 'child_id':second['id'], 'password':'123456'}).status_code == 200
        assert other.get(f"/api/children/{second['id']}/time-status").status_code == 200
        assert other.get('/api/children/1/time-status').status_code == 403
        assert other.post(f"/api/children/{second['id']}/time-status").status_code == 403
    assert 'data-countdown-child="1"' in client.get('/child-view/1').text
    assert 'id="back-to-top"' in client.get('/').text
