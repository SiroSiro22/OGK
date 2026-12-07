"""One report/audit source for parents and children, with bounded ranges/pagination."""
import csv
import io
import json
from datetime import timedelta
from fastapi import Depends,Query,HTTPException
from fastapi.responses import Response
from sqlalchemy import select,func,or_,and_
from .models import UsageEvent,AuditLog,Policy,Device,ChildRequest,FamilyTask,utc_now


def _csv_safe(value):
    text = str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def install_reports(app,get_db,get_child):
    @app.get('/api/children/{child_id}/report')
    def report(child_id:int,period_days:int=Query(7),db=Depends(get_db)):
        get_child(db,child_id)
        if period_days not in (1,7,28,84):raise HTTPException(422,'Chọn phạm vi 1, 7, 28 hoặc 84 ngày')
        local=utc_now()+timedelta(hours=7)
        first=local.date()-timedelta(days=period_days-1)
        start=local.replace(hour=0,minute=0,second=0,microsecond=0)-timedelta(hours=7,days=period_days-1)
        rows=db.scalars(select(UsageEvent).where(UsageEvent.child_id==child_id,UsageEvent.occurred_at>=start,UsageEvent.occurred_at<start+timedelta(days=period_days)))
        daily=[0]*period_days;apps={};domains={};blocked=0
        for row in rows:
            if row.event_type=='app_usage':
                daily[(row.occurred_at-start).days]+=row.duration_sec
                apps[row.subject]=apps.get(row.subject,0)+row.duration_sec
            if row.event_type in ('domain_query','blocked_domain'):domains[row.subject]=domains.get(row.subject,0)+1
            if row.event_type in ('blocked_app','blocked_domain'):blocked+=1
        weeks={}
        days=[]
        for index,seconds in enumerate(daily):
            date=first+timedelta(days=index);monday=date-timedelta(days=date.weekday())
            key=monday.isoformat()
            if key not in weeks:weeks[key]={'week_start':key,'from':date.isoformat(),'to':date.isoformat(),'duration_sec':0}
            weeks[key]['to']=date.isoformat();weeks[key]['duration_sec']+=seconds
            days.append({'date':date.isoformat(),'duration_sec':seconds})
        return {'timezone':'UTC+07:00','period_days':period_days,'days':days,'weeks':list(weeks.values()),'total_seconds':sum(daily),'top_apps':[{'name':name,'duration_sec':seconds} for name,seconds in sorted(apps.items(),key=lambda item:item[1],reverse=True)[:10]],'top_domains':[{'name':name,'observations':count} for name,count in sorted(domains.items(),key=lambda item:item[1],reverse=True)[:10]],'blocked_observations':blocked}

    @app.get('/api/children/{child_id}/report.csv')
    def report_csv(child_id:int,period_days:int=Query(7),db=Depends(get_db)):
        data=report(child_id,period_days,db)
        buf=io.StringIO()
        writer=csv.writer(buf)
        writer.writerow(['Mục','Đối tượng / Ngày','Giá trị','Đơn vị'])
        writer.writerow(['Tổng quan',f'{data["period_days"]} ngày (UTC+07:00)',data['total_seconds']//60,'phút'])
        writer.writerow(['Tổng quan','Số lượt hạn chế',data['blocked_observations'],'lượt'])
        for day in data['days']:
            writer.writerow(['Theo ngày',_csv_safe(day['date']),day['duration_sec']//60,'phút'])
        for item in data['top_apps']:
            writer.writerow(['Top ứng dụng',_csv_safe(item['name']),item['duration_sec']//60,'phút'])
        for item in data['top_domains']:
            writer.writerow(['Top tên miền',_csv_safe(item['name']),item['observations'],'lượt'])
        content='\ufeff'+buf.getvalue()
        return Response(
            content=content.encode('utf-8'),
            media_type='text/csv; charset=utf-8',
            headers={
                'Content-Disposition':f'attachment; filename="ogk-report-{child_id}-{period_days}days.csv"',
                'Cache-Control':'no-store',
            },
        )

    @app.get('/api/children/{child_id}/audit')
    def child_audit(child_id:int,limit:int=Query(20,ge=1,le=50),offset:int=Query(0,ge=0),db=Depends(get_db)):
        get_child(db,child_id)
        clauses=[and_(AuditLog.entity=='child',AuditLog.entity_id==str(child_id))]
        for entity,model in [('policy',Policy),('device',Device),('request',ChildRequest),('task',FamilyTask)]:
            ids=[str(value) for value in db.scalars(select(model.id).where(model.child_id==child_id))]
            if ids:clauses.append(and_(AuditLog.entity==entity,AuditLog.entity_id.in_(ids)))
        scope=or_(*clauses)
        rows=db.scalars(select(AuditLog).where(scope).order_by(AuditLog.created_at.desc(),AuditLog.id.desc()).offset(offset).limit(limit))
        items=[{'id':row.id,'action':row.action,'actor':row.actor,'source_ip':row.source_ip,'created_at':row.created_at.isoformat()+'Z','old_value':json.loads(row.old_value_json),'new_value':json.loads(row.new_value_json)} for row in rows]
        return {'items':items,'total_count':db.scalar(select(func.count()).select_from(AuditLog).where(scope))}
    return report
