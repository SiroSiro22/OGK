/* Shared, local-only reporting, tasks, budgets and audit. Never records browser usage. */
(() => {
  'use strict';
  const el=(tag,text,css)=>{const node=document.createElement(tag);if(text!==undefined)node.textContent=text;if(css)node.className=css;return node;};
  async function api(url,options={}) {
    const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),10000);
    try {
      const response=await fetch(url,{...options,signal:controller.signal,cache:'no-store'});
      let data;try{data=await response.json();}catch{throw new Error('Server chưa trả được dữ liệu hợp lệ. Kiểm tra cửa sổ server rồi thử lại.');}
      if(!response.ok)throw new Error(typeof data.detail==='string'?data.detail:response.status===401?'Phiên đã hết, hãy đăng nhập lại.':'Thông tin chưa hợp lệ hoặc không có quyền.');
      return data;
    } catch(error) {if(error.name==='AbortError')throw new Error('Kết nối quá lâu. Kết quả chưa rõ; hãy cập nhật trước khi thử lại.');throw error;}
    finally {clearTimeout(timer);}
  }
  const post=(url,data)=>api(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
  const fmt=seconds=>`${Math.floor(seconds/60)} phút`;
  const tasks=document.querySelector('#tasks-section');
  if(tasks){
    const list=tasks.querySelector('[data-task-list]'),status=tasks.querySelector('[data-task-status]'),result=tasks.querySelector('[data-task-result]');
    const parent=tasks.dataset.parent==='true',canSubmit=tasks.dataset.canSubmit==='true';
    let loading=false,signature='',createPacket=null,offset=0;
    const prev=tasks.querySelector('[data-task-prev]'),next=tasks.querySelector('[data-task-next]');
    const drafts=new Map();
    const previousStates=new Map();
    const states={assigned:'Đang thực hiện',submitted:'Chờ phụ huynh duyệt',approved:'Đã thưởng giờ',rejected:'Cần làm thêm',cancelled:'Đã hủy'};
    async function refresh(){
      if(loading||document.hidden)return;loading=true;
      try{
        const data=await api(`/api/children/${tasks.dataset.childId}/tasks?offset=${offset}`);
        prev.disabled=offset===0;next.disabled=offset+data.items.length>=data.total_count;
        status.textContent=`${data.pending_count} nhiệm vụ chờ duyệt · Giờ thưởng vẫn tuân theo lịch tuần.`;
        tasks.querySelector('[data-task-page]').textContent=`${data.items.length?offset+1:0}–${offset+data.items.length} / ${data.total_count}`;
        if(list.contains(document.activeElement)&&document.activeElement.matches('textarea,input'))return;
        const nextSignature=JSON.stringify(data.items);if(nextSignature===signature)return;signature=nextSignature;
        for(const card of list.querySelectorAll('[data-task-id]')){const note=card.querySelector('[data-task-note]');if(note)drafts.set(Number(card.dataset.taskId),note.value);}
        const cards=data.items.map(item=>{
          const card=el('article',undefined,`task-card task-${item.status}`);card.dataset.taskId=item.id;
          if(canSubmit&&previousStates.get(item.id)&&previousStates.get(item.id)!=='approved'&&item.status==='approved'){card.classList.add('task-celebrate');result.textContent=`Giỏi quá! Con đã được duyệt thêm ${item.reward_minutes} phút hôm nay.`;}
          previousStates.set(item.id,item.status);
          const heading=el('div',undefined,'task-heading');heading.append(el('span','⭐','task-star'),el('h3',item.title),el('span',`+${item.reward_minutes} phút`,'reward-badge'));card.append(heading,el('span',states[item.status],'pill'),el('p',item.description||'Cùng làm từng việc nhỏ thôi nhé.'));
          if(item.child_note)card.append(el('p',`Con chia sẻ: ${item.child_note}`,'task-note'));
          if(item.parent_response)card.append(el('p',`Phụ huynh: ${item.parent_response}`,'task-note'));
          const actions=parent?(item.status==='submitted'?['approve','reject','cancel']:['assigned','rejected'].includes(item.status)?['cancel']:[]):canSubmit&&['assigned','rejected'].includes(item.status)?['submit']:[];
          if(actions.length){const label=el('label',parent?'Lời nhắn cho con':'Con muốn chia sẻ gì?'),note=el('textarea');note.rows=2;note.maxLength=500;note.dataset.taskNote='';note.value=drafts.get(item.id)||'';label.append(note);card.append(label);const row=el('div',undefined,'task-actions');for(const action of actions){const button=el('button',({approve:'Duyệt & thưởng giờ',reject:'Nhờ con làm thêm',cancel:'Hủy nhiệm vụ',submit:'Con đã làm xong'})[action],'button small');button.type='button';button.dataset.taskAction=action;row.append(button);}card.append(row);}else drafts.delete(item.id);
          return card;
        });
        list.replaceChildren(...(cards.length?cards:[el('p',parent?'Chưa có nhiệm vụ. Hãy giao một việc nhỏ phù hợp với con.':'Chưa có nhiệm vụ mới. Con có thể nhờ phụ huynh giao một việc nhỏ nhé.','friendly-empty')]));
        status.textContent=`${data.pending_count} nhiệm vụ chờ duyệt · Giờ thưởng vẫn tuân theo lịch tuần.`;
      }catch(error){status.textContent=error.message;}finally{loading=false;}
    }
    tasks.querySelector('#create-task')?.addEventListener('submit',async event=>{
      event.preventDefault();const form=event.currentTarget,button=form.querySelector('[type=submit]');if(button.disabled)return;
      button.disabled=true;result.textContent='Đang gửi nhiệm vụ…';
      try{
        const values=Object.fromEntries(new FormData(form));values.reward_minutes=Number(values.reward_minutes);
        const fingerprint=JSON.stringify(values);if(createPacket?.fingerprint!==fingerprint)createPacket={fingerprint,key:Array.from(crypto.getRandomValues(new Uint8Array(16)),value=>value.toString(16).padStart(2,'0')).join('')};
        await post(`/api/children/${tasks.dataset.childId}/tasks`,{...values,idempotency_key:createPacket.key});form.reset();createPacket=null;result.textContent='Đã giao nhiệm vụ cho con.';signature='';offset=0;await refresh();
      }catch(error){result.textContent=error.message;}finally{button.disabled=false;}
    });
    list.addEventListener('click',async event=>{
      const button=event.target.closest('[data-task-action]');if(!button||button.disabled)return;
      if(button.dataset.taskAction==='cancel'&&!confirm('Hủy nhiệm vụ này? Con sẽ không thể gửi hoàn thành để nhận thưởng cho nhiệm vụ đã hủy.'))return;
      const card=button.closest('[data-task-id]'),buttons=card.querySelectorAll('button');buttons.forEach(item=>item.disabled=true);
      try{await post(`/api/children/${tasks.dataset.childId}/tasks/${card.dataset.taskId}`,{action:button.dataset.taskAction,note:card.querySelector('[data-task-note]')?.value||''});button.blur();signature='';result.textContent='Đã ghi nhận và gửi phản hồi.';await refresh();document.dispatchEvent(new Event('ogk:refresh-requests'));}catch(error){result.textContent=error.message;}finally{buttons.forEach(item=>item.disabled=false);}
    });
    prev.addEventListener('click',()=>{if(!loading){offset=Math.max(0,offset-20);signature='';refresh();}});next.addEventListener('click',()=>{if(!loading){offset+=20;signature='';refresh();}});
    refresh();setInterval(refresh,5000);
  }
  const groups=document.querySelector('#group-budgets');
  if(groups){let busy=false;const refresh=async()=>{if(busy||document.hidden)return;busy=true;try{const data=await api(`/api/children/${groups.dataset.childId}/budgets`),cards=[];for(const [key,label] of Object.entries(data.labels)){if(!(key in data.limits)&&!data.used_seconds[key])continue;const used=data.used_seconds[key]||0,limit=data.limits[key];const card=el('article',undefined,'budget-card');card.append(el('strong',label),el('p',`${fmt(used)} / ${limit==null?'không giới hạn riêng':`${limit} phút`}`));if(limit!=null){const progress=el('progress');progress.max=limit*60;progress.value=Math.min(used,limit*60);progress.setAttribute('aria-label',`${label}: đã dùng ${fmt(used)}`);card.append(progress);}cards.push(card);}groups.querySelector('[data-group-list]').replaceChildren(...(cards.length?cards:[el('p','Chưa đặt ngân sách nhóm. Phụ huynh có thể cấu hình trong Luật sử dụng.','friendly-empty')]));groups.querySelector('[data-group-status]').textContent=`Ngày ${data.day} · Số liệu nhóm không thay tổng quota.`;}catch(error){groups.querySelector('[data-group-status]').textContent=error.message;}finally{busy=false;}};refresh();setInterval(refresh,10000);}
  const report=document.querySelector('#shared-report');
  if(report){
    const select=report.querySelector('#report-period'),status=report.querySelector('#report-status'),download=report.querySelector('#report-download');let current=null,generation=0;
    const renderList=(id,items,text)=>{document.querySelector(id).replaceChildren(...(items.length?items.map(item=>el('li',text(item))):[el('li','Chưa có dữ liệu trong khoảng này.')]));};
    async function refresh(){const request=++generation,period=select.value;download.disabled=true;current=null;status.textContent='Đang tải báo cáo…';try{const data=await api(`/api/children/${report.dataset.childId}/report?period_days=${period}`);if(request!==generation)return;if(!Array.isArray(data.weeks)||!data.period_days)throw new Error('Server chưa nạp bản mới. Khởi động lại server rồi tải trang.');current=data;download.disabled=false;status.textContent=`Tổng ${fmt(data.total_seconds)} trong ${data.period_days} ngày · Giờ Việt Nam.`;
      report.querySelector('#report-days').replaceChildren(...data.days.map(day=>{const row=el('tr');row.append(el('td',day.date),el('td',Math.floor(day.duration_sec/60)));return row;}));
      const max=Math.max(1,...data.weeks.map(week=>week.duration_sec));report.querySelector('#report-weeks').replaceChildren(...data.weeks.map(week=>{const row=el('div',undefined,'weekly-row');const label=el('span',`${week.from} → ${week.to}`),track=el('span',undefined,'weekly-track'),bar=el('span');bar.style.width=`${week.duration_sec/max*100}%`;track.append(bar);row.append(label,track,el('strong',fmt(week.duration_sec)));return row;}));
      renderList('#report-apps',data.top_apps,item=>`${item.name}: ${fmt(item.duration_sec)}`);renderList('#report-domains',data.top_domains,item=>`${item.name}: ${item.observations} lượt`);report.querySelector('#report-blocked').textContent=`${data.blocked_observations} lượt hạn chế. DNS chỉ ghi nhận metadata có giới hạn lấy mẫu.`;
    }catch(error){if(request===generation)status.textContent=error.message;}}
    select.addEventListener('change',refresh);document.addEventListener('ogk:refresh-requests',refresh);refresh();
    report.querySelector('#report-download').addEventListener('click',()=>{if(!current){status.textContent='Hãy chờ báo cáo tải xong trước khi tải file.';return;}const url=URL.createObjectURL(new Blob([JSON.stringify(current,null,2)],{type:'application/json'})),a=el('a');a.href=url;a.download=`OGK-report-${report.dataset.childId}-${current.period_days}days.json`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);});
    report.querySelector('#report-download-csv')?.addEventListener('click',()=>{const period=select.value;const a=el('a');a.href=`/api/children/${report.dataset.childId}/report.csv?period_days=${encodeURIComponent(period)}`;a.download=`ogk-report-${report.dataset.childId}-${period}days.csv`;a.click();});
  }
  const audit=document.querySelector('#complete-audit');
  if(audit){
    let offset=0,busy=false,signature='',cachedItems=[];
    const prev=audit.querySelector('[data-audit-prev]'),next=audit.querySelector('[data-audit-next]'),status=audit.querySelector('[data-audit-status]'),filter=audit.querySelector('[data-audit-filter]');
    const actionGroup=action=>{
      if(action.includes('policy')||action.includes('budget')||action==='task_reward_granted')return 'policy';
      if(action.startsWith('request_'))return 'request';
      if(action.startsWith('task_'))return 'task';
      return 'profile';
    };
    const renderAudit=()=>{
      const mode=filter?.value||'all';
      const filtered=mode==='all'?cachedItems:cachedItems.filter(item=>actionGroup(item.action)===mode);
      const openIds=new Set([...audit.querySelectorAll('details[open][data-audit-id]')].map(node=>node.dataset.auditId));
      audit.querySelector('[data-audit-list]').replaceChildren(...(filtered.length?filtered.map(item=>{const li=el('li'),details=el('details');details.dataset.auditId=String(item.id);details.open=openIds.has(String(item.id));details.append(el('summary',`${new Date(item.created_at).toLocaleString('vi-VN')} · ${({task_created:'Giao nhiệm vụ',task_submitted:'Con báo đã hoàn thành',task_approved:'Đã duyệt nhiệm vụ',task_rejected:'Nhờ con làm thêm',task_cancelled:'Hủy nhiệm vụ',task_reward_granted:'Cộng giờ thưởng',child_profile_updated:'Sửa thông tin hồ sơ',device_profile_updated:'Đổi tên thiết bị',update_policy:'Cập nhật luật sử dụng',pairing_consent:'Đồng ý ghép Agent',device_enrolled:'Đã ghép thiết bị',device_revoked:'Thu hồi thiết bị',avatar_updated:'Đổi nhân vật',request_approved:'Duyệt yêu cầu',request_denied:'Phản hồi từ chối',seed_demo:'Khởi tạo dữ liệu mẫu'})[item.action]||item.action.replaceAll('_',' ')}`),el('p',`Người thực hiện: ${item.actor} · IP: ${item.source_ip}`),el('pre',`Trước: ${JSON.stringify(item.old_value,null,2)}\nSau: ${JSON.stringify(item.new_value,null,2)}`));li.append(details);return li;}):[el('li','Không có mục nhật ký phù hợp bộ lọc trên trang này.','muted')]));
    };
    async function refresh(){if(busy)return;busy=true;prev.disabled=true;next.disabled=true;try{const data=await api(`/api/children/${audit.dataset.childId}/audit?offset=${offset}&limit=20`);const nextSignature=JSON.stringify(data.items);if(nextSignature!==signature){cachedItems=data.items;renderAudit();signature=nextSignature;}status.textContent=data.items.length?'Chỉ gồm thay đổi thuộc hồ sơ này.':'Chưa có thay đổi trong mục này.';audit.querySelector('[data-audit-page]').textContent=`${data.items.length?offset+1:0}–${offset+data.items.length} / ${data.total_count}`;prev.disabled=offset===0;next.disabled=offset+data.items.length>=data.total_count;}catch(error){status.textContent=error.message;}finally{busy=false;}}
    filter?.addEventListener('change',renderAudit);
    prev.addEventListener('click',()=>{offset=Math.max(0,offset-20);refresh();});next.addEventListener('click',()=>{offset+=20;refresh();});audit.querySelector('[data-audit-refresh]').addEventListener('click',refresh);document.addEventListener('ogk:refresh-requests',()=>{if(offset===0)refresh();});refresh();setInterval(()=>{if(!document.hidden&&offset===0)refresh();},10000);
  }
})();
