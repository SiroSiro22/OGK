"""Bounded retention for the local demo database."""
from datetime import timedelta
from sqlalchemy import delete, select,update
from .models import UsageEvent, EventReceipt, ChildRequest, AuditLog, WebSession, LoginAttempt, PairingCode, DataDeletion, DiagnosticReceipt, utc_now
from .models import FamilyTask,AppGroupUsage,ParentProfile


def purge_expired(db, now=None):
    now = now or utc_now()
    cutoff = now - timedelta(days=90)
    old_events = select(UsageEvent.id).where(UsageEvent.occurred_at < cutoff)
    db.execute(delete(EventReceipt).where(EventReceipt.event_id.in_(old_events)))
    counts = {}
    for label, model, column in [('events',UsageEvent,UsageEvent.occurred_at),('requests',ChildRequest,ChildRequest.created_at),('audit',AuditLog,AuditLog.created_at)]:
        counts[label] = db.execute(delete(model).where(column < cutoff)).rowcount
    db.execute(delete(WebSession).where(WebSession.expires_at <= now))
    db.execute(delete(LoginAttempt).where(LoginAttempt.started_at < now-timedelta(minutes=30)))
    db.execute(delete(PairingCode).where(PairingCode.expires_at <= now))
    db.execute(delete(DataDeletion).where(DataDeletion.completed_at < cutoff))
    db.execute(delete(DiagnosticReceipt).where(DiagnosticReceipt.received_at < cutoff))
    db.execute(delete(FamilyTask).where(FamilyTask.created_at < cutoff))
    db.execute(delete(AppGroupUsage).where(AppGroupUsage.day < ((now+timedelta(hours=7)).date()-timedelta(days=89)).isoformat()))
    db.execute(update(ParentProfile).where(ParentProfile.totp_pending_until<now).values(totp_pending=None,totp_pending_until=None))
    db.commit()
    return counts
