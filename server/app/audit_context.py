"""Request provenance shared with synchronous SQLAlchemy handlers via ContextVar."""
from contextvars import ContextVar
from sqlalchemy import event
from sqlalchemy.orm import Session

source_ip=ContextVar('ogk_audit_source_ip',default='local-operator')
identity=ContextVar('ogk_request_identity',default='')
household=ContextVar('ogk_request_household',default='')


@event.listens_for(Session,'before_flush')
def attach_provenance(session,*_):
    from .models import AuditLog,Policy,Child,Device,ChildRequest,FamilyTask
    from sqlalchemy import select
    current=identity.get()
    for row in session.new:
        if isinstance(row,AuditLog):
            if not row.source_ip:row.source_ip=source_ip.get()
            owner=household.get() or session.info.get('identity')
            if row.actor in ('parent@ogk.local','parent-lab') and current and not current.startswith('child:'):row.actor=current
            child_id=None
            if row.entity=='child' and str(row.entity_id).isdigit():child_id=int(row.entity_id)
            elif row.entity in ('device','policy','request','task'):
                model={'device':Device,'policy':Policy,'request':ChildRequest,'task':FamilyTask}[row.entity]
                query=select(model.child_id).where(model.id==row.entity_id).execution_options(ogk_unscoped=True)
                child_id=session.scalar(query)
            if child_id is not None:owner=session.scalar(select(Child.parent_identity).where(Child.id==child_id).execution_options(ogk_unscoped=True)) or owner
            if not row.owner_identity:row.owner_identity=owner or 'parent@ogk.local'
    for row in (*session.new,*session.dirty):
        if isinstance(row,Policy) and current and not current.startswith('child:') and current!='admin@ogk.local':row.updated_by=current
