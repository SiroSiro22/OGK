import hashlib
import json
import sqlite3
import ssl
import sys
import threading
import urllib.error
from dataclasses import replace
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import pytest
from cryptography.exceptions import InvalidTag
from server.app.lab_tls import create_certificate
from server.app.auth import digest
from test_agent import AgentConfig,OfflineQueue
from ogk_agent.main import ApiClient
from ogk_agent.cache_crypto import CacheCipher,cache_key,dpapi
from test_app import DEVICE_HEADERS


def test_aes_random_nonce_aad_and_tamper():
    cipher=CacheCipher(b'x'*32)
    first=cipher.encode('secret','state:credential')
    assert first!=cipher.encode('secret','state:credential')
    assert cipher.decode(first,'state:credential')=='secret'
    with pytest.raises(InvalidTag):cipher.decode(first,'state:time')
    raw=first[:-4]+'AAAA'
    with pytest.raises((InvalidTag,ValueError)):cipher.decode(raw,'state:credential')


def test_cache_migration_and_authenticated_reads(tmp_path):
    path=tmp_path/'old.db'
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE pending_events(id INTEGER PRIMARY KEY AUTOINCREMENT,payload TEXT NOT NULL,created_at TEXT NOT NULL)')
        db.execute('INSERT INTO pending_events(payload,created_at) VALUES (?,?)',(json.dumps({'subject':'private-fixture.exe'}),'2026-11-25'))
    queue=OfflineQueue(path,key=b'k'*32)
    assert queue.items()[0][1]['subject']=='private-fixture.exe'
    queue.set_state('credential',{'device_token':'secret-token'})
    assert b'private-fixture.exe' not in path.read_bytes() and b'secret-token' not in path.read_bytes()
    queue.connection.execute("UPDATE agent_state SET value='{}' WHERE key='credential'");queue.connection.commit()
    with pytest.raises(ValueError):queue.get_state('credential')
    queue.connection.close()
    with pytest.raises(ValueError):OfflineQueue(path,key=b'k'*32)


@pytest.mark.skipif(sys.platform!='win32',reason='Current-user DPAPI needs Windows')
def test_real_dpapi_key_roundtrip(tmp_path,monkeypatch):
    monkeypatch.delenv('OGK_CACHE_KEY',raising=False)
    path=tmp_path/'cache.db';key=cache_key(path)
    wrapped=tmp_path/'cache.db.key.dpapi'
    assert len(key)==32 and key not in wrapped.read_bytes()
    assert cache_key(path)==key
    assert dpapi(wrapped.read_bytes(),False)==key


def test_tls_real_handshake_and_pin_before_credentials(tmp_path):
    certificate=create_certificate(tmp_path/'tls')
    received=[]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*_):pass
        def do_GET(self):
            received.append((self.path,self.headers.get('X-Device-Token'),self.connection.version()))
            self.send_response(302 if self.path=='/redirect' else 200)
            if self.path=='/redirect':self.send_header('Location','http://outside.example/steal')
            self.end_headers();self.wfile.write(b'{"ok":true}')
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);context.minimum_version=ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(certificate['certificate'],certificate['private_key'])
    server.socket=context.wrap_socket(server.socket,server_side=True)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    config=AgentConfig(server_url=f'https://127.0.0.1:{server.server_port}',tls_ca_file=certificate['certificate'],tls_pin=certificate['sha256'],device_token='test-credential')
    try:
        assert ApiClient(config)._request('GET','/ok')=={'ok':True}
        assert received==[('/ok','test-credential',received[0][2])]
        assert received[0][2] in ('TLSv1.2','TLSv1.3')
        with pytest.raises(ValueError):ApiClient(replace(config,tls_pin='0'*64))._request('GET','/pin-mismatch')
        assert len(received)==1
        with pytest.raises(urllib.error.URLError):ApiClient(replace(config,tls_ca_file=''))._request('GET','/untrusted')
        assert len(received)==1
        with pytest.raises(urllib.error.URLError):ApiClient(config)._request('GET','/redirect')
        assert len(received)==2 and received[-1][0]=='/redirect'
    finally:server.shutdown();server.server_close();thread.join(2)


def test_http_lan_and_missing_pin_refused():
    with pytest.raises(ValueError):ApiClient(AgentConfig(server_url='http://192.0.2.1:8000'))._request('GET','/health')
    with pytest.raises(ValueError):ApiClient(AgentConfig(server_url='https://127.0.0.1:1',tls_pin=''))._request('GET','/health')


def test_login_csrf_required_and_report_export(client):
    exported=client.get('/api/children/1/export')
    assert exported.status_code==200 and 'attachment' in exported.headers['content-disposition']
    assert 'device_token' not in exported.text and 'password_hash' not in exported.text
    client.cookies.clear();client.headers.pop('X-CSRF-Token',None)
    assert client.post('/auth/login',json={'email':'parent@ogk.local','password':'Lab-Only-Change-Me-123'}).status_code==403
    challenge=client.get('/auth/csrf')
    client.headers['X-CSRF-Token']=challenge.json()['csrf_token']
    assert client.post('/auth/login',json={'email':'parent@ogk.local','password':'Lab-Only-Change-Me-123'}).status_code==200
