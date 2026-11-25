"""Request provenance shared with synchronous SQLAlchemy handlers via ContextVar."""
from contextvars import ContextVar
from sqlalchemy import event
from sqlalchemy.orm import Session

source_ip=ContextVar('ogk_audit_source_ip',default='local-operator')


@event.listens_for(Session,'before_flush')
def attach_provenance(session,*_):
    from .models import AuditLog
    for row in session.new:
        if isinstance(row,AuditLog) and not row.source_ip:
            row.source_ip=source_ip.get()
