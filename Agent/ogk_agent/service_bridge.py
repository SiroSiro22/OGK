"""Loopback IPC for the visible session UI; no server credentials cross this boundary."""
import hmac
import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer


class SessionBridge:
    def __init__(self,token,clock=time.monotonic):
        if len(token)<32:raise ValueError('IPC token must contain at least 32 characters')
        self.token=token;self.clock=clock;self.mutex=threading.RLock()
        self.last_seen=None;self.last_sequence=-1;self.sample=(False,None)
        self.message='Service chờ tray công khai.';self.policy={}
        self.pending=None;self.completed=threading.Event();self.lock_result=False

    def visible(self):
        with self.mutex:return self.last_seen is not None and 0<=self.clock()-self.last_seen<4

    def probe(self):
        with self.mutex:return self.sample if self.visible() else (False,None)

    def notify(self,message,policy=None):
        with self.mutex:
            self.message=message
            if policy:
                # Only display metadata; omit HMAC, policy key and credentials.
                self.policy={key:policy[key] for key in ('child_id','remaining_minutes','version') if key in policy}
            else:self.policy={}

    def exchange(self,payload):
        if not isinstance(payload,dict) or set(payload)-{'sequence','visible','active','subject','lock_ack'}:raise ValueError('Unexpected IPC data')
        if type(payload.get('sequence')) is not int or type(payload.get('visible')) is not bool or type(payload.get('active')) is not bool:raise ValueError('Invalid session state')
        subject=payload.get('subject')
        if subject is not None and (not isinstance(subject,str) or not 1<=len(subject)<=128 or any(character in subject for character in ('/','\\',':','\n','\r'))):raise ValueError('Only an executable name is allowed')
        with self.mutex:
            if payload['sequence']<=self.last_sequence:raise ValueError('Replayed IPC sequence')
            self.last_sequence=payload['sequence']
            self.last_seen=self.clock() if payload['visible'] else None
            self.sample=(True,subject) if payload['visible'] and payload['active'] else (False,None)
            ack=payload.get('lock_ack')
            if ack is not None:
                if not isinstance(ack,dict) or set(ack)!={'id','ok'} or type(ack['ok']) is not bool:raise ValueError('Invalid lock ACK')
                if self.pending and ack['id']==self.pending['id']:
                    self.lock_result=ack['ok'];self.pending=None;self.completed.set()
            return {'message':self.message,'policy':dict(self.policy),'action':dict(self.pending) if self.pending and self.visible() else None}

    def lock_session(self):
        with self.mutex:
            if not self.visible():return False
            self.lock_result=False;self.completed.clear()
            self.pending={'id':secrets.token_hex(16),'kind':'lock','expires_mono':self.clock()+1.5}
        self.completed.wait(1.5)
        with self.mutex:
            result=self.completed.is_set() and self.lock_result and self.visible()
            self.pending=None
            return result


def ipc_server(bridge,port):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*_):pass
        def do_POST(self):
            self.connection.settimeout(2)
            if self.path!='/session' or self.headers.get('Origin') or not hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+bridge.token):
                self.send_error(403);return
            try:
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<=2048 or self.headers.get('Transfer-Encoding'):raise ValueError('Invalid body length')
                result=bridge.exchange(json.loads(self.rfile.read(length)))
            except (ValueError,TypeError,OSError):self.send_error(400);return
            encoded=json.dumps(result,ensure_ascii=False).encode()
            self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(encoded)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(encoded)
    return ThreadingHTTPServer(('127.0.0.1',port),Handler)
