"""RFC 6238 TOTP with encrypted secrets, bounded drift and transactional replay checks."""
import base64
import hashlib
import hmac
import secrets
import struct
from datetime import timedelta,timezone
from urllib.parse import quote,urlencode
from fastapi import Request,HTTPException
from pydantic import BaseModel,ConfigDict,Field
from sqlalchemy import delete
from .models import ParentProfile,LoginAccount,LoginAttempt,WebSession,utc_now
from .audit import change


def otp_at(secret,timestamp,digits=6):
    counter=int(timestamp)//30
    key=base64.b32decode(secret+'='*((8-len(secret)%8)%8),casefold=True)
    value=hmac.new(key,struct.pack('>Q',counter),hashlib.sha1).digest()
    offset=value[-1]&15
    number=struct.unpack('>I',value[offset:offset+4])[0]&0x7fffffff
    return str(number%(10**digits)).zfill(digits)


def matching_counter(secret,code,now,last=-1):
    if not isinstance(code,str) or len(code)!=6 or not code.isascii() or not code.isdigit():return None
    timestamp=now.replace(tzinfo=timezone.utc).timestamp();counter=int(timestamp)//30
    for candidate in (counter+1,counter,counter-1):
        if candidate>last and candidate>=0 and hmac.compare_digest(otp_at(secret,candidate*30),code):return candidate
    return None


def login_totp(profile,code,now):
    if not profile or not profile.totp_secret:return True
    counter=matching_counter(profile.totp_secret,code,now,profile.totp_last_counter)
    if counter is None:return False
    profile.totp_last_counter=counter;return True


class PasswordInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    current_password:str=Field(min_length=1,max_length=128)


class ConfirmInput(PasswordInput):
    code:str=Field(pattern=r'^[0-9]{6}$')


def install_totp(app):
    factory=app.state.SessionLocal

    def own(request,db):
        if request.state.role!='parent':raise HTTPException(403,'Chỉ phụ huynh quản lý xác thực hai bước')
        return db.get(ParentProfile,request.state.identity)

    def check(request,db,payload,otp=False):
        from .auth import digest,verify
        row=own(request,db);now=utc_now();key=digest('totp-settings:'+request.state.identity)
        attempt=db.get(LoginAttempt,key)
        if attempt and attempt.locked_until and attempt.locked_until>now:raise HTTPException(429,'Tạm khóa thao tác xác thực 15 phút')
        valid=verify(payload.current_password,db.get(LoginAccount,row.identity).password_hash)
        if valid and otp:valid=bool(row.totp_secret and login_totp(row,payload.code,now))
        if not valid:
            if not attempt:attempt=LoginAttempt(key=key,failures=0,started_at=now);db.add(attempt)
            if now-attempt.started_at>=timedelta(minutes=15):attempt.failures=0;attempt.started_at=now
            attempt.failures+=1
            if attempt.failures>=5:attempt.locked_until=now+timedelta(minutes=15)
            db.commit();raise HTTPException(401,'Mật khẩu hoặc mã xác thực không đúng/đã dùng')
        return row

    def invalidate_other_sessions(request,db):
        from .auth import digest
        db.execute(delete(WebSession).where(WebSession.identity==request.state.identity,WebSession.token_hash!=digest(request.cookies.get('ogk_session',''))))

    @app.get('/auth/totp')
    def status(request:Request):
        with factory() as db:
            row=own(request,db)
            return {'enabled':bool(row.totp_secret),'pending':bool(row.totp_pending and row.totp_pending_until and row.totp_pending_until>utc_now())}

    @app.post('/auth/totp/setup')
    def setup(payload:PasswordInput,request:Request):
        from .request_workflow import begin_write
        with factory() as db:
            begin_write(db);row=check(request,db,payload)
            if row.totp_secret:raise HTTPException(409,'Hai bước đang bật. Cần tắt bằng mã hiện tại trước khi thiết lập lại.')
            secret=base64.b32encode(secrets.token_bytes(20)).decode().rstrip('=')
            row.totp_pending=secret;row.totp_pending_until=utc_now()+timedelta(minutes=10)
            change(db,actor=row.identity,owner=row.identity,action='totp_setup_started',entity='account',entity_id=row.identity,old={},new={'pending':True,'expires_in_seconds':600})
            db.commit()
            uri='otpauth://totp/'+quote('OGK:'+row.identity,safe='')+'?'+urlencode({'secret':secret,'issuer':'OGK','algorithm':'SHA1','digits':6,'period':30})
            return {'secret':secret,'provisioning_uri':uri,'expires_in_seconds':600}

    @app.post('/auth/totp/confirm')
    def confirm(payload:ConfirmInput,request:Request):
        from .request_workflow import begin_write
        with factory() as db:
            begin_write(db);row=check(request,db,payload)
            if not row.totp_pending or not row.totp_pending_until or row.totp_pending_until<=utc_now():raise HTTPException(409,'Thiết lập đã hết hạn. Tạo khóa mới rồi thử lại.')
            counter=matching_counter(row.totp_pending,payload.code,utc_now())
            if counter is None:
                # Invalid confirmations share the sensitive-action throttle.
                from .auth import digest
                key=digest('totp-settings:'+row.identity)
                attempt=db.get(LoginAttempt,key)
                if not attempt:attempt=LoginAttempt(key=key,failures=0,started_at=utc_now());db.add(attempt)
                if utc_now()-attempt.started_at>=timedelta(minutes=15):attempt.failures=0;attempt.started_at=utc_now()
                attempt.failures+=1
                if attempt.failures>=5:attempt.locked_until=utc_now()+timedelta(minutes=15)
                db.commit();raise HTTPException(401,'Mã xác thực không đúng')
            row.totp_secret=row.totp_pending;row.totp_pending=None;row.totp_pending_until=None;row.totp_last_counter=counter
            account=db.get(LoginAccount,row.identity);account.credential_revision+=1
            invalidate_other_sessions(request,db)
            change(db,actor=row.identity,owner=row.identity,action='totp_enabled',entity='account',entity_id=row.identity,old={'enabled':False},new={'enabled':True,'credential_revision':account.credential_revision,'other_sessions_revoked':True})
            db.commit();return {'enabled':True}

    @app.post('/auth/totp/disable')
    def disable(payload:ConfirmInput,request:Request):
        from .request_workflow import begin_write
        with factory() as db:
            begin_write(db);row=check(request,db,payload,otp=True)
            row.totp_secret=None;row.totp_pending=None;row.totp_pending_until=None;row.totp_last_counter=-1
            account=db.get(LoginAccount,row.identity);account.credential_revision+=1
            invalidate_other_sessions(request,db)
            change(db,actor=row.identity,owner=row.identity,action='totp_disabled',entity='account',entity_id=row.identity,old={'enabled':True},new={'enabled':False,'credential_revision':account.credential_revision,'other_sessions_revoked':True})
            db.commit();return {'enabled':False}
