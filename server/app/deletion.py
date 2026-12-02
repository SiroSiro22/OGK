"""Profile removal with minimal, idempotent cache-deletion receipts."""
import hashlib
import hmac
import json
import secrets
from fastapi import Request,HTTPException
from sqlalchemy import select,delete
from .models import Child,Device,Policy,UsageEvent,EventReceipt,ChildRequest,AuditLog,PairingCode,LoginAccount,LoginAttempt,WebSession,DataDeletion,DiagnosticReceipt,utc_now


def token_digest(raw): return hashlib.sha256(raw.encode()).hexdigest()


def install_deletion(app,get_db):
    from fastapi import Depends
    from .schemas import ChildCreate,DeviceCreate,PinReset
    from .auth import password_hash

    @app.post('/api/children',status_code=201)
    def create_profile(payload:ChildCreate,db=Depends(get_db)):
        child=Child(name=payload.name,age=payload.age,avatar=payload.avatar,parent_identity=db.info.get('identity') or 'parent@ogk.local');db.add(child);db.flush()
        device=Device(id='device-'+secrets.token_hex(12),child_id=child.id,name='Máy lab của '+payload.name,token_hash='')
        policy=Policy(child_id=child.id)
        db.add_all([device,policy,LoginAccount(identity=f'child:{child.id}',password_hash=password_hash(payload.pin))]);db.flush()
        from .audit import change
        change(db,actor='parent@ogk.local',action='profile_created',entity='child',entity_id=child.id,old={},new={'name':child.name,'age':child.age,'avatar':child.avatar})
        from .main import policy_payload
        change(db,actor='parent@ogk.local',action='policy_created',entity='policy',entity_id=policy.id,old={},new=policy_payload(policy))
        db.commit()
        return {'id':child.id,'device_id':device.id}

    @app.post('/api/children/{child_id}/devices',status_code=201)
    def add_device(child_id:int,payload:DeviceCreate,db=Depends(get_db)):
        if not db.get(Child,child_id):raise HTTPException(404,'Không tìm thấy hồ sơ')
        if not payload.name.strip():raise HTTPException(422,'Cần nhập tên thiết bị')
        device=Device(id='device-'+secrets.token_hex(12),child_id=child_id,name=payload.name.strip(),token_hash='')
        db.add(device);db.flush()
        db.add(AuditLog(actor='parent@ogk.local',action='device_created',entity='device',entity_id=device.id,new_value_json=json.dumps({'name':device.name})))
        db.commit()
        return {'id':device.id,'child_id':child_id}

    @app.post('/api/children/{child_id}/pin')
    def reset_pin(child_id:int,payload:PinReset,db=Depends(get_db)):
        from .request_workflow import begin_write
        begin_write(db)
        if not db.get(Child,child_id):raise HTTPException(404,'Không tìm thấy hồ sơ')
        account=db.get(LoginAccount,f'child:{child_id}')
        previous=account.credential_revision
        account.password_hash=password_hash(payload.pin);account.credential_revision+=1
        db.execute(delete(WebSession).where(WebSession.child_id==child_id))
        from .audit import change
        change(db,actor='parent@ogk.local',action='child_pin_reset',entity='child',entity_id=child_id,old={'credential_revision':previous},new={'credential_revision':account.credential_revision,'sessions_revoked':True})
        db.commit()
        return {'ok':True}

    @app.delete('/api/children/{child_id}')
    def delete_profile(child_id:int,request:Request,db=Depends(get_db)):
        # Role and CSRF are checked by the existing auth middleware.
        if request.headers.get('X-Confirm-Delete')!=str(child_id):
            raise HTTPException(422,'Cần xác nhận mã hồ sơ trước khi xóa')
        child=db.get(Child,child_id)
        if not child: raise HTTPException(404,'Không tìm thấy hồ sơ')
        devices=list(db.scalars(select(Device).where(Device.child_id==child_id)))
        ids=[device.id for device in devices]
        request_ids=list(db.scalars(select(ChildRequest.id).where(ChildRequest.child_id==child_id)))
        from .models import FamilyTask
        task_ids=list(db.scalars(select(FamilyTask.id).where(FamilyTask.child_id==child_id)))
        db.execute(delete(AuditLog).where(AuditLog.entity=='task',AuditLog.entity_id.in_([str(value) for value in task_ids])))
        policy_ids=list(db.scalars(select(Policy.id).where(Policy.child_id==child_id)))
        event_ids=select(UsageEvent.id).where(UsageEvent.child_id==child_id)
        db.execute(delete(EventReceipt).where(EventReceipt.event_id.in_(event_ids)))
        db.execute(delete(DiagnosticReceipt).where(DiagnosticReceipt.device_id.in_(ids)))
        db.execute(delete(UsageEvent).where(UsageEvent.child_id==child_id))
        db.execute(delete(AuditLog).where(((AuditLog.entity=='child')&(AuditLog.entity_id==str(child_id)))|((AuditLog.entity=='policy')&(AuditLog.entity_id.in_([str(value) for value in policy_ids])))|((AuditLog.entity=='request')&(AuditLog.entity_id.in_([str(value) for value in request_ids])))|((AuditLog.entity=='device')&(AuditLog.entity_id.in_(ids)))))
        db.execute(delete(ChildRequest).where(ChildRequest.child_id==child_id))
        db.execute(delete(WebSession).where(WebSession.child_id==child_id))
        db.execute(delete(LoginAccount).where(LoginAccount.identity==f'child:{child_id}'))
        db.execute(delete(LoginAttempt).where(LoginAttempt.key==token_digest(f'account:child:{child_id}')))
        db.execute(delete(PairingCode).where(PairingCode.device_id.in_(ids)))
        receipts=[]
        for device in devices:
            db.refresh(device)
            receipt=DataDeletion(id=secrets.token_urlsafe(24),device_id=device.id,owner_identity=child.parent_identity,token_hash=device.deletion_token_hash or device.token_hash)
            db.add(receipt);receipts.append(receipt.id)
        db.delete(child)
        db.commit()
        return {'server_deleted':True,'deletion_ids':receipts,'agent_cache_status':'pending' if receipts else 'not_required'}

    @app.get('/api/deletions')
    def status(db=Depends(get_db)):
        rows=db.scalars(select(DataDeletion).order_by(DataDeletion.requested_at.desc()).limit(100))
        return [{'id':row.id,'device_id':row.device_id,'requested_at':row.requested_at.isoformat(),'completed_at':row.completed_at.isoformat() if row.completed_at else None,'status':'confirmed' if row.completed_at else ('pending' if row.token_hash else 'manual_cleanup_required')} for row in rows]

    def authenticate(request,db,deletion_id=None):
        device_id=request.headers.get('X-Device-ID','');raw=request.headers.get('X-Device-Token','')
        key=token_digest(raw)
        query=select(DataDeletion).where(DataDeletion.device_id==device_id,DataDeletion.token_hash==key)
        if deletion_id: query=query.where(DataDeletion.id==deletion_id)
        row=db.scalar(query.order_by(DataDeletion.requested_at.desc())) if raw else None
        if row: return row,raw
        device=db.get(Device,device_id)
        if not deletion_id and device and raw and (hmac.compare_digest(device.token_hash,key) or hmac.compare_digest(device.deletion_token_hash,key)): return None,raw
        raise HTTPException(401,'Thông tin thiết bị không hợp lệ')

    @app.get('/api/agent/deletion')
    def poll(request:Request,db=Depends(get_db)):
        row,raw=authenticate(request,db)
        body={'command':'delete_cache','deletion_id':row.id,'device_id':row.device_id} if row else {'command':None,'device_id':request.headers.get('X-Device-ID','')}
        body['signature']=hmac.new(raw.encode(),json.dumps(body,sort_keys=True,separators=(',',':')).encode(),hashlib.sha256).hexdigest()
        return body

    @app.post('/api/agent/deletion/{deletion_id}/ack')
    def acknowledge(deletion_id:str,request:Request,db=Depends(get_db)):
        row,_=authenticate(request,db,deletion_id)
        if row.completed_at is None:
            row.completed_at=utc_now();db.commit()
        return {'ok':True,'deletion_id':row.id}
