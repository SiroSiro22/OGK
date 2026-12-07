"""Session authentication for parent households, children and lab operations."""
import hashlib
import hmac
import os
import re
import secrets
from datetime import timedelta

from fastapi import Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import delete, select

from .models import Child, LoginAccount, LoginAttempt, WebSession, ParentProfile, utc_now


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def password_hash(value):
    salt = secrets.token_bytes(16)
    result = hashlib.scrypt(value.encode(), salt=salt, n=16384, r=8, p=1)
    return salt.hex() + ":" + result.hex()


def verify(value, stored):
    try:
        salt, result = stored.split(":")
        actual = hashlib.scrypt(value.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1)
        return hmac.compare_digest(actual.hex(), result)
    except (ValueError, TypeError):
        return False


def install_auth(app, templates):
    factory = app.state.SessionLocal
    unknown_account_hash=password_hash(secrets.token_urlsafe(32))
    with factory() as db:
        if not db.get(LoginAccount, "parent@ogk.local"):
            password=os.getenv('OGK_ADMIN_PASSWORD','Lab-Only-Change-Me-123')
            if len(password)<10:raise RuntimeError('Parent password must have at least 10 characters')
            db.add(LoginAccount(identity='parent@ogk.local',password_hash=password_hash(password)))
        if not db.get(LoginAccount,'admin@ogk.local'):
            password=os.getenv('OGK_SYSTEM_ADMIN_PASSWORD','System-Admin-Lab-123')
            if len(password)<10:raise RuntimeError('System admin password must have at least 10 characters')
            db.add(LoginAccount(identity='admin@ogk.local',password_hash=password_hash(password)))
        db.flush()
        if not db.get(ParentProfile,'parent@ogk.local'):
            db.add(ParentProfile(identity='parent@ogk.local',full_name='Phụ huynh demo',relationship='guardian'))
        for child in db.scalars(select(Child)):
            identity = f"child:{child.id}"
            if not db.get(LoginAccount, identity):
                db.add(LoginAccount(identity=identity, password_hash=password_hash(os.getenv("OGK_CHILD_PIN", "246810"))))
        db.commit()
        if os.getenv('OGK_REQUIRE_ENROLLED_DEVICES','0')=='1':
            parent=db.get(LoginAccount,'parent@ogk.local')
            if verify('Lab-Only-Change-Me-123',parent.password_hash):raise RuntimeError('Change the default parent password on loopback before enabling LAN.')
            if verify('System-Admin-Lab-123',db.get(LoginAccount,'admin@ogk.local').password_hash):raise RuntimeError('Change the default admin password on loopback before enabling LAN.')

    @app.middleware("http")
    async def authenticate(request, call_next):
        path = request.url.path
        raw = request.cookies.get("ogk_session", "")
        request.state.csrf = digest("csrf:" + raw)
        request.state.role = None
        request.state.child_id = None
        request.state.identity='';request.state.parent_identity='';request.state.display_name=''
        public = path in ("/login", "/register", "/forgot-password", "/privacy", "/auth/login", "/auth/register", "/auth/recover", "/auth/csrf", "/health") or path.startswith("/static/") or path.startswith("/api/agent/")
        pretoken=request.cookies.get('ogk_login_csrf','')
        issue_pre=path in ('/login','/register','/forgot-password','/auth/csrf') and not pretoken
        if issue_pre: pretoken=secrets.token_urlsafe(32)
        request.state.login_csrf=digest('login:'+pretoken) if pretoken else ''
        with factory() as db:
            session = db.get(WebSession, digest(raw)) if raw else None
            if session and session.expires_at <= utc_now():
                db.delete(session); db.commit(); session = None
            if session:
                request.state.role = session.role
                request.state.child_id = session.child_id
                request.state.identity=session.identity or ('child:'+str(session.child_id) if session.role=='child' else ('admin@ogk.local' if session.role=='admin' else 'parent@ogk.local'))
                if session.role=='parent':
                    request.state.parent_identity=request.state.identity
                    profile=db.get(ParentProfile,request.state.identity)
                    request.state.display_name=profile.full_name if profile else 'Phụ huynh'
                elif session.role=='child':
                    child=db.get(Child,session.child_id)
                    request.state.parent_identity=child.parent_identity if child else ''
                request.state.login_csrf=request.state.csrf
            elif path in ('/login','/register','/forgot-password','/auth/csrf'):
                request.state.csrf=request.state.login_csrf
            if not public:
                if session is None:
                    if path.startswith("/api/") or path.startswith("/auth/"):
                        return JSONResponse({"detail":"Cần đăng nhập"}, status_code=401)
                    return RedirectResponse("/login", status_code=303)
                if session.role == "child":
                    match = re.fullmatch(r"/child-view/(\d+)|/api/children/(\d+)/(requests|report|report\.csv|time-status|tasks|audit|budgets)", path)
                    allowed = bool(match and int(match.group(1) or match.group(2)) == session.child_id)
                    if match and match.group(3) in ('report','report.csv','time-status','audit','budgets') and request.method!='GET': allowed=False
                    task_match=re.fullmatch(r'/api/children/(\d+)/tasks/(\d+)',path)
                    if task_match and int(task_match.group(1))==session.child_id and request.method=='POST':allowed=True
                    if path != "/auth/logout" and not allowed:
                        return JSONResponse({"detail":"Không có quyền truy cập"}, status_code=403)
                if session.role=='admin' and path not in ('/admin','/auth/logout','/auth/change-password'):
                    return JSONResponse({'detail':'Admin chỉ có quyền xem tình trạng vận hành'},status_code=403)
                if request.method not in ("GET", "HEAD", "OPTIONS") and not hmac.compare_digest(request.headers.get("X-CSRF-Token", ""), request.state.csrf):
                    return JSONResponse({"detail":"Hãy tải lại trang và thử lại"}, status_code=403)
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("origin")
            if origin and origin != str(request.base_url).rstrip("/"):
                return JSONResponse({"detail":"Cross-origin request refused"}, status_code=403)
        from .audit_context import identity,household
        actor=identity.set(request.state.identity);owner=household.set(request.state.parent_identity)
        try:response = await call_next(request)
        finally:identity.reset(actor);household.reset(owner)
        if issue_pre:
            response.set_cookie('ogk_login_csrf',pretoken,httponly=True,samesite='strict',secure=request.url.scheme=='https',max_age=1200,path='/')
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/login")
    def login_page(request: Request):
        return templates.TemplateResponse(request=request, name="login.html", context={'auth_page':True})

    @app.get('/auth/csrf')
    def login_csrf(request:Request):
        return {'csrf_token':request.state.login_csrf}

    @app.post("/auth/login")
    async def login(request: Request):
        if not request.state.login_csrf or not hmac.compare_digest(request.headers.get('X-CSRF-Token',''),request.state.login_csrf):
            return JSONResponse({'detail':'Hãy mở lại trang đăng nhập để xác nhận phiên.'},status_code=403)
        try: data = await request.json()
        except ValueError: return JSONResponse({'detail':'JSON không hợp lệ'},status_code=422)
        if not isinstance(data, dict):
            return JSONResponse({"detail":"Dữ liệu không hợp lệ"}, status_code=422)
        role=str(data.get('role','parent'))
        if role not in ('parent','child','admin'):return JSONResponse({'detail':'Vai trò không hợp lệ'},status_code=422)
        child = role == "child"
        identity = "child:" + str(data.get("child_id", "1")) if child else str(data.get("email", "")).strip().lower()
        if not child:
            from .registration import normalize_email
            try:identity=normalize_email(identity)
            except ValueError:pass  # Invalid/unknown identities share the normal failure path.
        password = str(data.get("password", ""))
        if len(identity) > 254 or len(password) > 128:
            return JSONResponse({"detail":"Dữ liệu quá dài"}, status_code=422)
        now = utc_now()
        client_host = request.client.host if request.client else "unknown"
        lock_keys = (digest("account:" + identity), digest("ip:" + client_host))
        with factory() as db:
            from .request_workflow import begin_write
            begin_write(db)
            attempts = [db.get(LoginAttempt, key) for key in lock_keys]
            active_locks = [a.locked_until for a in attempts if a and a.locked_until and a.locked_until > now]
            if active_locks:
                retry_after = max(1, int((max(active_locks) - now).total_seconds()))
                return JSONResponse(
                    {"detail": "Tài khoản hoặc thiết bị tạm khóa đăng nhập 15 phút sau 5 lần nhập sai. Vui lòng thử lại sau."},
                    status_code=429,
                    headers={"Retry-After": str(retry_after)},
                )
            account = db.get(LoginAccount, identity)
            role_valid=(role=='admin' and identity=='admin@ogk.local') or (role=='parent' and db.get(ParentProfile,identity) is not None and identity!='admin@ogk.local') or child
            credential_valid=verify(password,account.password_hash if account else unknown_account_hash)
            if credential_valid and role=='parent':
                from .totp import login_totp
                credential_valid=login_totp(db.get(ParentProfile,identity),str(data.get('totp_code','')),now)
            if not role_valid or not account or not credential_valid:
                for key, attempt in zip(lock_keys, attempts):
                    if attempt is None:
                        attempt = LoginAttempt(key=key, failures=0, started_at=now)
                        db.add(attempt)
                    if now - attempt.started_at >= timedelta(minutes=15) or (attempt.locked_until and attempt.locked_until <= now):
                        attempt.failures = 0
                        attempt.started_at = now
                        attempt.locked_until = None
                    attempt.failures += 1
                    if attempt.failures >= 5:
                        attempt.locked_until = now + timedelta(minutes=15)
                db.commit()
                return JSONResponse({"detail":"Thông tin đăng nhập không đúng"}, status_code=401)
            for attempt in attempts:
                if attempt is not None:
                    db.delete(attempt)
            raw = secrets.token_urlsafe(32)
            db.execute(delete(WebSession).where(WebSession.expires_at <= now))
            previous = request.cookies.get("ogk_session")
            if previous: db.execute(delete(WebSession).where(WebSession.token_hash == digest(previous)))
            db.add(WebSession(token_hash=digest(raw), role=role, identity=identity,child_id=int(identity.split(":")[1]) if child else None, expires_at=now+timedelta(hours=12)))
            db.commit()
        response=JSONResponse({'redirect':f"/child-view/{identity.split(':')[1]}" if child else ('/admin' if role=='admin' else '/')})
        response.set_cookie("ogk_session", raw, httponly=True, samesite="lax", secure=request.url.scheme=="https", max_age=43200)
        return response

    @app.post("/auth/logout")
    def logout(request: Request):
        with factory() as db:
            db.execute(delete(WebSession).where(WebSession.token_hash==digest(request.cookies.get("ogk_session", ""))))
            db.commit()
        response=JSONResponse({"redirect":"/login"}); response.delete_cookie("ogk_session")
        return response

    @app.post("/auth/change-password")
    async def change_password(request: Request):
        try: data=await request.json()
        except ValueError: return JSONResponse({'detail':'JSON không hợp lệ'},status_code=422)
        if not isinstance(data,dict): return JSONResponse({'detail':'Dữ liệu không hợp lệ'},status_code=422)
        password=str(data.get("new_password", ""))
        if not 10 <= len(password) <= 128 or not password.strip() or len(str(data.get('current_password','')))>128:
            return JSONResponse({"detail":"Mật khẩu mới cần 10–128 ký tự"}, status_code=422)
        with factory() as db:
            from .request_workflow import begin_write
            begin_write(db)
            account=db.get(LoginAccount,request.state.identity)
            now=utc_now();key=digest('password-change:'+request.state.identity)
            attempt=db.get(LoginAttempt,key)
            if attempt and attempt.locked_until and attempt.locked_until>now:
                return JSONResponse({'detail':'Tạm khóa đổi mật khẩu 15 phút'},status_code=429)
            if not verify(str(data.get("current_password", "")),account.password_hash):
                if attempt is None:
                    attempt=LoginAttempt(key=key,failures=0,started_at=now);db.add(attempt)
                if now-attempt.started_at>=timedelta(minutes=15): attempt.failures=0;attempt.started_at=now
                attempt.failures+=1
                if attempt.failures>=5: attempt.locked_until=now+timedelta(minutes=15)
                db.commit()
                return JSONResponse({"detail":"Mật khẩu hiện tại không đúng"},status_code=401)
            if password==str(data.get('current_password','')):
                return JSONResponse({'detail':'Mật khẩu mới cần khác mật khẩu hiện tại'},status_code=422)
            if attempt: db.delete(attempt)
            previous=account.credential_revision
            account.password_hash=password_hash(password);account.credential_revision+=1
            from .audit import change
            change(db,actor=request.state.identity,owner=request.state.identity,action='password_changed',entity='account',entity_id=account.identity,old={'credential_revision':previous},new={'credential_revision':account.credential_revision,'sessions_revoked':True})
            db.execute(delete(WebSession).where(WebSession.identity==request.state.identity));db.commit()
        response=JSONResponse({"redirect":"/login"});response.delete_cookie("ogk_session")
        return response

    from .registration import install_registration
    install_registration(app,templates)
