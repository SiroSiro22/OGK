import hashlib
import hmac
import json
import os
import secrets
from datetime import timedelta, timezone
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select, update, delete
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from .database import make_session_factory
from .models import AuditLog, Child, ChildRequest, Device, Policy, UsageEvent, EventReceipt, PairingCode, AppSetting, DataDeletion, LoginAccount, WebSession, DiagnosticReceipt, DeviceCredential, utc_now
from .schemas import AgentEvent, Heartbeat, PolicyUpdate, EnrollmentIn, EventEnvelope, EventBatch, DiagnosticIn, RefreshIn
from .request_workflow import request_payload
from .family import AVATARS, presence


APP_VERSION = "0.3.0"
APP_DIR = Path(__file__).resolve().parent
TEMPLATES = Jinja2Templates(directory=str(APP_DIR / "templates"))
TEMPLATES.env.globals['avatar_icons']=AVATARS
EVENT_TYPE_LABELS = {
    "app_usage": "Dùng ứng dụng",
    "app_start": "Mở ứng dụng",
    "app_stop": "Đóng ứng dụng",
    "blocked_app": "Chặn ứng dụng",
    "blocked_domain": "Chặn tên miền",
    "domain_query": "Truy cập tên miền",
    "override_granted": "Cộng giờ thưởng",
    "policy_notice": "Thông báo luật",
}
CATEGORY_LABELS = {
    "education": "Giáo dục & học liệu",
    "entertainment": "Giải trí",
    "social": "Mạng xã hội",
    "games": "Trò chơi",
    "age_inappropriate": "Không phù hợp lứa tuổi",
    "unclassified": "Chưa phân loại",
}
TEMPLATES.env.globals["category_labels"] = CATEGORY_LABELS
TEMPLATES.env.filters["vn_time"] = lambda dt: (dt + timedelta(hours=7)).strftime("%d/%m %H:%M") if dt else ""
TEMPLATES.env.filters["event_label"] = lambda kind: EVENT_TYPE_LABELS.get(kind, kind)
LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost", "testclient"}


def json_list(value: str) -> list[str]:
    try:
        result = json.loads(value)
        return result if isinstance(result, list) else []
    except (json.JSONDecodeError, TypeError):
        return []


def today_key() -> str:
    return (utc_now() + timedelta(hours=7)).date().isoformat()


def weekly_slots(policy):
    if policy.weekly_slots_json:
        return json.loads(policy.weekly_slots_json)
    start = int(policy.allowed_start[:2])*60 + int(policy.allowed_start[3:])
    end = int(policy.allowed_end[:2])*60 + int(policy.allowed_end[3:])
    return [[(start <= slot*30 < end) if start <= end else (slot*30 >= start or slot*30 < end) for slot in range(48)] for _ in range(7)]


def base_quota(policy):
    weekend = (utc_now()+timedelta(hours=7)).weekday() >= 5
    return policy.weekend_limit_minutes if weekend and policy.weekend_limit_minutes is not None else policy.daily_limit_minutes


def extra_minutes(policy: Policy) -> int:
    return policy.extra_minutes_today if policy.extra_minutes_date == today_key() else 0


def dns_options(policy):
    stored=json.loads(policy.dns_options_json or '{}')
    return {'safe_search':stored.get('safe_search',False),'category_actions':{'education':'allow','entertainment':'allow','social':'block','games':'block','age_inappropriate':'block','unclassified':'allow',**stored.get('category_actions',{})}}


def policy_payload(policy: Policy) -> dict:
    from .safety import permanent_domains
    return {
        "id": policy.id,
        "version": policy.version,
        "updated_by": policy.updated_by,
        "child_id": policy.child_id,
        "daily_limit_minutes": policy.daily_limit_minutes,
        "weekend_limit_minutes": policy.weekend_limit_minutes if policy.weekend_limit_minutes is not None else policy.daily_limit_minutes,
        "weekly_slots": weekly_slots(policy),
        "timezone_offset_minutes": 420,
        "extra_minutes_today": extra_minutes(policy),
        "effective_limit_minutes": base_quota(policy) + extra_minutes(policy),
        "warning_minutes": policy.warning_minutes,
        "allowed_start": policy.allowed_start,
        "allowed_end": policy.allowed_end,
        "blocked_apps": json_list(policy.blocked_apps_json),
        'application_rules':json.loads(policy.application_rules_json or '[]'),
        'application_budgets':json.loads(policy.application_budgets_json or '{}'),
        **dns_options(policy),
        "blocked_domains": json_list(policy.blocked_domains_json),
        "safe_domains": json_list(policy.safe_domains_json),
        'permanent_safe_domains':permanent_domains(),
        "updated_at": policy.updated_at.isoformat() if policy.updated_at else None,
    }


def write_audit(
    db: Session,
    *,
    actor: str,
    action: str,
    entity: str,
    entity_id: str | int,
    old_value: dict | None = None,
    new_value: dict | None = None,
) -> None:
    from .audit import change
    change(db,actor=actor,action=action,entity=entity,entity_id=entity_id,old=old_value or {},new=new_value or {})


def seed_demo(db: Session) -> None:
    if db.get(AppSetting,'demo_seeded'): return
    db.add(AppSetting(key='demo_seeded',value='1'))
    if db.scalar(select(func.count()).select_from(Child)):
        db.commit()
        return

    child = Child(name="Bé An", age=11)
    db.add(child)
    db.flush()

    device = Device(
        id="demo-device-001",
        child_id=child.id,
        name="PC-Phòng-học",
        token_hash=hashlib.sha256(b"demo-device-token").hexdigest(),
        online=False,
    )
    policy = Policy(
        child_id=child.id,
        daily_limit_minutes=120,
        warning_minutes=15,
        allowed_start="06:00",
        allowed_end="22:00",
        blocked_apps_json=json.dumps(["game.exe", "steam.exe"]),
        blocked_domains_json=json.dumps(["adult.example", "gambling.example"]),
        safe_domains_json=json.dumps(["school.edu.vn", "tongdai111.vn"]),
    )
    db.add_all([device, policy])
    db.flush()

    now = utc_now()
    local_now = now + timedelta(hours=7)
    local_today_start_utc = local_now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(hours=7)
    demo_usage = [42, 55, 36, 61, 48, 70, 32]
    for days_ago, minutes in enumerate(reversed(demo_usage)):
        day_start = local_today_start_utc - timedelta(days=days_ago)
        event_time = min(now, day_start + timedelta(hours=12)) if days_ago == 0 else day_start + timedelta(hours=12)
        db.add(
            UsageEvent(
                child_id=child.id,
                device_id=device.id,
                occurred_at=event_time,
                event_type="app_usage",
                subject="study-browser.exe" if days_ago % 2 else "python.exe",
                duration_sec=minutes * 60,
                policy_id=policy.id,
            )
        )
    db.add(
        ChildRequest(
            child_id=child.id,
            kind="extra_time",
            requested_minutes=30,
            reason="Con cần hoàn thành bài thuyết trình nhóm.",
        )
    )
    write_audit(
        db,
        actor="system",
        action="seed_demo",
        entity="child",
        entity_id=child.id,
        new_value={"name": child.name, "device": device.name},
    )
    db.commit()


def record_server_event(db,child_id,kind,key):
    device=db.scalar(select(Device).where(Device.child_id==child_id).order_by(Device.id))
    if not device or db.get(EventReceipt,(device.id,key)):return
    policy=db.scalar(select(Policy).where(Policy.child_id==child_id))
    row=UsageEvent(child_id=child_id,device_id=device.id,event_type=kind,subject='',duration_sec=0,policy_id=policy.id)
    db.add(row);db.flush()
    body={'ts':row.occurred_at.isoformat()+'Z','device_id':device.id,'child_id':child_id,'type':kind,'subject':'','duration_sec':0,'policy_id':policy.id}
    db.add(EventReceipt(device_id=device.id,idempotency_key=key,payload_hash=hashlib.sha256(json.dumps(body,sort_keys=True,separators=(',',':')).encode()).hexdigest(),event_id=row.id))


def create_app(
    database_url: str | None = None,
    *,
    seed: bool = True,
    loopback_only: bool | None = None,
) -> FastAPI:
    from .safety import permanent_domains
    permanent_domains()  # Refuse malformed safety configuration before accepting requests.
    app = FastAPI(
        title="OGK — Người Bạn Đồng Hành",
        version=APP_VERSION,
        description="MVP lab minh bạch hỗ trợ quản lý thời gian sử dụng máy tính.",
    )
    app.state.SessionLocal = make_session_factory(database_url)
    from fastapi.exceptions import RequestValidationError
    @app.exception_handler(RequestValidationError)
    async def safe_validation_error(request,exc):
        return JSONResponse({'detail':[{key:row[key] for key in ('type','loc','msg') if key in row} for row in exc.errors()]},status_code=422)
    from .rate_limit import RequestLimiter
    app.state.request_limiter=RequestLimiter()
    app.state.loopback_only = (
        os.getenv("OGK_LOOPBACK_ONLY", "1") != "0" if loopback_only is None else loopback_only
    )
    app.mount("/static", StaticFiles(directory=str(APP_DIR / "static")), name="static")

    with app.state.SessionLocal() as db:
        if seed:
            seed_demo(db)

    from .auth import install_auth
    install_auth(app, TEMPLATES)
    from .totp import install_totp
    install_totp(app)
    from .retention import purge_expired
    with app.state.SessionLocal() as db:
        purge_expired(db)
    app.state.retention_day = today_key()

    @app.middleware("http")
    async def protect_lab_server(request: Request, call_next):
        host = request.client.host if request.client else ""
        if app.state.loopback_only and host not in LOOPBACK_HOSTS:
            return JSONResponse(
                status_code=403,
                content={"detail": "MVP chỉ chấp nhận kết nối từ máy cục bộ."},
            )
        if host not in LOOPBACK_HOSTS and request.url.scheme!='https':
            return JSONResponse({'detail':'LAN requires HTTPS'},status_code=426)
        if request.url.path.startswith(('/api/','/auth/')) and not app.state.request_limiter.allow(host):
            return JSONResponse({'detail':'Quá nhiều yêu cầu, hãy thử lại sau.'},status_code=429,headers={'Retry-After':'1'})
        if app.state.retention_day != today_key():
            with app.state.SessionLocal() as db:
                purge_expired(db)
            app.state.retention_day = today_key()
        from .audit_context import source_ip
        provenance=source_ip.set(host or 'unknown')
        try:
            response = await call_next(request)
        finally:
            source_ip.reset(provenance)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'; connect-src 'self'"
        return response

    def get_db(request: Request):
        db = request.app.state.SessionLocal()
        if not request.url.path.startswith('/api/agent/'):
            db.info.update(role=getattr(request.state,'role',None),child_id=getattr(request.state,'child_id',None),identity=getattr(request.state,'identity',''),parent_identity=getattr(request.state,'parent_identity',''))
        try:
            yield db
        finally:
            db.close()

    Db = Annotated[Session, Depends(get_db)]
    from .deletion import install_deletion
    install_deletion(app,get_db)

    def get_child_or_404(db: Session, child_id: int) -> Child:
        query=select(Child).where(Child.id==child_id)
        if db.info.get('role')=='child':query=query.where(Child.id==db.info.get('child_id'))
        child = db.scalar(query)
        if not child:
            raise HTTPException(status_code=404, detail="Không tìm thấy hồ sơ trẻ")
        return child

    def used_today_seconds(db: Session, child_id: int) -> int:
        start = (utc_now()+timedelta(hours=7)).replace(hour=0, minute=0, second=0, microsecond=0)-timedelta(hours=7)
        return int(
            db.scalar(
                select(func.coalesce(func.sum(UsageEvent.duration_sec), 0)).where(
                    UsageEvent.child_id == child_id,
                    UsageEvent.event_type == "app_usage",
                    UsageEvent.occurred_at >= start,
                    UsageEvent.occurred_at < start + timedelta(days=1),
                )
            )
            or 0
        )

    def authenticate_device(db: Session, device_id: str, token: str) -> Device:
        device = db.get(Device, device_id)
        digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
        if not device or not token or not hmac.compare_digest(device.token_hash, digest):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Thiết bị không hợp lệ")
        credential=db.get(DeviceCredential,device.id)
        if os.getenv('OGK_REQUIRE_ENROLLED_DEVICES','0')=='1' and not credential:raise HTTPException(401,'Enroll the device before LAN use')
        if credential and credential.access_expires<=utc_now():raise HTTPException(401,'Access token expired')
        return device

    from .commands import install_commands
    install_commands(app,get_db,authenticate_device)

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "version": APP_VERSION, "scope": "local-lab"}

    @app.get('/admin',response_class=HTMLResponse)
    def admin_status(request:Request,db:Db):
        if request.state.role!='admin':raise HTTPException(403,'Cần vai trò quản trị vận hành')
        return TEMPLATES.TemplateResponse(request=request,name='admin.html',context={'device_count':db.scalar(select(func.count()).select_from(Device)),'online_count':db.scalar(select(func.count()).select_from(Device).where(Device.last_seen_at>utc_now()-timedelta(minutes=2))),'pending_deletions':db.scalar(select(func.count()).select_from(DataDeletion).where(DataDeletion.completed_at.is_(None)))})

    @app.get("/", response_class=HTMLResponse)
    def dashboard(request: Request, db: Db,child_id:int|None=None,device_id:str|None=None):
        child = db.get(Child,child_id) if child_id is not None else db.scalar(select(Child).order_by(Child.id))
        if child_id is not None and not child:raise HTTPException(404,'Không tìm thấy hồ sơ')
        if not child:
            return TEMPLATES.TemplateResponse(request=request,name='empty.html',context={})
        policy = db.scalar(select(Policy).where(Policy.child_id == child.id))
        device = db.scalar(select(Device).where(Device.child_id == child.id,Device.id==device_id)) if device_id else db.scalar(select(Device).where(Device.child_id == child.id).order_by(Device.id))
        if not device:raise HTTPException(404,'Không tìm thấy thiết bị của hồ sơ')
        used_sec = used_today_seconds(db, child.id)
        requests = list(
            db.scalars(
                select(ChildRequest)
                .where(ChildRequest.child_id == child.id)
                .order_by(ChildRequest.created_at.desc())
                .limit(10)
            )
        )
        events = list(
            db.scalars(
                select(UsageEvent)
                .where(UsageEvent.child_id == child.id)
                .order_by(UsageEvent.occurred_at.desc())
                .limit(12)
            )
        )
        audits = list(db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(8)))
        local_today=(utc_now()+timedelta(hours=7)).date()
        since = (utc_now()+timedelta(hours=7)).replace(hour=0,minute=0,second=0,microsecond=0)-timedelta(days=6,hours=7)
        week_events = list(
            db.scalars(
                select(UsageEvent).where(
                    UsageEvent.child_id == child.id,
                    UsageEvent.event_type == "app_usage",
                    UsageEvent.occurred_at >= since,
                )
            )
        )
        usage_by_day = [0] * 7
        labels = []
        for offset in range(6, -1, -1):
            labels.append((local_today - timedelta(days=offset)).strftime("%d/%m"))
        for event in week_events:
            age = (local_today - (event.occurred_at+timedelta(hours=7)).date()).days
            if 0 <= age <= 6:
                usage_by_day[6 - age] += round(event.duration_sec / 60)
        effective = base_quota(policy) + extra_minutes(policy)
        remaining = max(0, effective - round(used_sec / 60))
        return TEMPLATES.TemplateResponse(
            request=request,
            name="dashboard.html",
            context={
                "child": child,
                'children':list(db.scalars(select(Child).order_by(Child.id))),
                'request_view_parent':True,
                'devices':list(db.scalars(select(Device).where(Device.child_id==child.id).order_by(Device.id))),
                "device": device,
                'device_online':bool(device.online and device.last_seen_at and utc_now()-device.last_seen_at<timedelta(minutes=2)),
                'device_presence':presence(device),
                "policy": policy_payload(policy),
                "used_minutes": round(used_sec / 60),
                "remaining_minutes": remaining,
                "requests": [request_payload(item) for item in requests],
                "events": events,
                "audits": audits,
                "usage_by_day": usage_by_day,
                "day_labels": labels,
                "max_usage": max(usage_by_day + [1]),
            },
        )

    @app.get("/child-view/{child_id}", response_class=HTMLResponse)
    def child_view(request: Request, child_id: int, db: Db):
        child = get_child_or_404(db, child_id)
        policy = db.scalar(select(Policy).where(Policy.child_id == child_id))
        device = db.scalar(select(Device).where(Device.child_id == child_id))
        used_minutes = round(used_today_seconds(db, child_id) / 60)
        effective = base_quota(policy) + extra_minutes(policy)
        items = list(
            db.scalars(
                select(ChildRequest)
                .where(ChildRequest.child_id == child_id)
                .order_by(ChildRequest.created_at.desc())
                .limit(8)
            )
        )
        return TEMPLATES.TemplateResponse(
            request=request,
            name="child.html",
            context={
                "child": child,
                "device": device,
                'request_view_parent':False,
                "policy": policy_payload(policy),
                "used_minutes": used_minutes,
                "remaining_minutes": max(0, effective - used_minutes),
                'allowed_now':weekly_slots(policy)[(utc_now()+timedelta(hours=7)).weekday()][(utc_now()+timedelta(hours=7)).hour*2+(utc_now()+timedelta(hours=7)).minute//30],
                "requests": [request_payload(item) for item in items],
                "events": list(db.scalars(select(UsageEvent).where(UsageEvent.child_id == child_id).order_by(UsageEvent.occurred_at.desc()).limit(20))),
                "audits": list(db.scalars(select(AuditLog).where(AuditLog.entity == "policy", AuditLog.entity_id == str(policy.id)).order_by(AuditLog.created_at.desc()).limit(20))),
            },
        )

    @app.get("/api/children")
    def list_children(db: Db) -> list[dict]:
        children = list(db.scalars(select(Child).order_by(Child.id)))
        return [{"id": c.id, "name": c.name, "age": c.age} for c in children]

    @app.get("/api/children/{child_id}/policy")
    def get_policy(child_id: int, db: Db) -> dict:
        get_child_or_404(db, child_id)
        policy = db.scalar(select(Policy).where(Policy.child_id == child_id))
        return policy_payload(policy)

    @app.put("/api/children/{child_id}/policy")
    def update_policy(child_id: int, payload: PolicyUpdate, db: Db) -> dict:
        from .request_workflow import begin_write
        begin_write(db)
        get_child_or_404(db, child_id)
        policy = db.scalar(select(Policy).where(Policy.child_id == child_id))
        if payload.expected_version is not None and payload.expected_version!=policy.version:
            raise HTTPException(409,'Luật đã thay đổi sau khi mở trang. Tải bản mới trước khi lưu để không ghi đè quyết định vừa duyệt.')
        old = policy_payload(policy)
        policy.updated_by=db.info.get('identity') or 'parent@ogk.local'
        policy.daily_limit_minutes = payload.daily_limit_minutes
        options=json.loads(policy.dns_options_json or '{}')
        if payload.safe_search is not None: options['safe_search']=payload.safe_search
        if payload.category_actions is not None: options['category_actions']=payload.category_actions
        policy.dns_options_json=json.dumps(options)
        if payload.application_rules is not None:
            policy.application_rules_json=json.dumps([rule.model_dump(exclude_unset=True) for rule in payload.application_rules])
        if payload.application_budgets is not None:
            policy.application_budgets_json=json.dumps(payload.application_budgets)
        policy.version += 1
        if payload.weekend_limit_minutes is not None:
            policy.weekend_limit_minutes = payload.weekend_limit_minutes
        if payload.weekly_slots is not None:
            policy.weekly_slots_json = json.dumps(payload.weekly_slots)
        policy.warning_minutes = payload.warning_minutes
        policy.allowed_start = payload.allowed_start
        policy.allowed_end = payload.allowed_end
        policy.blocked_apps_json = json.dumps(payload.blocked_apps, ensure_ascii=False)
        policy.blocked_domains_json = json.dumps(payload.blocked_domains, ensure_ascii=False)
        policy.safe_domains_json = json.dumps(payload.safe_domains, ensure_ascii=False)
        policy.updated_at = utc_now()
        new = policy_payload(policy)
        write_audit(
            db,
            actor="parent@ogk.local",
            action="update_policy",
            entity="policy",
            entity_id=policy.id,
            old_value=old,
            new_value=new,
        )
        db.commit()
        return new

    from .request_workflow import install_requests
    install_requests(app,get_db,get_child_or_404,today_key,write_audit,record_server_event,policy_payload,used_today_seconds)
    from .family import install_family
    install_family(app,get_db,get_child_or_404,used_today_seconds,policy_payload)
    from .profile_management import install_profile_management
    install_profile_management(app,get_db,get_child_or_404)
    from .time_status import install_time_status
    install_time_status(app,get_db,get_child_or_404,used_today_seconds,policy_payload)
    from .reports import install_reports
    build_report=install_reports(app,get_db,get_child_or_404)
    from .tasks import install_tasks
    install_tasks(app,get_db,get_child_or_404,today_key,policy_payload,record_server_event)
    from .budgets import install_budgets
    install_budgets(app,get_db,get_child_or_404,authenticate_device)

    @app.get("/api/audit")
    def list_audit(db: Db, limit: int = 50) -> list[dict]:
        limit = min(max(limit, 1), 200)
        rows = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit))
        return [
            {
                "id": row.id,
                "actor": row.actor,
                "source_ip": row.source_ip,
                "action": row.action,
                "entity": row.entity,
                "entity_id": row.entity_id,
                "old_value": json.loads(row.old_value_json),
                "new_value": json.loads(row.new_value_json),
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ]

    @app.get("/api/agent/policy")
    def agent_policy(
        db: Db,
        x_device_id: Annotated[str, Header()],
        x_device_token: Annotated[str, Header()],
    ) -> dict:
        device = authenticate_device(db, x_device_id, x_device_token)
        policy = db.scalar(select(Policy).where(Policy.child_id == device.child_id))
        used = round(used_today_seconds(db, device.child_id) / 60)
        result = policy_payload(policy)
        result["used_minutes_today"] = used
        result["remaining_minutes"] = max(0, result["effective_limit_minutes"] - used)
        result['used_seconds_today'] = used_today_seconds(db, device.child_id)
        from .budgets import counters
        result['group_usage_day']=today_key()
        result['group_usage']=counters(db,device.child_id,today_key(),device.id)
        result['device_id'] = device.id
        issued_now = utc_now()
        result['issued_at'] = issued_now.isoformat()+'Z'
        result['valid_until'] = (issued_now+timedelta(days=3)).isoformat()+'Z'
        canonical=json.dumps(result,sort_keys=True,separators=(',',':')).encode()
        from .device_tokens import policy_key
        signing=policy_key(db,device.id) if db.get(DeviceCredential,device.id) else x_device_token
        result['signature']=hmac.new(signing.encode(),canonical,hashlib.sha256).hexdigest()
        return result

    @app.post('/api/devices/{device_id}/pair-code')
    def pair_code(device_id: str, db: Db):
        from .request_workflow import begin_write
        begin_write(db)
        device=db.get(Device,device_id)
        if not device: raise HTTPException(404,'Không tìm thấy thiết bị')
        previous=db.scalar(select(PairingCode.expires_at).where(PairingCode.device_id==device_id,PairingCode.used_at.is_(None),PairingCode.expires_at>utc_now()))
        code=''.join(secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZ23456789') for _ in range(8))
        # Only the latest code for a device remains redeemable.
        from sqlalchemy import delete
        db.execute(delete(PairingCode).where(PairingCode.device_id==device_id))
        db.add(PairingCode(code_hash=hashlib.sha256(code.encode()).hexdigest(),device_id=device_id,expires_at=utc_now()+timedelta(minutes=10)))
        write_audit(db,actor='parent@ogk.local',action='pairing_consent',entity='device',entity_id=device_id,old_value={'pairing_pending':previous is not None,'expires_at':previous.isoformat()+'Z' if previous else None},new_value={'pairing_pending':True,'consent':True,'code_ttl_seconds':600})
        db.commit()
        return {'code':code,'expires_in_seconds':600}

    @app.post('/api/agent/enroll')
    def enroll(payload: EnrollmentIn, request:Request, db: Db):
        from .request_workflow import begin_write
        begin_write(db)
        if os.getenv('OGK_REQUIRE_ENROLLED_DEVICES','0')=='1' and not payload.fingerprint:raise HTTPException(422,'LAN enrollment requires an installation fingerprint')
        from .models import LoginAttempt
        limiter_key=hashlib.sha256(('pairing:'+(request.client.host if request.client else 'unknown')).encode()).hexdigest()
        attempt=db.get(LoginAttempt,limiter_key)
        if attempt and attempt.locked_until and attempt.locked_until>utc_now():raise HTTPException(429,'Pairing temporarily locked',headers={'Retry-After':'900'})
        key=hashlib.sha256(payload.code.encode()).hexdigest()
        row=db.get(PairingCode,key)
        if not row or row.used_at or row.expires_at<=utc_now():
            now=utc_now()
            if not attempt:attempt=LoginAttempt(key=limiter_key,failures=0,started_at=now);db.add(attempt)
            if now-attempt.started_at>timedelta(minutes=15):attempt.failures=0;attempt.started_at=now
            attempt.failures+=1
            if attempt.failures>=5:attempt.locked_until=now+timedelta(minutes=15)
            db.commit()
            raise HTTPException(401,'Mã ghép không hợp lệ hoặc đã hết hạn')
        device=db.get(Device,row.device_id)
        if not device: raise HTTPException(401,'Thiết bị đã bị xóa')
        claimed=db.execute(update(PairingCode).where(PairingCode.code_hash==key,PairingCode.used_at.is_(None),PairingCode.expires_at>utc_now()).values(used_at=utc_now())).rowcount
        if claimed!=1:
            db.rollback();raise HTTPException(401,'Mã ghép đã dùng')
        from .device_tokens import issue
        credential=issue(db,device)
        device.fingerprint_hash=hashlib.sha256(payload.fingerprint.encode()).hexdigest() if payload.fingerprint else ''
        if payload.fingerprint:credential['fingerprint']=payload.fingerprint
        write_audit(db,actor='agent:'+device.id,action='device_enrolled',entity='device',entity_id=device.id,old_value={'pairing_pending':True},new_value={'pairing_pending':False,'paired':True,'installation_fingerprint':bool(payload.fingerprint)})
        db.commit()
        return credential

    @app.post('/api/agent/token/refresh')
    def refresh_token(payload:RefreshIn,db:Db):
        from .request_workflow import begin_write
        begin_write(db)
        device=db.get(Device,payload.device_id)
        if not device or not device.token_hash:raise HTTPException(401,'Device revoked or removed')
        from .device_tokens import issue
        credential=issue(db,device,old_refresh=payload.refresh_token)
        if not credential:db.rollback();raise HTTPException(401,'Refresh token expired, rotated or revoked')
        db.commit()
        return credential

    @app.post('/api/devices/{device_id}/revoke')
    def revoke(device_id: str, db: Db):
        from .request_workflow import begin_write
        begin_write(db)
        device=db.get(Device,device_id)
        if not device: raise HTTPException(404,'Không tìm thấy thiết bị')
        previous={'access_enabled':bool(device.token_hash),'enrolled':db.get(DeviceCredential,device_id) is not None,'credential_revision':device.credential_revision}
        if device.token_hash and not db.get(DeviceCredential,device_id):device.deletion_token_hash=device.token_hash
        db.execute(delete(DeviceCredential).where(DeviceCredential.device_id==device_id))
        db.execute(delete(PairingCode).where(PairingCode.device_id==device_id))
        if device.token_hash:device.credential_revision+=1
        device.token_hash='';device.online=False
        write_audit(db,actor='parent@ogk.local',action='device_revoked',entity='device',entity_id=device_id,old_value=previous,new_value={'revoked':True,'access_enabled':False,'enrolled':False,'credential_revision':device.credential_revision})
        db.commit()
        return {'ok':True}

    @app.post("/api/agent/heartbeat")
    def agent_heartbeat(
        payload: Heartbeat,
        db: Db,
        x_device_id: Annotated[str, Header()],
        x_device_token: Annotated[str, Header()],
    ) -> dict:
        device = authenticate_device(db, x_device_id, x_device_token)
        device.online = payload.status == "online"
        device.activity = payload.activity
        device.last_seen_at = utc_now()
        policy=db.scalar(select(Policy).where(Policy.child_id==device.child_id))
        from .models import DeviceCommand
        pending=list(db.scalars(select(DeviceCommand.id).where(DeviceCommand.device_id==device.id,DeviceCommand.status=='pending',DeviceCommand.expires_at>utc_now()).limit(10)))
        db.commit()
        return {"accepted": True, "server_time": utc_now().isoformat() + "Z",'policy_version':policy.version,'pending_commands':pending}

    @app.post("/api/agent/events", status_code=202)
    def agent_event(
        payload: AgentEvent,
        db: Db,
        x_device_id: Annotated[str, Header()],
        x_device_token: Annotated[str, Header()],
    ) -> dict:
        device = authenticate_device(db, x_device_id, x_device_token)
        canonical = payload.model_dump(mode="json", exclude={"idempotency_key"})
        fingerprint = hashlib.sha256(json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        receipt = db.get(EventReceipt, (device.id, payload.idempotency_key))
        if receipt:
            if receipt.payload_hash != fingerprint:
                raise HTTPException(409, "Idempotency key was already used for another payload")
            return {"accepted": True, "duplicate": True}
        policy = db.scalar(select(Policy).where(Policy.child_id == device.child_id))
        event = UsageEvent(
                child_id=device.child_id,
                device_id=device.id,
                occurred_at=(payload.occurred_at.astimezone(timezone.utc).replace(tzinfo=None) if payload.occurred_at and payload.occurred_at.tzinfo else (payload.occurred_at or utc_now())),
                event_type=payload.event_type,
                subject=payload.subject.strip().lower(),
                duration_sec=payload.duration_sec,
                policy_id=policy.id,
            )
        db.add(event)
        db.flush()
        db.add(EventReceipt(device_id=device.id, idempotency_key=payload.idempotency_key, payload_hash=fingerprint, event_id=event.id))
        if payload.event_type=='policy_notice' and payload.subject=='clock_rollback':
            write_audit(db,actor='agent:'+device.id,action='clock_rollback',entity='child',entity_id=device.child_id)
        device.last_seen_at = utc_now()
        device.online = True
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            receipt = db.get(EventReceipt, (x_device_id, payload.idempotency_key))
            if receipt and receipt.payload_hash == fingerprint:
                return {"accepted": True, "duplicate": True}
            raise HTTPException(409, "Event receipt conflict")
        return {"accepted": True, "duplicate": False}

    def ingest_business_event(payload,db,device):
        event=payload.event
        policy=db.scalar(select(Policy).where(Policy.child_id==device.child_id))
        if event.device_id!=device.id or event.child_id!=device.child_id or (event.policy_id is not None and event.policy_id!=policy.id):
            raise HTTPException(403,'Event metadata does not belong to authenticated device')
        # Existing SQLite reports retain their app_usage span representation.
        legacy_type='app_usage' if event.type=='app_stop' else event.type
        canonical=event.model_dump(mode='json')
        fingerprint=hashlib.sha256(json.dumps(canonical,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        receipt=db.get(EventReceipt,(device.id,payload.idempotency_key))
        if receipt:
            if receipt.payload_hash!=fingerprint:raise HTTPException(409,'Conflicting event retry')
            return {'accepted':True,'duplicate':True}
        row=UsageEvent(child_id=device.child_id,device_id=device.id,occurred_at=event.ts.astimezone(timezone.utc).replace(tzinfo=None),event_type=legacy_type,subject=event.subject,duration_sec=event.duration_sec,policy_id=event.policy_id)
        db.add(row);db.flush()
        db.add(EventReceipt(device_id=device.id,idempotency_key=payload.idempotency_key,payload_hash=fingerprint,event_id=row.id))
        db.flush()
        return {'accepted':True,'duplicate':False}

    def ingest_batch(items,db,device):
        for attempt in range(2):
            try:
                result=[ingest_business_event(item,db,device) for item in items]
                db.commit()
                return result
            except IntegrityError:
                db.rollback()
        raise HTTPException(409,'Event receipt conflict')

    @app.post('/api/agent/events/v2',status_code=202)
    def business_event(payload:EventEnvelope,db:Db,x_device_id:Annotated[str,Header()],x_device_token:Annotated[str,Header()]):
        device=authenticate_device(db,x_device_id,x_device_token)
        return ingest_batch([payload],db,device)[0]

    @app.post('/api/agent/events/batch',status_code=202)
    def business_events(payload:EventBatch,db:Db,x_device_id:Annotated[str,Header()],x_device_token:Annotated[str,Header()]):
        device=authenticate_device(db,x_device_id,x_device_token)
        ingest_batch(payload.items,db,device)
        return {'accepted_keys':[item.idempotency_key for item in payload.items]}

    @app.post('/api/agent/diagnostics',status_code=202)
    def diagnostic(payload:DiagnosticIn,db:Db,x_device_id:Annotated[str,Header()],x_device_token:Annotated[str,Header()]):
        device=authenticate_device(db,x_device_id,x_device_token)
        fingerprint=hashlib.sha256(payload.model_dump_json().encode()).hexdigest()
        receipt=db.get(DiagnosticReceipt,(device.id,payload.idempotency_key))
        if receipt:
            if receipt.payload_hash!=fingerprint:raise HTTPException(409,'Conflicting diagnostic retry')
            return {'accepted':True,'duplicate':True}
        write_audit(db,actor='agent:'+device.id,action=payload.kind,entity='child',entity_id=device.child_id,new_value={'subject':payload.subject})
        db.add(DiagnosticReceipt(device_id=device.id,key=payload.idempotency_key,payload_hash=fingerprint))
        try:db.commit()
        except IntegrityError:
            db.rollback();receipt=db.get(DiagnosticReceipt,(device.id,payload.idempotency_key))
            if receipt and receipt.payload_hash==fingerprint:return {'accepted':True,'duplicate':True}
            raise HTTPException(409,'Diagnostic receipt conflict')
        return {'accepted':True,'duplicate':False}

    @app.get('/api/children/{child_id}/export')
    def export_report(child_id:int,db:Db):
        child=get_child_or_404(db,child_id)
        policy=db.scalar(select(Policy).where(Policy.child_id==child_id))
        result={'profile':{'id':child.id,'name':child.name,'age':child.age},'policy':policy_payload(policy),'report':build_report(child_id,7,db),'exported_at':utc_now().isoformat()+'Z'}
        return JSONResponse(result,headers={'Content-Disposition':f'attachment; filename="ogk-report-{child_id}.json"','Cache-Control':'no-store'})

    return app


app = create_app()

