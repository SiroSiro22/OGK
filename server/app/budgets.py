"""Cumulative per-device group counters; retries merge by max, never increment twice."""
import json
from datetime import date,timedelta
from fastapi import Depends,Header,HTTPException
from pydantic import BaseModel,ConfigDict,field_validator
from sqlalchemy import select
from .models import AppGroupUsage,Policy,utc_now
from .request_workflow import begin_write

GROUPS={'education':'Học tập','entertainment':'Giải trí','social':'Mạng xã hội','games':'Trò chơi','age_inappropriate':'Không phù hợp lứa tuổi','unclassified':'Chưa phân loại'}


def counters(db,child_id,day,device_id=None):
    rows=db.scalars(select(AppGroupUsage).where(AppGroupUsage.child_id==child_id,AppGroupUsage.day==day))
    totals={};own={}
    for row in rows:
        totals[row.group]=totals.get(row.group,0)+row.seconds
        if row.device_id==device_id:own[row.group]=row.seconds
    return {'totals':totals,'own':own}


class GroupSnapshot(BaseModel):
    model_config=ConfigDict(extra='forbid')
    day:str
    seconds:dict[str,int]

    @field_validator('day')
    @classmethod
    def valid_day(cls,value):
        if date.fromisoformat(value).isoformat()!=value:raise ValueError('Ngày không hợp lệ')
        return value

    @field_validator('seconds',mode='before')
    @classmethod
    def bounded_seconds(cls,value):
        if not isinstance(value,dict) or set(value)-set(GROUPS) or any(type(seconds) is not int or not 0<=seconds<=86400 for seconds in value.values()) or sum(value.values())>86400:raise ValueError('Counter phải là số giây nguyên, tổng tối đa 86400 giây mỗi thiết bị/ngày')
        return value


def install_budgets(app,get_db,get_child,authenticate_device):
    @app.post('/api/agent/budgets')
    def record(payload:GroupSnapshot,x_device_id:str=Header(),x_device_token:str=Header(),db=Depends(get_db)):
        begin_write(db);device=authenticate_device(db,x_device_id,x_device_token)
        today=(utc_now()+timedelta(hours=7)).date()
        if not today-timedelta(days=89)<=date.fromisoformat(payload.day)<=today:raise HTTPException(422,'Chỉ nhận counter trong 90 ngày và không nhận ngày tương lai')
        prior={row.group:row.seconds for row in db.scalars(select(AppGroupUsage).where(AppGroupUsage.device_id==device.id,AppGroupUsage.day==payload.day))}
        for group,seconds in payload.seconds.items():prior[group]=max(prior.get(group,0),seconds)
        if sum(prior.values())>86400:raise HTTPException(422,'Tổng counter sau merge vượt một ngày sử dụng')
        for group,seconds in payload.seconds.items():
            row=db.get(AppGroupUsage,(device.id,payload.day,group))
            if row:row.seconds=max(row.seconds,seconds)
            else:db.add(AppGroupUsage(device_id=device.id,child_id=device.child_id,day=payload.day,group=group,seconds=seconds))
        db.commit();return {'ok':True,'day':payload.day}

    @app.get('/api/children/{child_id}/budgets')
    def budgets(child_id:int,db=Depends(get_db)):
        get_child(db,child_id);policy=db.scalar(select(Policy).where(Policy.child_id==child_id))
        day=(utc_now()+timedelta(hours=7)).date().isoformat()
        return {'day':day,'labels':GROUPS,'limits':json.loads(policy.application_budgets_json or '{}'),'used_seconds':counters(db,child_id,day)['totals']}
