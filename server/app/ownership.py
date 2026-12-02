"""Household isolation at the query layer, including get(), aggregates and lists."""
from sqlalchemy import event,select
from sqlalchemy.orm import Session,with_loader_criteria
from .models import Child,Device,Policy,UsageEvent,ChildRequest,AuditLog,DataDeletion,DeviceCommand,ParentProfile
from .models import FamilyTask,AppGroupUsage


@event.listens_for(Session,'do_orm_execute')
def isolate_household(state):
    if not state.is_select or state.execution_options.get('ogk_unscoped'):return
    role=state.session.info.get('role')
    if role not in ('parent','child'):return
    owner=state.session.info.get('identity') if role=='parent' else state.session.info.get('parent_identity')
    owner=owner or ('parent@ogk.local' if role=='parent' else '')
    if role=='child':condition=Child.id==state.session.info.get('child_id')
    else:condition=Child.parent_identity==owner
    children=select(Child.id).where(condition)
    devices=select(Device.id).where(Device.child_id.in_(children))
    options=[with_loader_criteria(Child,condition,include_aliases=True)]
    for model in (Device,Policy,UsageEvent,ChildRequest,FamilyTask,AppGroupUsage):options.append(with_loader_criteria(model,model.child_id.in_(children),include_aliases=True))
    options.extend([with_loader_criteria(DeviceCommand,DeviceCommand.device_id.in_(devices),include_aliases=True),with_loader_criteria(AuditLog,AuditLog.owner_identity==owner,include_aliases=True),with_loader_criteria(DataDeletion,DataDeletion.owner_identity==owner,include_aliases=True),with_loader_criteria(ParentProfile,ParentProfile.identity==owner,include_aliases=True)])
    state.statement=state.statement.options(*options)
