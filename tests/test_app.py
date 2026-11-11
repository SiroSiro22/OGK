from __future__ import annotations


DEVICE_HEADERS = {
    "X-Device-ID": "demo-device-001",
    "X-Device-Token": "demo-device-token",
}


def test_health_and_views(client):
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert "Người Bạn Đồng Hành" in client.get("/").text
    assert "Con có tiếng nói" in client.get("/child-view/1").text


def test_policy_update_normalizes_and_safe_domain_wins(client):
    payload = {
        "daily_limit_minutes": 150,
        "warning_minutes": 10,
        "allowed_start": "07:00",
        "allowed_end": "21:30",
        "blocked_apps": [" Game.EXE ", "game.exe"],
        "blocked_domains": ["school.edu.vn", "games.example"],
        "safe_domains": ["school.edu.vn", "tongdai111.vn"],
    }
    response = client.put("/api/children/1/policy", json=payload)
    assert response.status_code == 200
    policy = response.json()
    assert policy["daily_limit_minutes"] == 150
    assert policy["blocked_apps"] == ["game.exe"]
    assert "school.edu.vn" not in policy["blocked_domains"]
    assert client.get("/api/audit").json()[0]["action"] == "update_policy"


def test_child_request_and_parent_decision_adds_time(client):
    created = client.post(
        "/api/children/1/requests",
        json={"kind": "extra_time", "requested_minutes": 20, "reason": "Hoàn thành bài tập nhóm"},
    )
    assert created.status_code == 201
    request_id = created.json()["id"]
    decision = client.post(
        f"/api/requests/{request_id}/decision",
        json={"decision": "approved", "response": "Đồng ý, con hoàn thành bài nhé."},
    )
    assert decision.status_code == 200
    assert decision.json()["status"] == "approved"
    policy = client.get("/api/children/1/policy").json()
    assert policy["extra_minutes_today"] == 20


def test_agent_auth_heartbeat_policy_and_event(client):
    assert client.get("/api/agent/policy").status_code == 422
    assert client.get(
        "/api/agent/policy",
        headers={"X-Device-ID": "demo-device-001", "X-Device-Token": "wrong"},
    ).status_code == 401

    heartbeat = client.post(
        "/api/agent/heartbeat",
        headers=DEVICE_HEADERS,
        json={"agent_version": "0.1.0", "status": "online"},
    )
    assert heartbeat.status_code == 200
    policy = client.get("/api/agent/policy", headers=DEVICE_HEADERS)
    assert policy.status_code == 200
    assert "remaining_minutes" in policy.json()

    event = client.post(
        "/api/agent/events",
        headers=DEVICE_HEADERS,
        json={"idempotency_key":"test-event-000001", "event_type": "app_usage", "subject": "code.exe", "duration_sec": 15},
    )
    assert event.status_code == 202


def test_invalid_request_is_rejected(client):
    response = client.post(
        "/api/children/1/requests",
        json={"kind": "extra_time", "requested_minutes": 1, "reason": "x"},
    )
    assert response.status_code == 422

