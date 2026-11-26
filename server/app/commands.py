"""Authenticated command delivery over WS/WSS with application-level signatures."""
import asyncio
import hashlib
import hmac
import json
from datetime import timedelta
from fastapi import Depends,HTTPException,Request,WebSocket,WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from .models import Child,Device,DeviceCredential,DeviceCommand,Policy,AuditLog,utc_now
from .schemas import CommandIn,CommandAck
from .device_tokens import policy_key


def install_commands(app,get_db,authenticate_device):
    @app.post('/api/devices/{device_id}/commands')
    def create(device_id:str,payload:CommandIn,db=Depends(get_db)):
        from .request_workflow import begin_write
        begin_write(db)
        device=db.get(Device,device_id)
        if not device:raise HTTPException(404,'Không tìm thấy thiết bị')
        existing=db.get(DeviceCommand,payload.idempotency_key)
        if existing:
            if (existing.device_id,existing.kind,existing.reason)!=(device_id,payload.kind,payload.reason):raise HTTPException(409,'Command key conflict')
            return {'id':existing.id,'status':existing.status}
        command=DeviceCommand(id=payload.idempotency_key,device_id=device_id,kind=payload.kind,reason=payload.reason,expires_at=utc_now()+timedelta(minutes=2))
        db.add(command)
        try:db.flush()
        except IntegrityError:db.rollback();raise HTTPException(409,'Command already created')
        if payload.kind=='add_time':
            from .main import today_key,record_server_event,policy_payload,write_audit
            policy=db.scalar(select(Policy).where(Policy.child_id==device.child_id))
            previous=policy_payload(policy)
            if policy.extra_minutes_date!=today_key():policy.extra_minutes_today=0;policy.extra_minutes_date=today_key()
            policy.extra_minutes_today+=15;policy.version+=1;policy.updated_at=utc_now()
            policy.updated_by=db.info.get('identity') or 'parent@ogk.local'
            write_audit(db,actor='parent@ogk.local',action='command_policy_updated',entity='policy',entity_id=policy.id,old_value=previous,new_value=policy_payload(policy))
            record_server_event(db,device.child_id,'override_granted','server-command-'+hashlib.sha256(command.id.encode()).hexdigest()[:40])
        from .audit import change
        change(db,actor='parent@ogk.local',action='command_'+payload.kind,entity='device',entity_id=device_id,old={},new={'command_id':command.id,'kind':command.kind,'reason':command.reason,'status':command.status or 'pending'})
        db.commit()
        return {'id':command.id,'status':command.status}

    @app.get('/api/devices/{device_id}/commands')
    def history(device_id:str,db=Depends(get_db)):
        if not db.get(Device,device_id):raise HTTPException(404,'Không tìm thấy thiết bị')
        rows=db.scalars(select(DeviceCommand).where(DeviceCommand.device_id==device_id).order_by(DeviceCommand.created_at.desc()).limit(50))
        return [{'id':row.id,'kind':row.kind,'status':'expired' if row.status=='pending' and row.expires_at<=utc_now() else row.status,'reason':row.reason} for row in rows]

    @app.post('/api/agent/commands/{command_id}/ack')
    def acknowledge(command_id:str,payload:CommandAck,request:Request,db=Depends(get_db)):
        from .request_workflow import begin_write
        begin_write(db)
        device=authenticate_device(db,request.headers.get('X-Device-ID',''),request.headers.get('X-Device-Token',''))
        command=db.get(DeviceCommand,command_id)
        if not command or command.device_id!=device.id:raise HTTPException(404,'Command not found')
        if command.status!='pending' and command.status!=payload.status:raise HTTPException(409,'Command ACK conflict')
        if command.status=='pending':
            from .audit import change
            change(db,actor='agent:'+device.id,action='command_ack',entity='device',entity_id=device.id,old={'command_id':command.id,'status':command.status},new={'command_id':command.id,'status':payload.status})
        command.status=payload.status;command.acknowledged_at=utc_now();db.commit()
        return {'ok':True}

    @app.websocket('/api/agent/commands/ws')
    async def stream(websocket:WebSocket):
        host=websocket.client.host if websocket.client else ''
        origin=websocket.headers.get('origin')
        expected=('https' if websocket.url.scheme=='wss' else 'http')+'://'+websocket.headers.get('host','')
        if origin and origin!=expected:
            await websocket.close(code=1008);return
        if (app.state.loopback_only and host not in ('127.0.0.1','::1','localhost','testclient')) or (host not in ('127.0.0.1','::1','localhost','testclient') and websocket.url.scheme!='wss'):
            await websocket.close(code=1008);return
        await websocket.accept()
        try:
            auth=await asyncio.wait_for(websocket.receive_json(),timeout=5)
            if not isinstance(auth,dict):raise ValueError('Invalid WS authentication')
            device_id=str(auth.get('device_id',''));token=str(auth.get('device_token',''))
            if len(device_id)>64 or len(token)>128:raise ValueError('Invalid WS credentials')
            while True:
                with app.state.SessionLocal() as db:
                    device=authenticate_device(db,device_id,token)
                    signing=policy_key(db,device_id) if db.get(DeviceCredential,device_id) else token
                    rows=db.scalars(select(DeviceCommand).where(DeviceCommand.device_id==device.id,DeviceCommand.status=='pending',DeviceCommand.expires_at>utc_now()).order_by(DeviceCommand.created_at).limit(10)).all()
                    commands=[]
                    for row in rows:
                        body={'id':row.id,'device_id':device.id,'kind':row.kind,'reason':row.reason,'set_by':db.scalar(select(Child.parent_identity).where(Child.id==device.child_id)),'expires_at':row.expires_at.isoformat()+'Z'}
                        body['signature']=hmac.new(signing.encode(),json.dumps(body,sort_keys=True,separators=(',',':')).encode(),hashlib.sha256).hexdigest();commands.append(body)
                await websocket.send_json({'commands':commands})
                await asyncio.sleep(.5)
        except (WebSocketDisconnect,HTTPException,ValueError,asyncio.TimeoutError):
            try:await websocket.close(code=1008)
            except RuntimeError:pass
