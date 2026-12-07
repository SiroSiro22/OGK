from server.app.auth import digest


def test_session_csrf_and_password_change(client):
    client.headers.pop('X-CSRF-Token')
    assert client.post('/auth/logout').status_code == 403
    client.headers['X-CSRF-Token']=digest('csrf:'+client.cookies.get('ogk_session'))
    assert client.post('/auth/change-password',json={'current_password':'Lab-Only-Change-Me-123','new_password':'New-password-123'}).status_code==200
    assert client.get('/api/children').status_code==401
    client.headers['X-CSRF-Token']=client.get('/auth/csrf').json()['csrf_token']
    assert client.post('/auth/login',json={'email':'parent@ogk.local','password':'New-password-123'}).status_code==200


def test_child_role_and_logout(client):
    response=client.post('/auth/login',json={'role':'child','child_id':1,'password':'246810'})
    assert response.status_code==200
    assert client.get('/child-view/1').status_code==200
    assert client.get('/api/children').status_code==403
    assert client.get('/child-view/2').status_code==403
    client.headers['X-CSRF-Token']=digest('csrf:'+client.cookies.get('ogk_session'))
    assert client.post('/auth/logout').status_code==200
    assert client.get('/',follow_redirects=False).status_code==303


def test_login_lockout_after_five_failures_and_origin(client, monkeypatch):
    from datetime import timedelta
    from server.app.models import utc_now

    clock = [utc_now()]
    monkeypatch.setattr("server.app.auth.utc_now", lambda: clock[0])
    client.cookies.clear()
    client.headers["X-CSRF-Token"] = client.get("/auth/csrf").json()["csrf_token"]
    for _ in range(5):
        assert client.post("/auth/login", json={"email": "parent@ogk.local", "password": "wrong"}).status_code == 401
    # 6th attempt is locked for 15 minutes even with the correct password
    locked = client.post("/auth/login", json={"email": "parent@ogk.local", "password": "Lab-Only-Change-Me-123"})
    assert locked.status_code == 429
    assert int(locked.headers["Retry-After"]) >= 1
    # Cross-origin login request is still refused
    assert client.post("/auth/login", headers={"Origin": "https://other.example"}, json={}).status_code == 403
    # After 15 minutes, lockout expires and valid login succeeds and resets counters
    clock[0] += timedelta(minutes=15, seconds=1)
    assert client.post("/auth/login", json={"email": "parent@ogk.local", "password": "Lab-Only-Change-Me-123"}).status_code == 200


def test_account_and_ip_lock_records_block_login_and_notice_shown(client):
    from datetime import timedelta
    from server.app.models import LoginAttempt, utc_now

    with client.app.state.SessionLocal() as db:
        for value in ("account:parent@ogk.local", "ip:testclient"):
            db.add(LoginAttempt(key=digest(value), failures=5, started_at=utc_now(), locked_until=utc_now() + timedelta(minutes=15)))
        db.commit()
    client.cookies.clear()
    client.headers["X-CSRF-Token"] = client.get("/auth/csrf").json()["csrf_token"]
    response = client.post("/auth/login", json={"email": "parent@ogk.local", "password": "Lab-Only-Change-Me-123"})
    assert response.status_code == 429
    assert "Sau 5 lần nhập sai" in client.get("/login").text
