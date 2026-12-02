"""Family presence uses authenticated Agent signals, never browser page views."""
from datetime import timedelta
from fastapi import Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from .models import Child, Device, DeviceCredential, ChildRequest, UsageEvent, Policy, AuditLog, utc_now
from .models import FamilyTask

AVATARS={'cat':'🐱','dog':'🐶','rabbit':'🐰','panda':'🐼','bear':'🐻','fox':'🦊','robot':'🤖','astronaut':'🧑‍🚀'}


def presence(device,now=None):
    now=now or utc_now()
    if not device.last_seen_at:return {'online':False,'text':'Chưa kết nối Agent','activity':'unknown'}
    seconds=max(0,int((now-device.last_seen_at.replace(tzinfo=None)).total_seconds()))
    fresh=device.online and seconds<120
    if fresh:
        label={'active':'Đang sử dụng máy','idle':'Đang nghỉ hoặc máy đang khóa','unknown':'Đang kết nối'}[device.activity]
    elif seconds<60:label='Hoạt động vừa xong'
    elif seconds<3600:label=f'Hoạt động {seconds//60} phút trước'
    elif seconds<86400:label=f'Hoạt động {seconds//3600} giờ trước'
    else:label=f'Hoạt động {seconds//86400} ngày trước'
    return {'online':fresh,'text':label,'activity':device.activity if fresh else 'unknown'}


class AvatarInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    avatar:str


def install_family(app,get_db,get_child,used_today,policy_payload):
    @app.put('/api/children/{child_id}/avatar')
    def set_avatar(child_id:int,payload:AvatarInput,db=Depends(get_db)):
        child=get_child(db,child_id)
        if payload.avatar not in AVATARS:raise HTTPException(422,'Hãy chọn một avatar trong danh sách.')
        previous=child.avatar
        if previous==payload.avatar:return {'id':child.id,'avatar':child.avatar}
        child.avatar=payload.avatar
        from .audit import change
        change(db,actor='parent@ogk.local',action='avatar_updated',entity='child',entity_id=child_id,old={'avatar':previous},new={'avatar':child.avatar})
        db.commit();return {'id':child.id,'avatar':child.avatar}

    @app.get('/api/family')
    def family(db=Depends(get_db)):
        now=utc_now();children=list(db.scalars(select(Child).order_by(Child.id)))
        rows=[]
        for child in children:
            devices=list(db.scalars(select(Device).where(Device.child_id==child.id)))
            snapshots=[]
            for device in devices:
                state=presence(device,now)
                latest=db.scalar(select(UsageEvent).where(UsageEvent.device_id==device.id,UsageEvent.event_type.in_(['app_start','app_usage']),UsageEvent.occurred_at>=now-timedelta(seconds=120),UsageEvent.occurred_at<=now).order_by(UsageEvent.occurred_at.desc(),UsageEvent.id.desc()))
                app_name=latest.subject if state['online'] and state['activity']=='active' and latest else None
                snapshots.append({'id':device.id,'name':device.name,**state,'current_app':app_name,'last_seen_at':device.last_seen_at.isoformat()+'Z' if device.last_seen_at else None,'paired':bool(device.token_hash)})
            freshest=sorted(snapshots,key=lambda row:(row['online'],row['last_seen_at'] or ''),reverse=True)
            policy=db.scalar(select(Policy).where(Policy.child_id==child.id))
            used=used_today(db,child.id);snapshot=policy_payload(policy)
            rows.append({'id':child.id,'name':child.name,'avatar':child.avatar,'icon':AVATARS.get(child.avatar,'🐱'),'devices':snapshots,'status':freshest[0]['text'] if freshest else 'Chưa có thiết bị','online':any(row['online'] for row in snapshots),'used_seconds':used,'remaining_minutes':max(0,snapshot['effective_limit_minutes']-round(used/60))})
        pending=db.scalars(select(ChildRequest).where(ChildRequest.status=='pending').order_by(ChildRequest.created_at.desc(),ChildRequest.id.desc()).limit(100))
        requests=[{'id':row.id,'child_id':row.child_id,'kind':row.kind,'subject':row.subject,'requested_minutes':row.requested_minutes} for row in pending]
        waiting=db.scalars(select(FamilyTask).where(FamilyTask.status=='submitted').order_by(FamilyTask.created_at.desc()).limit(100))
        tasks=[{'id':row.id,'child_id':row.child_id,'title':row.title,'reward_minutes':row.reward_minutes} for row in waiting]
        return {'children':rows,'pending_requests':requests,'pending_tasks':tasks,'server_time':now.isoformat()+'Z'}
