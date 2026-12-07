"""Parent registration, own profile, and recovery using a single-use offline code."""
import hmac
import re
import secrets
from datetime import timedelta
from fastapi import Request,HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel,ConfigDict,Field,StrictBool,ValidationError,model_validator
from sqlalchemy import delete
from .models import LoginAccount,ParentProfile,WebSession,LoginAttempt,AuditLog,utc_now
from .auth import password_hash,digest
from .audit import change,parent_profile


def normalize_email(value):
    value=value.strip().lower()
    if len(value)>254 or value.count('@')!=1:raise ValueError('Email không hợp lệ')
    local,domain=value.split('@')
    try:domain=domain.encode('idna').decode('ascii')
    except UnicodeError:raise ValueError('Email không hợp lệ')
    if not re.fullmatch(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}",local) or local.startswith('.') or local.endswith('.') or '..' in local or '.' not in domain or any(not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',part) for part in domain.split('.')):raise ValueError('Email không hợp lệ')
    if len(local+'@'+domain)>254:raise ValueError('Email không hợp lệ')
    return local+'@'+domain


class ProfileInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    full_name:str=Field(min_length=2,max_length=100)
    phone:str=Field(default='',max_length=32)
    relationship:str=Field(default='guardian')

    @model_validator(mode='after')
    def canonical(self):
        self.full_name=' '.join(self.full_name.split())
        if len(self.full_name)<2:raise ValueError('Họ tên cần ít nhất 2 ký tự')
        self.phone=re.sub(r'[\s()-]','',self.phone)
        if self.phone and not re.fullmatch(r'(?:0\d{9}|\+[1-9]\d{7,14})',self.phone):raise ValueError('Số điện thoại cần 10 số bắt đầu bằng 0 hoặc mã quốc tế bắt đầu bằng +')
        if self.relationship not in ('mother','father','guardian'):raise ValueError('Chọn cha, mẹ hoặc người giám hộ')
        return self


class RegisterInput(ProfileInput):
    email:str=Field(max_length=254)
    password:str=Field(min_length=10,max_length=128)
    password_confirm:str=Field(max_length=128)
    consent:StrictBool

    @model_validator(mode='after')
    def credentials(self):
        self.email=normalize_email(self.email)
        if not self.password.strip():raise ValueError('Mật khẩu không được chỉ chứa khoảng trắng')
        if self.password!=self.password_confirm:raise ValueError('Hai lần nhập mật khẩu chưa khớp')
        if self.consent is not True:raise ValueError('Cần xác nhận vai trò phụ huynh và đồng ý bản kê dữ liệu')
        return self


class RecoverInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    email:str=Field(max_length=254)
    recovery_code:str=Field(max_length=64)
    new_password:str=Field(min_length=10,max_length=128)
    password_confirm:str=Field(max_length=128)

    @model_validator(mode='after')
    def canonical(self):
        self.email=normalize_email(self.email)
        self.recovery_code=self.recovery_code.replace('-','').strip().upper()
        if not re.fullmatch('[A-F0-9]{32}',self.recovery_code):raise ValueError('Mã khôi phục cần đủ 32 ký tự, có thể kèm dấu gạch nối')
        if not self.new_password.strip() or self.new_password!=self.password_confirm:raise ValueError('Mật khẩu mới và xác nhận cần khớp, không chỉ có khoảng trắng')
        return self


class PasswordProof(BaseModel):
    totp_code:str=Field(default='',max_length=6)
    model_config=ConfigDict(extra='forbid')
    current_password:str=Field(min_length=1,max_length=128)


def issue_recovery(profile):
    raw=secrets.token_hex(16).upper()
    profile.recovery_hash=digest(raw)
    profile.recovery_revision=(profile.recovery_revision or 0)+1
    return '-'.join(raw[index:index+8] for index in range(0,32,8))


def public_csrf(request):
    if not request.state.login_csrf or not hmac.compare_digest(request.headers.get('X-CSRF-Token',''),request.state.login_csrf):raise HTTPException(403,'Hãy mở lại trang để xác nhận phiên an toàn.')


def rate(db,request,action):
    from .request_workflow import begin_write
    begin_write(db)
    key=digest(action+':'+(request.client.host if request.client else 'unknown'))
    now=utc_now();row=db.get(LoginAttempt,key)
    if row and row.locked_until and row.locked_until>now:raise HTTPException(429,'Đã thử quá nhiều lần. Vui lòng đợi 15 phút.',headers={'Retry-After':'900'})
    if not row:row=LoginAttempt(key=key,failures=0,started_at=now);db.add(row)
    if now-row.started_at>=timedelta(minutes=15):row.failures=0;row.started_at=now
    row.failures+=1
    if row.failures>=5:row.locked_until=now+timedelta(minutes=15)
    db.commit()


async def parse(request,model):
    try:return model.model_validate(await request.json())
    except ValidationError as exc:
        # Validation responses must never echo passwords or recovery codes.
        return JSONResponse({'detail':[{'loc':error['loc'],'msg':error['msg']} for error in exc.errors(include_input=False,include_context=False)]},status_code=422)
    except (ValueError,TypeError):return JSONResponse({'detail':'Dữ liệu JSON không hợp lệ.'},status_code=422)


def install_registration(app,templates):
    factory=app.state.SessionLocal

    @app.get('/register')
    def register_page(request:Request):return templates.TemplateResponse(request=request,name='register.html',context={'auth_page':True})

    @app.get('/forgot-password')
    def recover_page(request:Request):return templates.TemplateResponse(request=request,name='recover.html',context={'auth_page':True})

    @app.get('/privacy')
    def privacy_page(request:Request):return templates.TemplateResponse(request=request,name='privacy.html',context={'auth_page':True})

    @app.get('/account')
    def account_page(request:Request):
        if request.state.role!='parent':raise HTTPException(403,'Chỉ phụ huynh quản lý được tài khoản.')
        return templates.TemplateResponse(request=request,name='account.html',context={})

    @app.post('/auth/register',status_code=201)
    async def register(request:Request):
        public_csrf(request)
        with factory() as db:
            rate(db,request,'register')
            payload=await parse(request,RegisterInput)
            if isinstance(payload,JSONResponse):return payload
            from .request_workflow import begin_write
            begin_write(db)
            if db.get(LoginAccount,payload.email):raise HTTPException(409,'Không thể tạo tài khoản với email này. Nếu đã đăng ký, hãy đăng nhập hoặc dùng mã khôi phục.')
            db.add(LoginAccount(identity=payload.email,password_hash=password_hash(payload.password)));db.flush()
            profile=ParentProfile(identity=payload.email,full_name=payload.full_name,phone=payload.phone,relationship=payload.relationship,consented_at=utc_now())
            code=issue_recovery(profile);db.add(profile)
            change(db,actor=payload.email,owner=payload.email,action='parent_registered',entity='account',entity_id=payload.email,old={},new={**parent_profile(profile),'credential_revision':1,'recovery_revision':profile.recovery_revision,'consent':'privacy-v1'})
            db.commit()
            return {'created':True,'email':payload.email,'recovery_code':code,'login_url':'/login'}

    @app.post('/auth/recover')
    async def recover(request:Request):
        public_csrf(request)
        with factory() as db:
            rate(db,request,'recover')
            payload=await parse(request,RecoverInput)
            if isinstance(payload,JSONResponse):return payload
            from .request_workflow import begin_write
            begin_write(db)
            profile=db.get(ParentProfile,payload.email)
            if not profile or not profile.recovery_hash or not hmac.compare_digest(profile.recovery_hash,digest(payload.recovery_code)):raise HTTPException(401,'Email hoặc mã khôi phục không đúng, hoặc mã đã được dùng.')
            account=db.get(LoginAccount,payload.email)
            previous={'credential_revision':account.credential_revision,'recovery_revision':profile.recovery_revision,'totp_enabled':bool(profile.totp_secret)}
            profile.totp_secret=None;profile.totp_pending=None;profile.totp_pending_until=None;profile.totp_last_counter=-1
            account.password_hash=password_hash(payload.new_password);account.credential_revision+=1
            code=issue_recovery(profile)
            db.execute(delete(WebSession).where(WebSession.identity==payload.email))
            db.execute(delete(LoginAttempt).where(LoginAttempt.key==digest('account:'+payload.email)))
            change(db,actor=payload.email,owner=payload.email,action='parent_recovered',entity='account',entity_id=payload.email,old=previous,new={'credential_revision':account.credential_revision,'recovery_revision':profile.recovery_revision,'sessions_revoked':True,'totp_enabled':False})
            db.commit()
        response=JSONResponse({'recovered':True,'recovery_code':code,'login_url':'/login'})
        if request.state.identity==payload.email:response.delete_cookie('ogk_session')
        return response

    def own_profile(request,db):
        if request.state.role!='parent':raise HTTPException(403,'Chỉ phụ huynh quản lý được tài khoản của mình.')
        row=db.get(ParentProfile,request.state.identity)
        if not row:raise HTTPException(404,'Không tìm thấy thông tin phụ huynh.')
        return row

    def profile_payload(row):return {'email':row.identity,'full_name':row.full_name,'phone':row.phone,'relationship':row.relationship,'recovery_configured':bool(row.recovery_hash),'created_at':row.created_at.isoformat(),'email_verified':False}

    @app.get('/auth/profile')
    def get_profile(request:Request):
        with factory() as db:return profile_payload(own_profile(request,db))

    @app.put('/auth/profile')
    async def update_profile(request:Request):
        payload=await parse(request,ProfileInput)
        if isinstance(payload,JSONResponse):return payload
        with factory() as db:
            from .request_workflow import begin_write
            begin_write(db)
            row=own_profile(request,db)
            previous=parent_profile(row)
            if all(getattr(row,field)==getattr(payload,field) for field in ('full_name','phone','relationship')):return profile_payload(row)
            for field in ('full_name','phone','relationship'):setattr(row,field,getattr(payload,field))
            row.profile_revision+=1
            change(db,actor=row.identity,owner=row.identity,action='parent_profile_updated',entity='account',entity_id=row.identity,old=previous,new=parent_profile(row))
            db.commit();return profile_payload(row)

    @app.post('/auth/recovery-code')
    async def rotate_recovery(request:Request):
        payload=await parse(request,PasswordProof)
        if isinstance(payload,JSONResponse):return payload
        from .auth import verify
        with factory() as db:
            row=own_profile(request,db);rate(db,request,'rotate-recovery')
            from .request_workflow import begin_write
            begin_write(db);db.refresh(row)
            if not verify(payload.current_password,db.get(LoginAccount,row.identity).password_hash):raise HTTPException(401,'Mật khẩu hiện tại không đúng.')
            from .totp import login_totp
            if not login_totp(row,payload.totp_code,utc_now()):raise HTTPException(401,'Cần mã hai bước mới, chưa dùng, để tạo mã khôi phục khác.')
            previous=row.recovery_revision
            code=issue_recovery(row)
            change(db,actor=row.identity,owner=row.identity,action='recovery_code_rotated',entity='account',entity_id=row.identity,old={'recovery_revision':previous},new={'recovery_revision':row.recovery_revision})
            db.commit();return {'recovery_code':code}
