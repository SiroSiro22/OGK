from __future__ import annotations

import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, StrictBool, field_validator, model_validator
from pydantic import ConfigDict


TIME_PATTERN = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")


class ApplicationRule(BaseModel):
    group: Literal['education','entertainment','social','games','age_inappropriate','unclassified'] = 'unclassified'
    name: str = Field(min_length=1,max_length=128)
    sha256: str = Field(pattern=r'^[a-fA-F0-9]{64}$')
    action: Literal['allow','block']
    reason: str = Field(min_length=3,max_length=250)

    @field_validator('sha256')
    @classmethod
    def lowercase_hash(cls,value): return value.lower()

    @field_validator('name','reason')
    @classmethod
    def nonblank(cls,value):
        value=value.strip()
        if not value: raise ValueError('Không để trống tên/lý do')
        return value


class PolicyUpdate(BaseModel):
    application_budgets: dict[str,int|None] | None = None

    @field_validator('application_budgets',mode='before')
    @classmethod
    def group_limits(cls,value):
        groups={'education','entertainment','social','games','age_inappropriate','unclassified'}
        if value is not None and (not isinstance(value,dict) or set(value)-groups or any(limit is not None and (type(limit) is not int or not 1<=limit<=1440) for limit in value.values())):
            raise ValueError('Ngân sách nhóm phải là 1–1440 phút hoặc null (không giới hạn riêng)')
        return value
    expected_version: int | None = Field(default=None,ge=1)
    safe_search: StrictBool | None = None
    category_actions: dict[str,Literal['allow','block']] | None = None

    @field_validator('category_actions')
    @classmethod
    def known_categories(cls,value):
        if value is not None and set(value)-{'education','entertainment','social','games','age_inappropriate','unclassified'}:
            raise ValueError('Nhóm miền không hợp lệ')
        return value
    application_rules: list[ApplicationRule] | None = Field(default=None,max_length=100)
    daily_limit_minutes: int = Field(ge=1, le=1440)
    weekend_limit_minutes: int | None = Field(default=None, ge=1, le=1440)
    weekly_slots: list[list[StrictBool]] | None = None

    @field_validator("weekly_slots")
    @classmethod
    def valid_slots(cls, value):
        if value is not None and (len(value) != 7 or any(len(day) != 48 for day in value)):
            raise ValueError("Lịch phải có 7 ngày, mỗi ngày 48 ô nửa giờ")
        return value
    warning_minutes: int = Field(ge=1, le=120)
    allowed_start: str
    allowed_end: str
    blocked_apps: list[str] = Field(default_factory=list, max_length=100)
    blocked_domains: list[str] = Field(default_factory=list, max_length=300)
    safe_domains: list[str] = Field(default_factory=list, max_length=100)

    @field_validator("allowed_start", "allowed_end")
    @classmethod
    def valid_time(cls, value: str) -> str:
        if not TIME_PATTERN.match(value):
            raise ValueError("Thời gian phải theo định dạng HH:MM")
        return value

    @field_validator("blocked_apps", "blocked_domains", "safe_domains")
    @classmethod
    def normalize_items(cls, values: list[str], info) -> list[str]:
        normalized: list[str] = []
        for value in values:
            item = value.strip().lower()
            if info.field_name != 'blocked_apps' and item:
                try: item=item.rstrip('.').encode('idna').decode('ascii')
                except UnicodeError: raise ValueError('Hostname không hợp lệ')
                if len(item)>253 or '.' not in item or any(not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',label) for label in item.split('.')):
                    raise ValueError('Chỉ nhập hostname, không nhập URL/path/wildcard')
            if item and item not in normalized:
                normalized.append(item[:128] if info.field_name=='blocked_apps' else item)
        return normalized

    @model_validator(mode="after")
    def safe_domains_win(self) -> "PolicyUpdate":
        self.blocked_domains = [d for d in self.blocked_domains if d not in self.safe_domains]
        return self


def normalize_request_subject(subject,target_type=None):
    subject=subject.strip().lower()
    target_type=target_type or ('application' if subject.endswith('.exe') else 'domain')
    if target_type=='application':
        if len(subject)>128 or not re.fullmatch(r'[^\\/:*?"<>|\r\n]+\.exe',subject):
            raise ValueError('Nhập tên tệp ứng dụng .exe, không nhập đường dẫn')
        return subject,target_type
    try:subject=subject.rstrip('.').encode('idna').decode('ascii')
    except UnicodeError:raise ValueError('Tên miền không hợp lệ')
    if len(subject)>253 or '.' not in subject or any(not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',label) for label in subject.split('.')):
        raise ValueError('Chỉ nhập tên miền, ví dụ games.example; không nhập URL, đường dẫn hoặc wildcard')
    import ipaddress
    try:ipaddress.ip_address(subject)
    except ValueError:return subject,target_type
    raise ValueError('Nhập tên miền, không nhập địa chỉ IP')


class RequestCreate(BaseModel):
    kind: Literal["extra_time", "wrong_block"]
    requested_minutes: int = Field(default=0, ge=0, le=180)
    subject: str = Field(default="", max_length=253)
    target_type: Literal['domain','application'] | None = None
    client_request_id: str | None = Field(default=None,min_length=16,max_length=80,pattern=r'^[A-Za-z0-9_-]+$')
    reason: str = Field(min_length=3, max_length=500)

    @model_validator(mode="after")
    def validate_kind_fields(self) -> "RequestCreate":
        self.reason=self.reason.strip()
        if len(self.reason)<3:raise ValueError('Lý do cần ít nhất 3 ký tự, không chỉ khoảng trắng')
        if self.kind == "extra_time" and self.requested_minutes < 5:
            raise ValueError("Yêu cầu thêm giờ phải từ 5 phút")
        if self.kind=='extra_time':
            if self.subject.strip() or self.target_type:raise ValueError('Yêu cầu thêm giờ không nhận ứng dụng hoặc tên miền')
            self.subject=''
        else:
            if self.requested_minutes:raise ValueError('Báo chặn nhầm không cộng số phút')
            self.subject,self.target_type=normalize_request_subject(self.subject,self.target_type)
        return self


class RequestDecision(BaseModel):
    decision: Literal["approved", "denied"]
    response: str = Field(default="", max_length=500)
    application_sha256: str | None = Field(default=None,pattern=r'^[a-fA-F0-9]{64}$')
    apply_to_child_ids: list[int] = Field(default_factory=list,max_length=50)

    @model_validator(mode='after')
    def canonical(self):
        self.response=self.response.strip()
        if self.application_sha256:self.application_sha256=self.application_sha256.lower()
        if any(value<=0 for value in self.apply_to_child_ids):raise ValueError('Mã hồ sơ không hợp lệ')
        self.apply_to_child_ids=sorted(set(self.apply_to_child_ids))
        return self


class AgentEvent(BaseModel):
    idempotency_key: str = Field(min_length=16, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")
    event_type: Literal["app_usage", "policy_notice", "agent_started", "blocked_app", "domain_query", "blocked_domain"]
    subject: str = Field(min_length=1, max_length=128)
    duration_sec: int = Field(default=0, ge=0, le=3600)
    occurred_at: datetime | None = None

    @model_validator(mode='after')
    def minimal_app_subject(self):
        if self.event_type in ('app_usage','blocked_app') and any(character in self.subject for character in ('/','\\',':','\n','\r')):
            raise ValueError('Sự kiện ứng dụng chỉ nhận tên file, không nhận đường dẫn hoặc nội dung')
        if self.event_type in ('domain_query','blocked_domain') and not re.fullmatch(r'[a-z0-9-]+\.[a-z0-9-]+',self.subject):
            raise ValueError('Sự kiện DNS chỉ nhận miền rút gọn hai nhãn')
        return self


class Heartbeat(BaseModel):
    activity: Literal['active','idle','unknown'] = 'unknown'
    agent_version: str = Field(default="0.1.0", max_length=32)
    status: Literal["online", "degraded"] = "online"
    used_seconds_today: int = Field(default=0,ge=0,le=172800)
    policy_version: int = Field(default=0,ge=0)


class EnrollmentIn(BaseModel):
    code: str = Field(pattern=r'^[A-Z2-9]{8}$')
    fingerprint: str = Field(default='',pattern=r'^([a-f0-9]{64})?$')


class RefreshIn(BaseModel):
    device_id:str=Field(min_length=1,max_length=64)
    refresh_token:str=Field(min_length=32,max_length=128)


class CommandIn(BaseModel):
    idempotency_key:str=Field(min_length=16,max_length=80,pattern=r'^[A-Za-z0-9_-]+$')
    kind:Literal['lock','unlock','add_time']
    reason:str=Field(min_length=3,max_length=250)


class CommandAck(BaseModel):
    status:Literal['applied','preview','failed']


class ChildCreate(BaseModel):
    avatar: Literal['cat','dog','rabbit','panda','bear','fox','robot','astronaut'] = 'cat'
    name:str=Field(min_length=1,max_length=80)
    age:int=Field(ge=6,le=17)
    pin:str=Field(pattern=r'^\d{4,12}$')

    @field_validator('name')
    @classmethod
    def real_name(cls,value):
        if not value.strip(): raise ValueError('Cần nhập tên hồ sơ')
        return value.strip()


class DeviceCreate(BaseModel):
    name:str=Field(min_length=1,max_length=120)


class PinReset(BaseModel):
    pin:str=Field(pattern=r'^\d{4,12}$')


class BusinessEvent(BaseModel):
    model_config=ConfigDict(extra='forbid')
    ts:datetime
    device_id:str=Field(min_length=1,max_length=64)
    child_id:int=Field(gt=0)
    type:Literal['app_start','app_stop','domain_query','blocked_app','blocked_domain','quota_warning','locked','unlock_request','override_granted']
    subject:str=Field(max_length=128)
    duration_sec:int=Field(ge=0,le=3600)
    policy_id:int|None

    @model_validator(mode='after')
    def minimal(self):
        if self.ts.tzinfo is None: raise ValueError('Timestamp must include timezone')
        if any(character in self.subject for character in ('/','\\',':','\n','\r')): raise ValueError('Subject must not contain path, URL or content')
        if self.type!='app_stop' and self.duration_sec!=0: raise ValueError('Only app_stop carries active-time spans')
        if self.type in ('domain_query','blocked_domain') and not re.fullmatch(r'[a-z0-9-]+\.[a-z0-9-]+',self.subject):raise ValueError('DNS subject must be a coarse two-label name')
        return self


class EventEnvelope(BaseModel):
    model_config=ConfigDict(extra='forbid')
    idempotency_key:str=Field(min_length=16,max_length=80,pattern=r'^[A-Za-z0-9_-]+$')
    event:BusinessEvent


class EventBatch(BaseModel):
    model_config=ConfigDict(extra='forbid')
    items:list[EventEnvelope]=Field(min_length=1,max_length=50)


class DiagnosticIn(BaseModel):
    model_config=ConfigDict(extra='forbid')
    idempotency_key:str=Field(min_length=16,max_length=80,pattern=r'^[A-Za-z0-9_-]+$')
    kind:Literal['agent_started','preview_notice','clock_rollback']
    subject:str=Field(default='',max_length=128)

    @model_validator(mode='after')
    def limited(self):
        if self.kind=='agent_started':
            if not re.fullmatch(r'ogk-agent/[a-zA-Z0-9._-]{1,32}',self.subject): raise ValueError('Invalid agent version')
        elif any(character in self.subject for character in ('/','\\',':','\n','\r')): raise ValueError('Invalid diagnostic subject')
        return self

