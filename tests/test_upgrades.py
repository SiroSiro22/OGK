"""Regression and feature tests for v0.2.0 bug fixes and upgrades."""
from datetime import datetime
from fastapi.testclient import TestClient
from sqlalchemy import select

from server.app.models import Device, UsageEvent, utc_now


DEVICE_HEADERS = {
    "X-Device-ID": "demo-device-001",
    "X-Device-Token": "demo-device-token",
}


def _login(app, payload):
    c = TestClient(app)
    c.headers["X-CSRF-Token"] = c.get("/auth/csrf").json()["csrf_token"]
    response = c.post("/auth/login", json=payload)
    assert response.status_code == 200
    from server.app.auth import digest

    c.headers["X-CSRF-Token"] = digest("csrf:" + c.cookies.get("ogk_session"))
    return c


def test_agent_policy_exact_72h_validity_window(client):
    for _ in range(10):
        policy = client.get("/api/agent/policy", headers=DEVICE_HEADERS).json()
        issued = datetime.fromisoformat(policy["issued_at"].replace("Z", "+00:00")).timestamp()
        expires = datetime.fromisoformat(policy["valid_until"].replace("Z", "+00:00")).timestamp()
        assert expires - issued == 259200.0


def test_seed_demo_stays_within_seven_vn_days(client):
    report = client.get("/api/children/1/report?period_days=7").json()
    assert report["total_seconds"] == sum([42, 55, 36, 61, 48, 70, 32]) * 60
    assert len(report["days"]) == 7


def test_report_csv_export_bom_rbac_and_formula_guard(client):
    with client.app.state.SessionLocal() as db:
        device = db.scalar(select(Device).where(Device.child_id == 1))
        db.add(
            UsageEvent(
                child_id=1,
                device_id=device.id,
                event_type="app_usage",
                subject="=cmd|'/c calc'!A0",
                duration_sec=180,
                occurred_at=utc_now(),
            )
        )
        db.commit()

    # Parent can export CSV with UTF-8 BOM and formula neutralization
    resp = client.get("/api/children/1/report.csv?period_days=7")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/csv")
    assert "ogk-report-1-7days.csv" in resp.headers["content-disposition"]
    assert resp.headers["cache-control"] == "no-store"
    assert resp.content.startswith(b"\xef\xbb\xbf")
    text = resp.content.decode("utf-8-sig")
    assert "\"'=cmd|'/c calc'!A0\"" in text or "'=cmd|'/c calc'!A0" in text
    assert ",=cmd|" not in text

    # Invalid period rejected
    assert client.get("/api/children/1/report.csv?period_days=99").status_code == 422

    # Child can export own CSV (NT5 transparency), cannot export another child's
    with _login(client.app, {"role": "child", "child_id": 1, "password": "246810"}) as child_client:
        child_resp = child_client.get("/api/children/1/report.csv?period_days=1")
        assert child_resp.status_code == 200
        assert child_resp.content.startswith(b"\xef\xbb\xbf")
        assert child_client.get("/api/children/2/report.csv?period_days=1").status_code == 403

    # Admin cannot access child reports
    with _login(client.app, {"role": "admin", "email": "admin@ogk.local", "password": "System-Admin-Lab-123"}) as admin_client:
        assert admin_client.get("/api/children/1/report.csv?period_days=7").status_code == 403


def test_dashboard_and_child_view_upgrade_controls_and_vn_localization(client):
    dash = client.get("/").text
    assert 'data-age-preset="6-9"' in dash
    assert 'data-age-preset="10-12"' in dash
    assert 'data-age-preset="13-17"' in dash
    assert 'data-schedule-preset="weekdays"' in dash
    assert 'id="schedule-hours-summary"' in dash
    assert 'id="pair-command-box"' in dash
    assert 'id="report-download-csv"' in dash
    assert "data-audit-filter" in dash
    assert "Thời điểm (UTC+7)" in dash
    assert "Dùng ứng dụng" in dash
    assert "data-app-shell" in dash
    assert 'id="theme-toggle"' in dash
    assert 'data-policy-tab="web"' in dash
    assert "schedule-heatmap-table" in dash
    assert "data-category-visuals" in dash

    child_html = client.get("/child-view/1").text
    assert 'data-quick-minutes="15"' in child_html
    assert 'data-quick-minutes="30"' in child_html
    assert 'data-quick-minutes="45"' in child_html
    assert "Giáo dục &amp; học liệu" in child_html
    assert "Không phù hợp lứa tuổi" in child_html
    assert "giờ Việt Nam" in child_html
    assert "UTC ·" not in child_html
    assert "data-svg-ring" in child_html
    assert "/static/pets/cat_mascot.png" in child_html
    assert "/static/pets/rabbit_mascot.png" in child_html
    assert "/static/pets/panda_mascot.png" in child_html

    login_html = client.get("/login").text
    assert 'data-login-role-tab="parent"' in login_html
    assert 'data-login-role-tab="child"' in login_html
    assert "/static/pets/cat_mascot.png" in login_html
    assert "/static/pets/dog_mascot.png" in login_html

    for asset in ("cat_mascot.png", "dog_mascot.png", "rabbit_mascot.png", "panda_mascot.png", "cat.png", "dog.png", "rabbit.png", "panda.png", "bear.png", "fox.png", "robot.png", "astronaut.png"):
        r = client.get(f"/static/pets/{asset}")
        assert r.status_code == 200 and r.content.startswith(b"\x89PNG")

    account_html = client.get("/account").text
    assert 'id="totp-copy-secret"' in account_html
