"""Transparent tasks and parent-approved, exactly-once time rewards."""
import hashlib
from typing import Literal
from fastapi import Depends,HTTPException,Request,Query
from pydantic import BaseModel,ConfigDict,Field
from sqlalchemy import select,func
from .models import FamilyTask,Policy,utc_now
from .request_workflow import begin_write
from .audit import change


class NewTask(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    title:str=Field(min_length=1,max_length=100)
    description:str=Field(default='',max_length=500)
    reward_minutes:int=Field(ge=5,le=120,strict=True)
    idempotency_key:str=Field(min_length=16,max_length=80,pattern=r'^[a-zA-Z0-9_-]+$')


class TaskAction(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    action:Literal['submit','approve','reject','cancel']
    note:str=Field(default='',max_length=500)


def task_payload(row):
    return {key:getattr(row,key) for key in ('id','child_id','title','description','reward_minutes','status','child_note','parent_response')}|{'created_at':row.created_at.isoformat()+'Z','decided_at':row.decided_at.isoformat()+'Z' if row.decided_at else None}


def install_tasks(app,get_db,get_child,today_key,policy_payload,record_event):
    @app.get('/api/children/{child_id}/tasks')
    def tasks(child_id:int,limit:int=Query(20,ge=1,le=50),offset:int=Query(0,ge=0),db=Depends(get_db)):
        get_child(db,child_id)
        rows=db.scalars(select(FamilyTask).where(FamilyTask.child_id==child_id).order_by(FamilyTask.status.in_(['assigned','submitted','rejected']).desc(),FamilyTask.created_at.desc(),FamilyTask.id.desc()).offset(offset).limit(limit))
        return {'items':[task_payload(row) for row in rows],'total_count':db.scalar(select(func.count()).select_from(FamilyTask).where(FamilyTask.child_id==child_id)),'pending_count':db.scalar(select(func.count()).select_from(FamilyTask).where(FamilyTask.child_id==child_id,FamilyTask.status=='submitted'))}

    @app.post('/api/children/{child_id}/tasks',status_code=201)
    def create_task(child_id:int,payload:NewTask,request:Request,db=Depends(get_db)):
        if request.state.role!='parent':raise HTTPException(403,'Chỉ phụ huynh được giao nhiệm vụ')
        begin_write(db);get_child(db,child_id)
        key=hashlib.sha256((request.state.identity+':'+payload.idempotency_key).encode()).hexdigest()
        existing=db.scalar(select(FamilyTask).where(FamilyTask.create_key==key))
        if existing:
            if (existing.child_id,existing.title,existing.description,existing.reward_minutes)!=(child_id,payload.title,payload.description,payload.reward_minutes):raise HTTPException(409,'Mã gửi đã được dùng cho nhiệm vụ khác')
            return {**task_payload(existing),'duplicate':True}
        row=FamilyTask(child_id=child_id,title=payload.title,description=payload.description,reward_minutes=payload.reward_minutes,create_key=key)
        db.add(row);db.flush()
        change(db,actor=request.state.identity,action='task_created',entity='task',entity_id=row.id,old={},new=task_payload(row))
        db.commit();return {**task_payload(row),'duplicate':False}

    @app.post('/api/children/{child_id}/tasks/{task_id}')
    def task_action(child_id:int,task_id:int,payload:TaskAction,request:Request,db=Depends(get_db)):
        begin_write(db);get_child(db,child_id)
        row=db.scalar(select(FamilyTask).where(FamilyTask.id==task_id,FamilyTask.child_id==child_id))
        if not row:raise HTTPException(404,'Không tìm thấy nhiệm vụ')
        target={'submit':'submitted','approve':'approved','reject':'rejected','cancel':'cancelled'}[payload.action]
        if payload.action!='submit' and request.state.role!='parent':raise HTTPException(403,'Chỉ phụ huynh được quyết định thưởng')
        if payload.action=='submit' and request.state.role!='child':raise HTTPException(403,'Trẻ đánh dấu nhiệm vụ đã làm xong')
        if row.status==target:return {**task_payload(row),'duplicate':True}
        allowed={'submit':{'assigned','rejected'},'approve':{'submitted'},'reject':{'submitted'},'cancel':{'assigned','submitted','rejected'}}[payload.action]
        if row.status not in allowed:raise HTTPException(409,'Nhiệm vụ đã thay đổi. Tải bản mới trước khi thao tác.')
        before=task_payload(row)
        if payload.action=='submit':row.child_note=payload.note
        else:row.parent_response=payload.note
        if payload.action=='approve':
            from .main import extra_minutes
            policy=db.scalar(select(Policy).where(Policy.child_id==child_id))
            old=policy_payload(policy)
            if extra_minutes(policy)+row.reward_minutes>1440:raise HTTPException(409,'Tổng giờ cộng hôm nay vượt giới hạn')
            policy.extra_minutes_today=extra_minutes(policy)+row.reward_minutes;policy.extra_minutes_date=today_key()
            policy.version+=1;policy.updated_by=request.state.identity;policy.updated_at=utc_now()
            change(db,actor=request.state.identity,action='task_reward_granted',entity='policy',entity_id=policy.id,old=old,new=policy_payload(policy))
            record_event(db,child_id,'override_granted','task-reward-'+str(row.id))
        row.status=target
        if payload.action!='submit':row.decided_at=utc_now()
        change(db,actor=request.state.identity,action='task_'+target,entity='task',entity_id=row.id,old=before,new=task_payload(row))
        db.commit();return {**task_payload(row),'duplicate':False}
