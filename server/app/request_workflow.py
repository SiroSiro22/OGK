"""Requests resolve to actual policy changes in the same transaction as the decision."""
import hashlib
import json
from datetime import timedelta
from fastapi import Depends,HTTPException,Request,Response
from sqlalchemy import select,func
from .models import Child,ChildRequest,RequestSubmission,Policy,utc_now
from .schemas import RequestCreate,RequestDecision,normalize_request_subject


def fingerprint(payload):
    return hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()


def begin_write(db):
    # SQLite serializes decisions/grants before reading policy, preventing lost updates.
    db.connection().exec_driver_sql('BEGIN IMMEDIATE')


def target_of(item):
    if item.kind!='wrong_block':return None
    try:return normalize_request_subject(item.subject,item.target_type or None)[1]
    except ValueError:return 'unknown'


def request_payload(item):
    resolution=json.loads(item.resolution_json or '{}')
    legacy=item.kind=='wrong_block' and item.status=='approved' and not resolution
    return {'id':item.id,'child_id':item.child_id,'kind':item.kind,'requested_minutes':item.requested_minutes,'subject':item.subject,'target_type':target_of(item),'reason':item.reason,'status':item.status,'parent_response':item.parent_response,'resolution':resolution,'needs_policy_resolution':legacy,'created_at':item.created_at.isoformat(),'decided_at':item.decided_at.isoformat() if item.decided_at else None}


def apply_domain_exception(policy,item):
    try:domain,_=normalize_request_subject(item.subject,'domain')
    except ValueError as exc:raise HTTPException(422,str(exc))
    blocked=json.loads(policy.blocked_domains_json)
    safe=json.loads(policy.safe_domains_json)
    # An allowed host also allows its descendants. Keep a blocked ancestor for siblings.
    removed=[name for name in blocked if name==domain or name.endswith('.'+domain)]
    ancestors=[name for name in blocked if domain.endswith('.'+name)]
    if domain not in safe and len(safe)>=100:raise HTTPException(409,'Danh sách miền cho phép đã đầy. Hãy điều chỉnh luật trước khi duyệt.')
    changed=bool(removed) or domain not in safe
    if changed:
        policy.blocked_domains_json=json.dumps([name for name in blocked if name not in removed])
        policy.safe_domains_json=json.dumps(list(dict.fromkeys([*safe,domain])))
    return {'action':'allow_domain','subject':domain,'removed_domains':removed,'kept_blocked_ancestors':ancestors,'changed':changed,'summary':f'Đã cho phép {domain} và các miền con; bỏ {len(removed)} luật chặn trong phạm vi này.','scope_note':'Các miền khác và giới hạn thời gian vẫn giữ nguyên. Agent áp dụng khi nhận policy mới; cache DNS hoặc trình duyệt có thể cần hết hạn.'}


def apply_application_exception(policy,item,digest):
    try:name,_=normalize_request_subject(item.subject,'application')
    except ValueError as exc:raise HTTPException(422,str(exc))
    names=json.loads(policy.blocked_apps_json)
    rules=json.loads(policy.application_rules_json or '[]')
    removed_names=[value for value in names if value.casefold()==name.casefold()]
    matching=[rule for rule in rules if rule['sha256']==digest] if digest else []
    if digest and not matching:raise HTTPException(409,'Luật SHA-256 đã thay đổi. Tải luật mới và chọn lại ứng dụng.')
    if not digest and any(rule['name'].casefold()==name.casefold() and rule['action']=='block' for rule in rules):
        raise HTTPException(422,'Ứng dụng có luật SHA-256. Hãy chọn đúng hash cần cho phép.')
    if not digest and not removed_names:raise HTTPException(422,'Không có luật chặn theo tên này. Hãy chọn đúng luật SHA-256 hoặc phản hồi cho trẻ.')
    changed=bool(removed_names)
    if removed_names:policy.blocked_apps_json=json.dumps([value for value in names if value not in removed_names])
    if digest:
        blocked=[rule for rule in matching if rule['action']=='block']
        if blocked or not any(rule['action']=='allow' for rule in matching):
            chosen=matching[0]
            kept=[rule for rule in rules if rule['sha256']!=digest]
            kept.append({'name':chosen['name'],'sha256':digest,'action':'allow','reason':f'Phụ huynh đã duyệt báo chặn nhầm #{item.id} cho {name}.'[:250]})
            policy.application_rules_json=json.dumps(kept,ensure_ascii=False);changed=True
        summary=f'Đã cho phép {name} theo SHA-256 {digest[:12]}… và bỏ cảnh báo theo tên nếu có.'
    else:summary=f'Đã bỏ cảnh báo theo tên {name}. Không thay đổi các luật SHA-256 khác.'
    return {'action':'allow_application','subject':name,'application_sha256':digest,'removed_names':removed_names,'changed':changed,'summary':summary,'scope_note':'Chỉ hash được phụ huynh chọn được cho phép. Ứng dụng đã bị đóng cần mở lại; quota và lịch tuần vẫn áp dụng.'}


def install_requests(app,get_db,get_child_or_404,today_key,write_audit,record_server_event,policy_payload,used_today_seconds):
    @app.post('/api/children/{child_id}/requests',status_code=201)
    def create(child_id:int,payload:RequestCreate,request:Request,response:Response,db=Depends(get_db)):
        begin_write(db);get_child_or_404(db,child_id)
        content=payload.model_dump(exclude={'client_request_id'})
        signature=fingerprint(content)
        if payload.client_request_id:
            receipt=db.get(RequestSubmission,(child_id,payload.client_request_id))
            if receipt:
                if receipt.payload_hash!=signature:raise HTTPException(409,'Mã gửi yêu cầu đã được dùng cho nội dung khác.')
                response.status_code=200
                return {**request_payload(db.get(ChildRequest,receipt.request_id)),'duplicate':True}
        # Different transport keys for the same pending intent still share one request.
        candidates=db.scalars(select(ChildRequest).where(ChildRequest.child_id==child_id,ChildRequest.kind==payload.kind,ChildRequest.status=='pending'))
        item=next((item for item in candidates if item.requested_minutes==payload.requested_minutes and item.subject==payload.subject and target_of(item)==payload.target_type),None)
        duplicate=item is not None
        if not duplicate:
            item=ChildRequest(child_id=child_id,kind=payload.kind,requested_minutes=payload.requested_minutes,subject=payload.subject,target_type=payload.target_type or '',reason=payload.reason)
            db.add(item);db.flush()
            record_server_event(db,child_id,'unlock_request','server-request-'+str(item.id))
            actor=f'child:{child_id}' if request.state.role=='child' else 'parent@ogk.local'
            write_audit(db,actor=actor,action='create_request',entity='request',entity_id=item.id,new_value=request_payload(item))
        if payload.client_request_id:db.add(RequestSubmission(child_id=child_id,key=payload.client_request_id,request_id=item.id,payload_hash=signature))
        db.commit()
        if duplicate:response.status_code=200
        return {**request_payload(item),'duplicate':duplicate}

    @app.get('/api/children/{child_id}/requests')
    def feed(child_id:int,db=Depends(get_db),request_status:str|None=None,limit:int=20,offset:int=0):
        get_child_or_404(db,child_id)
        if request_status not in (None,'pending','approved','denied'):raise HTTPException(422,'Trạng thái yêu cầu không hợp lệ')
        policy=db.scalar(select(Policy).where(Policy.child_id==child_id))
        scope=[ChildRequest.child_id==child_id]
        if request_status:scope.append(ChildRequest.status==request_status)
        rows=db.scalars(select(ChildRequest).where(*scope).order_by((ChildRequest.status=='pending').desc(),ChildRequest.created_at.desc(),ChildRequest.id.desc()).limit(min(50,max(1,limit))).offset(max(0,offset)))
        used=round(used_today_seconds(db,child_id)/60)
        snapshot=policy_payload(policy)
        local=utc_now()+timedelta(hours=7)
        allowed_now=snapshot['weekly_slots'][local.weekday()][local.hour*2+local.minute//30]
        from .models import AuditLog
        request_ids=select(ChildRequest.id).where(ChildRequest.child_id==child_id)
        audits=db.scalars(select(AuditLog).where(((AuditLog.entity=='policy')&(AuditLog.entity_id==str(policy.id)))|((AuditLog.entity=='request')&(AuditLog.entity_id.in_(request_ids)))).order_by(AuditLog.created_at.desc(),AuditLog.id.desc()).limit(20))
        history=[{'action':row.action,'actor':row.actor,'source_ip':row.source_ip,'created_at':row.created_at.isoformat(),'old_value':json.loads(row.old_value_json),'new_value':json.loads(row.new_value_json)} for row in audits]
        return {'items':[request_payload(item) for item in rows],'total_count':db.scalar(select(func.count()).select_from(ChildRequest).where(*scope)),'pending_count':db.scalar(select(func.count()).select_from(ChildRequest).where(ChildRequest.child_id==child_id,ChildRequest.status=='pending')),'policy':snapshot,'used_minutes':used,'remaining_minutes':max(0,snapshot['effective_limit_minutes']-used),'allowed_now':allowed_now,'audits':history}

    @app.get('/api/requests')
    def list_requests(db=Depends(get_db),request_status:str|None=None,limit:int=50,offset:int=0):
        if request_status not in (None,'pending','approved','denied'):raise HTTPException(422,'Trạng thái yêu cầu không hợp lệ')
        query=select(ChildRequest).order_by(ChildRequest.created_at.desc())
        if request_status:query=query.where(ChildRequest.status==request_status)
        return [request_payload(item) for item in db.scalars(query.limit(min(200,max(1,limit))).offset(max(0,offset)))]

    @app.post('/api/requests/{request_id}/decision')
    def decide(request_id:int,payload:RequestDecision,db=Depends(get_db)):
        begin_write(db)
        item=db.get(ChildRequest,request_id)
        if not item:raise HTTPException(404,'Không tìm thấy yêu cầu')
        packet=fingerprint(payload.model_dump(exclude={'apply_to_child_ids'} if not payload.apply_to_child_ids else set()))
        legacy_repair=item.kind=='wrong_block' and item.status=='approved' and not json.loads(item.resolution_json or '{}') and not item.decision_fingerprint and payload.decision=='approved'
        if item.status!='pending' and not legacy_repair:
            if item.decision_fingerprint==packet:return {**request_payload(item),'duplicate':True}
            raise HTTPException(409,'Yêu cầu đã được xử lý. Không thể đổi quyết định hoặc áp dụng lần nữa.')
        if payload.application_sha256 and (item.kind!='wrong_block' or target_of(item)!='application' or payload.decision!='approved'):
            raise HTTPException(422,'Chỉ chọn hash khi duyệt yêu cầu ứng dụng.')
        if payload.apply_to_child_ids and (item.kind!='wrong_block' or payload.decision!='approved'):
            raise HTTPException(422,'Chỉ áp dụng cho bé khác khi duyệt bỏ chặn.')
        siblings=[]
        for child_id in payload.apply_to_child_ids:
            if child_id==item.child_id:continue
            child=get_child_or_404(db,child_id)
            siblings.append((child,db.scalar(select(Policy).where(Policy.child_id==child_id))))
        old=request_payload(item)
        policy=db.scalar(select(Policy).where(Policy.child_id==item.child_id))
        before=policy_payload(policy)
        source_rules=json.loads(policy.application_rules_json or '[]')
        if payload.decision=='denied':
            resolution={'action':'denied','changed':False,'summary':'Phụ huynh chưa đồng ý yêu cầu. Luật và hạn mức không thay đổi.'}
        elif item.kind=='extra_time':
            if not 5<=item.requested_minutes<=180:raise HTTPException(422,'Số phút trong yêu cầu không hợp lệ.')
            today=today_key()
            if policy.extra_minutes_date!=today:policy.extra_minutes_today=0;policy.extra_minutes_date=today
            policy.extra_minutes_today+=item.requested_minutes
            resolution={'action':'grant_time','minutes':item.requested_minutes,'date':today,'changed':True,'summary':f'Đã cộng {item.requested_minutes} phút cho hôm nay (UTC+7).','scope_note':'Giờ thêm không vượt qua lịch tuần; không tự đăng nhập Windows.'}
        elif target_of(item)=='domain':resolution=apply_domain_exception(policy,item)
        elif target_of(item)=='application':resolution=apply_application_exception(policy,item,payload.application_sha256)
        else:raise HTTPException(422,'Yêu cầu cũ không xác định được loại đối tượng. Hãy phản hồi hoặc tạo lại yêu cầu với tên miền/tệp .exe hợp lệ.')
        if resolution['changed']:
            policy.updated_by=db.info.get('identity') or 'parent@ogk.local'
            policy.version+=1;policy.updated_at=utc_now()
            write_audit(db,actor='parent@ogk.local',action='resolve_request_policy',entity='policy',entity_id=policy.id,old_value=before,new_value=policy_payload(policy))
            record_server_event(db,item.child_id,'override_granted','server-decision-'+str(item.id))
        resolution['policy_version']=policy.version
        applied=[]
        for child,sibling_policy in siblings:
            previous=policy_payload(sibling_policy)
            if target_of(item)=='domain':effect=apply_domain_exception(sibling_policy,item)
            else:
                rules=json.loads(sibling_policy.application_rules_json or '[]')
                if payload.application_sha256 and not any(rule['sha256']==payload.application_sha256 for rule in rules):
                    chosen=next((rule for rule in source_rules if rule['sha256']==payload.application_sha256),None)
                    if not chosen:raise HTTPException(409,'Luật ứng dụng nguồn đã thay đổi. Hãy chọn lại hash.')
                    if len(rules)>=100:raise HTTPException(409,f'Danh sách ứng dụng của {child.name} đã đầy.')
                    sibling_policy.application_rules_json=json.dumps([*rules,{**chosen,'action':'block'}],ensure_ascii=False)
                if not payload.application_sha256 and not any(name.casefold()==item.subject.casefold() for name in json.loads(sibling_policy.blocked_apps_json)):
                    if any(rule['name'].casefold()==item.subject.casefold() and rule['action']=='block' for rule in rules):raise HTTPException(422,f'{child.name} có luật SHA-256; cần chọn đúng hash.')
                    effect={'changed':False}
                else:effect=apply_application_exception(sibling_policy,item,payload.application_sha256)
            if effect['changed']:
                sibling_policy.updated_by=db.info.get('identity') or 'parent@ogk.local'
                sibling_policy.version+=1;sibling_policy.updated_at=utc_now()
                write_audit(db,actor='parent@ogk.local',action='shared_unblock',entity='policy',entity_id=sibling_policy.id,old_value=previous,new_value=policy_payload(sibling_policy))
            applied.append({'child_id':child.id,'name':child.name,'changed':effect['changed'],'policy_version':sibling_policy.version})
        if applied:resolution['applied_children']=applied
        if legacy_repair:resolution['repaired_legacy_approval']=True
        item.status=payload.decision;item.parent_response=payload.response or (item.parent_response if legacy_repair else '') or resolution['summary'][:500]
        item.decided_at=utc_now();item.resolution_json=json.dumps(resolution,ensure_ascii=False);item.decision_fingerprint=packet
        new=request_payload(item)
        write_audit(db,actor='parent@ogk.local',action='request_'+payload.decision,entity='request',entity_id=item.id,old_value=old,new_value=new)
        db.commit()
        return {**new,'duplicate':False}
