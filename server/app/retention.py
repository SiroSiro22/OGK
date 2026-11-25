"""Bounded retention for the local demo database."""
from datetime import timedelta
from sqlalchemy import delete, select
from .models import UsageEvent, EventReceipt, ChildRequest, AuditLog, WebSession, LoginAttempt, PairingCode, DataDeletion, DiagnosticReceipt, utc_now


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
    db.commit()
    return counts
