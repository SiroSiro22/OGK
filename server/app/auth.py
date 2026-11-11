"""Session authentication for the single-household loopback demo."""
import hashlib
import hmac
import os
import re
import secrets
from datetime import timedelta

from fastapi import Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import delete, select

from .models import Child, LoginAccount, LoginAttempt, WebSession, utc_now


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
    with factory() as db:
        if not db.get(LoginAccount, "parent@ogk.local"):
            db.add(LoginAccount(identity="parent@ogk.local", password_hash=password_hash(os.getenv("OGK_ADMIN_PASSWORD", "Lab-Only-Change-Me-123"))))
        for child in db.scalars(select(Child)):
            identity = f"child:{child.id}"
            if not db.get(LoginAccount, identity):
                db.add(LoginAccount(identity=identity, password_hash=password_hash(os.getenv("OGK_CHILD_PIN", "246810"))))
        db.commit()

    @app.middleware("http")
    async def authenticate(request, call_next):
        path = request.url.path
        raw = request.cookies.get("ogk_session", "")
        request.state.csrf = digest("csrf:" + raw)
        request.state.role = None
        public = path in ("/login", "/auth/login", "/health") or path.startswith("/static/") or path.startswith("/api/agent/")
        with factory() as db:
            session = db.get(WebSession, digest(raw)) if raw else None
            if session and session.expires_at <= utc_now():
                db.delete(session); db.commit(); session = None
            if session:
                request.state.role = session.role
            if not public:
                if session is None:
                    if path.startswith("/api/") or path.startswith("/auth/"):
                        return JSONResponse({"detail":"Cần đăng nhập"}, status_code=401)
                    return RedirectResponse("/login", status_code=303)
                if session.role == "child":
                    match = re.fullmatch(r"/child-view/(\d+)|/api/children/(\d+)/(requests|report)", path)
                    allowed = bool(match and int(match.group(1) or match.group(2)) == session.child_id)
                    if match and match.group(3)=='report' and request.method!='GET': allowed=False
                    if path != "/auth/logout" and not allowed:
                        return JSONResponse({"detail":"Không có quyền truy cập"}, status_code=403)
                if request.method not in ("GET", "HEAD", "OPTIONS") and not hmac.compare_digest(request.headers.get("X-CSRF-Token", ""), request.state.csrf):
                    return JSONResponse({"detail":"Hãy tải lại trang và thử lại"}, status_code=403)
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("origin")
            if origin and origin != str(request.base_url).rstrip("/"):
                return JSONResponse({"detail":"Cross-origin request refused"}, status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/login")
    def login_page(request: Request):
        return templates.TemplateResponse(request=request, name="login.html", context={})

    @app.post("/auth/login")
    async def login(request: Request):
        try: data = await request.json()
        except ValueError: return JSONResponse({'detail':'JSON không hợp lệ'},status_code=422)
        if not isinstance(data, dict):
            return JSONResponse({"detail":"Dữ liệu không hợp lệ"}, status_code=422)
        child = str(data.get("role", "parent")) == "child"
        identity = "child:" + str(data.get("child_id", "1")) if child else str(data.get("email", "")).strip().lower()
        password = str(data.get("password", ""))
        if len(identity) > 254 or len(password) > 128:
            return JSONResponse({"detail":"Dữ liệu quá dài"}, status_code=422)
        now = utc_now()
        keys = [digest("account:" + identity), digest("ip:" + (request.client.host if request.client else "unknown"))]
        with factory() as db:
            attempts = [db.get(LoginAttempt, key) for key in keys]
            if any(row and row.locked_until and row.locked_until > now for row in attempts):
                return JSONResponse({"detail":"Tạm khóa đăng nhập. Thử lại sau 15 phút."}, status_code=429, headers={"Retry-After":"900"})
            account = db.get(LoginAccount, identity)
            if not account or not verify(password, account.password_hash):
                for key, row in zip(keys, attempts):
                    if row is None:
                        row = LoginAttempt(key=key, failures=0, started_at=now); db.add(row)
                    if now-row.started_at >= timedelta(minutes=15):
                        row.failures=0; row.started_at=now
                    row.failures += 1
                    if row.failures >= 5: row.locked_until=now+timedelta(minutes=15)
                db.commit()
                return JSONResponse({"detail":"Thông tin đăng nhập không đúng"}, status_code=401)
            if attempts[0]: db.delete(attempts[0])
            raw = secrets.token_urlsafe(32)
            db.execute(delete(WebSession).where(WebSession.expires_at <= now))
            previous = request.cookies.get("ogk_session")
            if previous: db.execute(delete(WebSession).where(WebSession.token_hash == digest(previous)))
            db.add(WebSession(token_hash=digest(raw), role="child" if child else "parent", child_id=int(identity.split(":")[1]) if child else None, expires_at=now+timedelta(hours=12)))
            db.commit()
        response=JSONResponse({"redirect":f"/child-view/{identity.split(':')[1]}" if child else "/"})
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
        if not 10 <= len(password) <= 128 or len(str(data.get('current_password','')))>128:
            return JSONResponse({"detail":"Mật khẩu mới cần 10–128 ký tự"}, status_code=422)
        with factory() as db:
            account=db.get(LoginAccount,"parent@ogk.local")
            now=utc_now();key=digest('password-change')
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
            account.password_hash=password_hash(password)
            db.execute(delete(WebSession).where(WebSession.role=="parent"));db.commit()
        response=JSONResponse({"redirect":"/login"});response.delete_cookie("ogk_session")
        return response
