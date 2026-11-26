(() => {
  const list=document.querySelector('#request-list');
  if(!list)return;
  const parent=list.dataset.role==='parent';
  const bootstrap=JSON.parse(document.querySelector('#request-bootstrap').textContent);
  let policy=bootstrap.policy,items=bootstrap.items,offset=0,loading=false,forceAfterLoad=false,revision='',childPolicyVersion=null;
  const filter=document.querySelector('#request-filter'),status=document.querySelector('#request-live-status');
  const node=(tag,text,css)=>{const element=document.createElement(tag);if(text!==undefined)element.textContent=text;if(css)element.className=css;return element;};
  const errorText=data=>typeof data.detail==='string'?data.detail:(data.detail||[]).map(row=>row.msg).join('; ')||'Không xử lý được yêu cầu.';
  const date=value=>new Date(value.endsWith('Z')?value:value+'Z').toLocaleString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh'});
  const labels={pending:'Đang chờ',approved:'Đã duyệt',denied:'Từ chối'};
  const drafts=new Map();

  function renderRequests(rows) {
    for(const card of list.querySelectorAll('[data-request-id]')){
      const id=Number(card.dataset.requestId),response=card.querySelector('.response-input');
      if(response)drafts.set(id,{response:response.value,hash:card.querySelector('.application-hash')?.value||''});else drafts.delete(id);
    }
    const cards=rows.map(item=>{
      const card=node('section',undefined,'request-card');card.dataset.requestId=item.id;
      const title=node('div',undefined,'request-title');
      title.append(node('strong',item.kind==='extra_time'?`Xin thêm ${item.requested_minutes} phút`:`Báo chặn nhầm: ${item.subject}`),node('span',labels[item.status],`pill ${item.status}`));card.append(title);
      card.append(node('p',item.reason),node('small',`Gửi lúc ${date(item.created_at)}`));
      if(item.parent_response)card.append(node('p',`Phụ huynh trả lời: ${item.parent_response}`));
      if(item.resolution.summary){if(item.resolution.summary!==item.parent_response)card.append(node('p',item.resolution.summary,'request-effect'));if(item.resolution.scope_note)card.append(node('p',item.resolution.scope_note,'muted'));card.append(node('small',`Luật phiên bản ${item.resolution.policy_version}.`));}
      if(item.needs_policy_resolution)card.append(node('p','Yêu cầu đã duyệt ở bản cũ nhưng chưa xác nhận sửa luật. Phụ huynh cần áp dụng lại.','request-effect'));
      if(parent&&(item.status==='pending'||item.needs_policy_resolution)){
        const draft=drafts.get(item.id)||{};
        if(item.target_type==='application'){
          const label=node('label','Luật SHA-256 cần cho phép (chọn đúng tệp)');const select=node('select',undefined,'application-hash');
          const empty=node('option','Chỉ bỏ cảnh báo theo tên nếu có');empty.value='';select.append(empty);
          const seen=new Set();for(const rule of policy.application_rules){if(seen.has(rule.sha256))continue;seen.add(rule.sha256);const option=node('option',`${rule.name} · ${rule.sha256.slice(0,12)}… · ${rule.action==='allow'?'Đã cho phép':'Hạn chế'}`);option.value=rule.sha256;select.append(option);}
          const matches=policy.application_rules.filter(rule=>rule.name.toLowerCase()===item.subject.toLowerCase()&&rule.action==='block');
          select.value=Object.hasOwn(draft,'hash')?draft.hash:(new Set(matches.map(rule=>rule.sha256)).size===1?matches[0].sha256:'');label.append(select);card.append(label);
        }
        let hint=item.kind==='extra_time'?`Duyệt sẽ cộng ${item.requested_minutes} phút cho hôm nay, không bỏ qua lịch tuần.`:item.target_type==='domain'?`Duyệt sẽ cho phép ${item.subject} và miền con; bỏ luật chặn trong phạm vi đó. Giữ luật miền cha cho các miền khác.`:'Chỉ hash được chọn hoặc cảnh báo theo tên phù hợp được thay đổi. Không mở các ứng dụng khác.';
        card.append(node('p',hint,'muted'));
        const label=node('label','Phản hồi cho trẻ');const input=node('input',undefined,'response-input');input.maxLength=500;input.placeholder='Để trống để gửi giải thích tự động';input.value=draft.response||'';label.append(input);card.append(label);
        const actions=node('div',undefined,'decision-row');const approve=node('button',item.needs_policy_resolution?'Áp dụng luật cho yêu cầu cũ':item.kind==='wrong_block'?'Bỏ chặn cho con':'Duyệt và áp dụng','button small approve');approve.type='button';approve.dataset.decision='approved';actions.append(approve);
        if(item.status==='pending'){const deny=node('button','Từ chối','button small deny');deny.type='button';deny.dataset.decision='denied';actions.append(deny);}card.append(actions);
      }
      return card;
    });
    list.replaceChildren(...(cards.length?cards:[node('p','Không có yêu cầu trong mục này.','empty')]));
  }

  function renderChildPolicy(snapshot) {
    const panel=document.querySelector('.rules-panel');if(!panel||childPolicyVersion===snapshot.version)return;
    childPolicyVersion=snapshot.version;const sections=[];
    const weekly=node('details'),summary=node('summary','Lịch tuần đang áp dụng (giờ Việt Nam)');weekly.append(summary);
    const scroll=node('div',undefined,'table-wrap');scroll.style.maxHeight='360px';scroll.style.overflow='auto';const table=node('table'),head=node('thead'),header=node('tr');
    for(const title of ['Giờ','T2','T3','T4','T5','T6','T7','CN'])header.append(node('th',title));head.append(header);table.append(head);
    const body=node('tbody');for(let slot=0;slot<48;slot++){const row=node('tr');row.append(node('th',`${String(Math.floor(slot/2)).padStart(2,'0')}:${slot%2?'30':'00'}`));for(let day=0;day<7;day++)row.append(node('td',snapshot.weekly_slots[day][slot]?'✓':'—'));body.append(row);}table.append(body);scroll.append(table);weekly.append(scroll);sections.push(weekly);
    sections.push(node('p',`SafeSearch: ${snapshot.safe_search?'Bật':'Tắt'}. Miền cho phép ưu tiên trước luật chặn, gồm cả miền con.`),node('p',`Miễn chặn cố định: ${snapshot.permanent_safe_domains.join(', ')}.`));
    const groups=node('details');groups.append(node('summary','Luật nhóm miền'));for(const [category,action] of Object.entries(snapshot.category_actions))groups.append(node('p',`${category}: ${action==='allow'?'Cho phép':'Hạn chế'}`));sections.push(groups,node('h2','Luật ứng dụng theo nội dung file'));
    for(const rule of snapshot.application_rules){const details=node('details');details.append(node('summary',`${rule.name} · ${rule.action==='allow'?'Cho phép':'Hạn chế'}`),node('p',`${rule.reason} · Người đặt: ${snapshot.updated_by}`),node('p',`SHA-256: ${rule.sha256}`));sections.push(details);}
    const rules=node('div',undefined,'rules-grid');for(const [field,title,css] of [['blocked_apps','Ứng dụng bị giới hạn','chip'],['blocked_domains','Tên miền bị giới hạn','chip'],['safe_domains','Luôn được phép','chip safe']]){const column=node('div');column.append(node('h3',title));for(const value of snapshot[field])column.append(node('span',value,css));if(!snapshot[field].length)column.append(node('span','Không có','muted'));rules.append(column);}sections.push(rules);panel.replaceChildren(...sections);
    document.querySelector('#child-effective-limit').textContent=snapshot.effective_limit_minutes;document.querySelector('#child-warning-minutes').textContent=snapshot.warning_minutes;
  }

  let auditRevision='';
  function renderAudit(rows) {
    const root=document.querySelector('#live-policy-audit');const signature=JSON.stringify(rows);if(!root||signature===auditRevision)return;auditRevision=signature;
    const entries=rows.map(row=>{const details=node('details');details.append(node('summary',`${date(row.created_at)} · ${row.actor} · ${row.action}`),node('p',`Nguồn: ${row.source_ip}`),node('p',`Trước: ${JSON.stringify(row.old_value)}`),node('p',`Sau: ${JSON.stringify(row.new_value)}`));if(root.tagName==='OL'){const li=node('li');li.append(details);return li;}return details;});
    if(root.tagName!=='OL')entries.unshift(node('h2','Lịch sử thay đổi luật và yêu cầu'));root.replaceChildren(...entries);
  }

  async function refresh(force=false) {
    if(loading){forceAfterLoad=forceAfterLoad||force;return;}
    loading=true;
    try{
      const pageOffset=offset,selection=filter.value;
      const query=new URLSearchParams({limit:'20',offset:String(pageOffset)});if(selection)query.set('request_status',selection);
      const response=await fetch(`/api/children/${list.dataset.childId}/requests?${query}`);const data=await response.json();if(!response.ok)throw new Error(errorText(data));
      if(pageOffset!==offset||selection!==filter.value){forceAfterLoad=true;return;}
      policy=data.policy;items=data.items;const signature=JSON.stringify([data.items,data.policy.version]);
      const editing=Boolean(document.querySelector('.unblock-dialog[open]'))||(list.contains(document.activeElement)&&document.activeElement.matches('input,select,textarea'));
      if(force||(!editing&&signature!==revision)){renderRequests(items);revision=signature;}
      status.textContent=editing?'Có thể có cập nhật; nội dung phản hồi đang nhập được giữ.':`Tự cập nhật mỗi 5 giây · ${data.pending_count} yêu cầu đang chờ. Luật được Agent áp dụng khi đồng bộ.`;
      document.querySelector('#pending-request-count')?.replaceChildren(String(data.pending_count));
      document.querySelectorAll('[data-live-remaining]').forEach(element=>element.textContent=`${data.remaining_minutes} phút`);
      document.querySelectorAll('[data-live-remaining-number]').forEach(element=>element.textContent=data.remaining_minutes);
      document.querySelectorAll('[data-live-used]').forEach(element=>element.textContent=`${data.used_minutes} phút`);
      document.querySelector('#live-basic-quota')?.replaceChildren(String(policy.effective_limit_minutes-policy.extra_minutes_today));
      document.querySelector('#live-extra-minutes')?.replaceChildren(policy.extra_minutes_today?`+${policy.extra_minutes_today} phút được duyệt hôm nay`:'Chưa có thời gian cộng thêm');
      document.querySelector('#child-effective-limit')?.replaceChildren(String(policy.effective_limit_minutes));
      document.querySelector('#child-allowed-now')?.replaceChildren(data.allowed_now?'Đang trong khung giờ cho phép':'Ngoài lịch tuần cho phép');
      window.ogkPolicyEditor?.accept(data.policy);renderChildPolicy(data.policy);renderAudit(data.audits);
      document.querySelector('#requests-prev').disabled=offset===0;document.querySelector('#requests-next').disabled=offset+items.length>=data.total_count;
      document.querySelector('#requests-page').textContent=data.total_count?`${offset+1}–${offset+items.length} / ${data.total_count}`:'0 yêu cầu';
    }catch(error){status.textContent=`Chưa cập nhật được: ${error.message}`;}finally{loading=false;if(forceAfterLoad){forceAfterLoad=false;refresh(true);}}
  }

  list.addEventListener('click',async event=>{
    const button=event.target.closest('[data-decision]');if(!button||button.disabled||!parent)return;
    const card=button.closest('[data-request-id]');const controls=card.querySelectorAll('button');controls.forEach(control=>control.disabled=true);
    try{
      const payload={decision:button.dataset.decision,response:card.querySelector('.response-input').value};
      const hash=card.querySelector('.application-hash')?.value;if(hash&&payload.decision==='approved')payload.application_sha256=hash;
      const item=items.find(row=>row.id===Number(card.dataset.requestId));
      if(payload.decision==='approved'&&item?.kind==='wrong_block'){
        if(!window.ogkConfirmUnblock)throw new Error('Hãy tải lại trang để mở hộp xác nhận bỏ chặn.');
        const selected=await window.ogkConfirmUnblock(item,hash);if(selected===null)return;
        if(selected.length)payload.apply_to_child_ids=selected;
      }
      const response=await fetch(`/api/requests/${card.dataset.requestId}/decision`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});const data=await response.json();if(!response.ok)throw new Error(errorText(data));
      toast(data.resolution.summary);await refresh(true);document.dispatchEvent(new Event('ogk:refresh-requests'));
    }catch(error){toast(error.message,true);if(error.message.includes('đã được xử lý'))await refresh(true);}finally{controls.forEach(control=>control.disabled=false);}
  });
  filter.addEventListener('change',()=>{offset=0;refresh(true);});document.querySelector('#requests-prev').addEventListener('click',()=>{offset=Math.max(0,offset-20);refresh(true);});document.querySelector('#requests-next').addEventListener('click',()=>{offset+=20;refresh(true);});
  document.addEventListener('ogk:refresh-requests',()=>refresh(true));

  const form=document.querySelector('#child-request-form');
  if(form){
    const kind=form.elements.kind,target=form.elements.target_type,subject=form.elements.subject;
    const syncFields=()=>{const wrong=kind.value==='wrong_block';document.querySelector('#minutes-field').hidden=wrong;document.querySelector('#subject-field').hidden=!wrong;form.elements.requested_minutes.disabled=wrong;target.disabled=!wrong;subject.disabled=!wrong;subject.required=wrong;const app=target.value==='application';subject.maxLength=app?128:253;subject.placeholder=app?'Ví dụ: scratch.exe':'Ví dụ: games.example';document.querySelector('#request-subject-label').textContent=app?'Tên tệp ứng dụng':'Tên miền';document.querySelector('#request-subject-help').textContent=app?'Chỉ tên tệp .exe, không nhập đường dẫn. Phụ huynh chọn đúng luật SHA-256 khi duyệt.':'Chỉ nhập hostname, không nhập https://, đường dẫn hoặc nội dung trang.';};
    kind.addEventListener('change',syncFields);target.addEventListener('change',syncFields);syncFields();
    const storageKey=`ogk-request-intent-${list.dataset.childId}`;let intent=null,sending=false;
    form.addEventListener('submit',async event=>{
      event.preventDefault();if(sending)return;sending=true;const submit=form.querySelector('[type="submit"]');submit.disabled=true;
      const message=document.querySelector('#request-status');message.textContent='Đang gửi…';
      try{
        const payload={kind:kind.value,requested_minutes:kind.value==='extra_time'?Number(form.elements.requested_minutes.value):0,subject:kind.value==='wrong_block'?subject.value.trim().toLowerCase():'',reason:form.elements.reason.value.trim()};
        if(kind.value==='wrong_block')payload.target_type=target.value;
        const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(payload)))),byte=>byte.toString(16).padStart(2,'0')).join('');
        try{intent=JSON.parse(sessionStorage.getItem(storageKey))||intent;}catch{}
        if(!intent||intent.digest!==digest){const random=crypto.getRandomValues(new Uint8Array(16));intent={digest,key:Array.from(random,byte=>byte.toString(16).padStart(2,'0')).join('')};}
        try{sessionStorage.setItem(storageKey,JSON.stringify(intent));}catch{}
        payload.client_request_id=intent.key;
        const response=await fetch(`/api/children/${list.dataset.childId}/requests`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});const data=await response.json();if(!response.ok)throw new Error(errorText(data));
        message.textContent=data.duplicate?(data.status==='pending'?'Đã có yêu cầu tương tự đang chờ; không tạo thêm bản trùng.':'Yêu cầu này đã được gửi và xử lý; xem phản hồi bên dưới.'):'Đã gửi. Phụ huynh sẽ thấy yêu cầu mà không cần tải lại trang.';toast(message.textContent);
        try{sessionStorage.removeItem(storageKey);}catch{}intent=null;
        if(!data.duplicate||data.reason===payload.reason||data.status!=='pending'){form.reset();syncFields();}
        offset=0;filter.value='';await refresh(true);
      }catch(error){message.textContent=error.message;toast(error.message,true);}finally{sending=false;submit.disabled=false;}
    });
  }
  renderRequests(items);renderChildPolicy(policy);refresh(true);setInterval(()=>{if(!document.hidden)refresh();},5000);
})();
