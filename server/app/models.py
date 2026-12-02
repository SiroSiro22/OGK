from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from .storage_crypto import EncryptedText


def utc_now() -> datetime:
    # SQLite stores a timezone-naive value. All server timestamps are UTC.
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class AppSetting(Base):
    __tablename__='app_settings'
    key: Mapped[str]=mapped_column(String(64),primary_key=True)
    value: Mapped[str]=mapped_column(Text)


class DataDeletion(Base):
    __tablename__='data_deletions'
    id: Mapped[str]=mapped_column(String(64),primary_key=True)
    owner_identity: Mapped[str]=mapped_column(String(254),default='parent@ogk.local',index=True)
    device_id: Mapped[str]=mapped_column(String(64),index=True)
    token_hash: Mapped[str]=mapped_column(String(64))
    requested_at: Mapped[datetime]=mapped_column(DateTime,default=utc_now)
    completed_at: Mapped[datetime | None]=mapped_column(DateTime,nullable=True)


class DiagnosticReceipt(Base):
    __tablename__='diagnostic_receipts'
    device_id: Mapped[str]=mapped_column(String(64),primary_key=True)
    key: Mapped[str]=mapped_column(String(80),primary_key=True)
    payload_hash: Mapped[str]=mapped_column(String(64))
    received_at: Mapped[datetime]=mapped_column(DateTime,default=utc_now)


class LoginAccount(Base):
    __tablename__ = "login_accounts"
    identity: Mapped[str] = mapped_column(String(254), primary_key=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    credential_revision: Mapped[int] = mapped_column(Integer,default=1)


class ParentProfile(Base):
    __tablename__='parent_profiles'
    identity: Mapped[str]=mapped_column(ForeignKey('login_accounts.identity'),primary_key=True)
    full_name: Mapped[str]=mapped_column(EncryptedText('parent_profiles.full_name'))
    phone: Mapped[str]=mapped_column(EncryptedText('parent_profiles.phone'),default='')
    relationship: Mapped[str]=mapped_column(String(16),default='guardian')
    recovery_hash: Mapped[str]=mapped_column(String(64),default='')
    recovery_revision: Mapped[int]=mapped_column(Integer,default=0)
    profile_revision: Mapped[int]=mapped_column(Integer,default=1)
    totp_secret: Mapped[str | None]=mapped_column(EncryptedText('parent_profiles.totp_secret'),nullable=True)
    totp_pending: Mapped[str | None]=mapped_column(EncryptedText('parent_profiles.totp_pending'),nullable=True)
    totp_pending_until: Mapped[datetime | None]=mapped_column(DateTime,nullable=True)
    totp_last_counter: Mapped[int]=mapped_column(Integer,default=-1)
    created_at: Mapped[datetime]=mapped_column(DateTime,default=utc_now)
    consented_at: Mapped[datetime|None]=mapped_column(DateTime,nullable=True)


class PairingCode(Base):
    __tablename__ = 'pairing_codes'
    code_hash: Mapped[str] = mapped_column(String(64),primary_key=True)
    device_id: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used_at: Mapped[datetime | None] = mapped_column(DateTime,nullable=True)


class WebSession(Base):
    __tablename__ = "web_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    role: Mapped[str] = mapped_column(String(16))
    identity: Mapped[str] = mapped_column(String(254),default='')
    child_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)


class LoginAttempt(Base):
    __tablename__ = "login_attempts"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    failures: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Child(Base):
    __tablename__ = "children"

    id: Mapped[int] = mapped_column(primary_key=True)
    parent_identity: Mapped[str] = mapped_column(String(254),default='parent@ogk.local',index=True)
    avatar: Mapped[str] = mapped_column(String(16),default='cat')
    profile_revision: Mapped[int] = mapped_column(Integer, default=1)
    name: Mapped[str] = mapped_column(EncryptedText('children.name'))
    age: Mapped[int] = mapped_column(Integer, default=11)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    device: Mapped[list["Device"]] = relationship(back_populates="child", cascade="all, delete-orphan")
    policy: Mapped["Policy"] = relationship(back_populates="child", cascade="all, delete-orphan")


class Device(Base):
    __tablename__ = "devices"
    fingerprint_hash: Mapped[str] = mapped_column(String(64),default='')
    profile_revision: Mapped[int] = mapped_column(Integer, default=1)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id"), index=True)
    name: Mapped[str] = mapped_column(EncryptedText('devices.name'))
    token_hash: Mapped[str] = mapped_column(String(64))
    deletion_token_hash: Mapped[str] = mapped_column(String(64),default='')
    credential_revision: Mapped[int] = mapped_column(Integer,default=0)
    online: Mapped[bool] = mapped_column(Boolean, default=False)
    activity: Mapped[str] = mapped_column(String(16),default='unknown')
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    child: Mapped[Child] = relationship(back_populates="device")


class DeviceCredential(Base):
    __tablename__='device_credentials'
    device_id: Mapped[str]=mapped_column(ForeignKey('devices.id',ondelete='CASCADE'),primary_key=True)
    access_expires: Mapped[datetime]=mapped_column(DateTime)
    refresh_hash: Mapped[str]=mapped_column(String(64))
    refresh_expires: Mapped[datetime]=mapped_column(DateTime)


class DeviceCommand(Base):
    __tablename__='device_commands'
    id: Mapped[str]=mapped_column(String(80),primary_key=True)
    device_id: Mapped[str]=mapped_column(ForeignKey('devices.id',ondelete='CASCADE'),index=True)
    kind: Mapped[str]=mapped_column(String(16))
    reason: Mapped[str]=mapped_column(EncryptedText('device_commands.reason'))
    status: Mapped[str]=mapped_column(String(16),default='pending')
    created_at: Mapped[datetime]=mapped_column(DateTime,default=utc_now)
    expires_at: Mapped[datetime]=mapped_column(DateTime)
    acknowledged_at: Mapped[datetime|None]=mapped_column(DateTime,nullable=True)


class Policy(Base):
    __tablename__ = "policies"

    id: Mapped[int] = mapped_column(primary_key=True)
    updated_by: Mapped[str] = mapped_column(String(254),default='parent@ogk.local')
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id"), unique=True, index=True)
    daily_limit_minutes: Mapped[int] = mapped_column(Integer, default=120)
    weekend_limit_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    weekly_slots_json: Mapped[str] = mapped_column(EncryptedText('policies.weekly_slots_json'), default="")
    version: Mapped[int] = mapped_column(Integer, default=1)
    application_rules_json: Mapped[str] = mapped_column(EncryptedText('policies.application_rules_json'),default='[]')
    dns_options_json: Mapped[str] = mapped_column(EncryptedText('policies.dns_options_json'),default='{}')
    application_budgets_json: Mapped[str] = mapped_column(EncryptedText('policies.application_budgets_json'),default='{}')
    warning_minutes: Mapped[int] = mapped_column(Integer, default=15)
    allowed_start: Mapped[str] = mapped_column(String(5), default="06:00")
    allowed_end: Mapped[str] = mapped_column(String(5), default="22:00")
    blocked_apps_json: Mapped[str] = mapped_column(EncryptedText('policies.blocked_apps_json'), default="[]")
    blocked_domains_json: Mapped[str] = mapped_column(EncryptedText('policies.blocked_domains_json'), default="[]")
    safe_domains_json: Mapped[str] = mapped_column(EncryptedText('policies.safe_domains_json'), default="[]")
    extra_minutes_today: Mapped[int] = mapped_column(Integer, default=0)
    extra_minutes_date: Mapped[str] = mapped_column(String(10), default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    child: Mapped[Child] = relationship(back_populates="policy")


class UsageEvent(Base):
    __tablename__ = "usage_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id"), index=True)
    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id"), index=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    event_type: Mapped[str] = mapped_column(String(40))
    subject: Mapped[str] = mapped_column(EncryptedText('usage_events.subject'))
    duration_sec: Mapped[int] = mapped_column(Integer, default=0)
    policy_id: Mapped[int | None] = mapped_column(ForeignKey("policies.id"), nullable=True)


class EventReceipt(Base):
    __tablename__ = "event_receipts"
    device_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    idempotency_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    payload_hash: Mapped[str] = mapped_column(String(64))
    event_id: Mapped[int] = mapped_column(ForeignKey("usage_events.id"), unique=True)


class ChildRequest(Base):
    __tablename__ = "child_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id"), index=True)
    kind: Mapped[str] = mapped_column(String(32))
    requested_minutes: Mapped[int] = mapped_column(Integer, default=0)
    subject: Mapped[str] = mapped_column(EncryptedText('child_requests.subject'), default="")
    target_type: Mapped[str] = mapped_column(String(16),default='')
    resolution_json: Mapped[str] = mapped_column(EncryptedText('child_requests.resolution_json'),default='{}')
    decision_fingerprint: Mapped[str] = mapped_column(String(64),default='')
    reason: Mapped[str] = mapped_column(EncryptedText('child_requests.reason'))
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    parent_response: Mapped[str] = mapped_column(EncryptedText('child_requests.parent_response'), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RequestSubmission(Base):
    __tablename__='request_submissions'
    child_id: Mapped[int]=mapped_column(ForeignKey('children.id',ondelete='CASCADE'),primary_key=True)
    key: Mapped[str]=mapped_column(String(80),primary_key=True)
    request_id: Mapped[int]=mapped_column(ForeignKey('child_requests.id',ondelete='CASCADE'),index=True)
    payload_hash: Mapped[str]=mapped_column(String(64))


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_identity: Mapped[str] = mapped_column(String(254),default='parent@ogk.local',index=True)
    actor: Mapped[str] = mapped_column(EncryptedText('audit_logs.actor'))
    source_ip: Mapped[str] = mapped_column(EncryptedText('audit_logs.source_ip'),default='local-operator')
    action: Mapped[str] = mapped_column(String(80))
    entity: Mapped[str] = mapped_column(String(80))
    entity_id: Mapped[str] = mapped_column(String(80))
    old_value_json: Mapped[str] = mapped_column(EncryptedText('audit_logs.old_value_json'), default="{}")
    new_value_json: Mapped[str] = mapped_column(EncryptedText('audit_logs.new_value_json'), default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)


class FamilyTask(Base):
    __tablename__ = 'family_tasks'
    __table_args__ = {'sqlite_autoincrement':True}
    id: Mapped[int] = mapped_column(primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey('children.id',ondelete='CASCADE'),index=True)
    title: Mapped[str] = mapped_column(EncryptedText('family_tasks.title'))
    description: Mapped[str] = mapped_column(EncryptedText('family_tasks.description'),default='')
    reward_minutes: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16),default='assigned')
    child_note: Mapped[str] = mapped_column(EncryptedText('family_tasks.child_note'),default='')
    parent_response: Mapped[str] = mapped_column(EncryptedText('family_tasks.parent_response'),default='')
    created_at: Mapped[datetime] = mapped_column(DateTime,default=utc_now)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime,nullable=True)
    create_key: Mapped[str] = mapped_column(String(80),unique=True)


class AppGroupUsage(Base):
    __tablename__ = 'app_group_usage'
    device_id: Mapped[str] = mapped_column(ForeignKey('devices.id',ondelete='CASCADE'),primary_key=True)
    day: Mapped[str] = mapped_column(String(10),primary_key=True)
    group: Mapped[str] = mapped_column(String(32),primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey('children.id',ondelete='CASCADE'),index=True)
    seconds: Mapped[int] = mapped_column(Integer,default=0)

