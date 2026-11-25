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


def test_throttle_and_origin(client):
    client.cookies.clear()
    client.headers['X-CSRF-Token']=client.get('/auth/csrf').json()['csrf_token']
    for _ in range(5):
        assert client.post('/auth/login',json={'email':'parent@ogk.local','password':'wrong'}).status_code==401
    assert client.post('/auth/login',json={'email':'parent@ogk.local','password':'Lab-Only-Change-Me-123'}).status_code==429
    assert client.post('/auth/login',headers={'Origin':'https://other.example'},json={}).status_code==403
