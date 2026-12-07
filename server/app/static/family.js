(() => {
  const area=document.querySelector('#family-notifications');if(!area)return;
  const panel=document.querySelector('#family-panel'),cards=document.querySelector('#family-cards');
  let family=[],pending=[],busy=false;
  const seen=new Set();
  const el=(tag,text,css)=>{const item=document.createElement(tag);if(text!==undefined)item.textContent=text;if(css)item.className=css;return item;};
  const shortName=name=>name.replace(/^bé\s+/iu,'');
  const errorText=data=>typeof data.detail==='string'?data.detail:(data.detail||[]).map(row=>row.msg).join('; ');
  const safeAvatar=key=>['cat','dog','rabbit','panda','bear','fox','robot','astronaut'].includes(key)?key:'cat';
  const avatarImg=(key,size='sm')=>{const img=document.createElement('img');img.src=`/static/pets/${safeAvatar(key)}.png`;img.alt='';img.className=`avatar-3d avatar-3d-${size}`;img.decoding='async';return img;};
  const noticeBody=(child,item)=>`Bé ${shortName(child.name)} ${item.kind==='task'?`đã hoàn thành “${item.title}”, chờ duyệt ${item.reward_minutes} phút thưởng`:item.kind==='extra_time'?`muốn xin thêm ${item.requested_minutes} phút`:`muốn bỏ chặn ${item.subject}`}`;
  const setNoticeHeader=(node,child,item)=>{node.replaceChildren(avatarImg(child.avatar,'xs'),document.createTextNode(' '+noticeBody(child,item)));};
  function notify(){
    const ids=new Set(pending.map(item=>item.noticeKey));
    for(const key of seen)if(!ids.has(key))seen.delete(key);
    for(const notice of area.querySelectorAll('[data-notification-key]'))if(!ids.has(notice.dataset.notificationKey))notice.remove();
    for(const item of pending){
      const key=item.noticeKey,target=document.querySelector(item.kind==='task'?'#tasks-section':'#request-list'),rect=target?.getBoundingClientRect();
      const visible=rect&&rect.top<innerHeight&&rect.bottom>0;
      const same=String(item.child_id)===panel?.dataset.selectedChild;
      if(same&&visible){seen.add(key);for(const notice of area.querySelectorAll('[data-notification-key]'))if(notice.dataset.notificationKey===key)notice.remove();continue;}
      if(seen.has(key)||area.children.length>=4)continue;
      const child=family.find(row=>row.id===item.child_id);if(!child)continue;seen.add(key);
      const notice=el('section',undefined,'family-notice');notice.dataset.notificationKey=key;
      const heading=el('strong',undefined,'notice-heading');setNoticeHeader(heading,child,item);notice.append(heading);
      const link=el('a',item.kind==='task'?'Xem nhiệm vụ':'Xem yêu cầu','button small');link.href=`/?child_id=${child.id}${item.kind==='task'?'#tasks-section':'#requests-panel'}`;
      const close=el('button','×','notice-close');close.type='button';close.setAttribute('aria-label','Đóng thông báo');close.addEventListener('click',()=>notice.remove());notice.append(link,close);area.append(notice);
    }
  }
  function render(){
    if(cards)cards.replaceChildren(...family.map(child=>{
      const card=el('article',undefined,'family-card');card.classList.toggle('selected',String(child.id)===panel.dataset.selectedChild);
      const link=el('a',undefined,'family-card-title');link.href=`/?child_id=${child.id}`;link.append(avatarImg(child.avatar,'sm'),el('span',child.name));
      const status=el('p',child.status,'family-presence');status.classList.toggle('online',child.online);
      card.append(link,status,el('p',`Còn ${child.remaining_minutes} phút · Đã dùng ${Math.round(child.used_seconds/60)} phút`));
      const active=child.devices.find(device=>device.online&&device.current_app);
      if(active)card.append(el('small',`Ứng dụng gần đây: ${active.current_app}`));
      if(!child.devices.some(device=>device.paired))card.append(el('p','Chưa ghép Agent cho bé. Chọn hồ sơ này và tạo mã ghép; mở trang web không tự trừ giờ.','pairing-help'));
      for(const device of child.devices)for(const target of document.querySelectorAll('[data-device-presence]'))if(target.dataset.devicePresence===device.id){target.textContent=device.text;const dot=target.parentElement.querySelector('.status-dot');dot?.classList.toggle('online',device.online);}
      return card;
    }));
    notify();
    for(const notice of area.querySelectorAll('[data-notification-key]')){
      const item=pending.find(item=>item.noticeKey===notice.dataset.notificationKey),child=family.find(child=>child.id===item?.child_id);
      if(child)setNoticeHeader(notice.querySelector('strong'),child,item);
    }
  }
  async function refresh(){if(busy)return;busy=true;try{const response=await fetch('/api/family');if(!response.ok)throw new Error(response.status===404?'Server chưa nạp bản cập nhật. Hãy dừng rồi chạy lại run-server.ps1.':'Chưa cập nhật được trạng thái gia đình.');const data=await response.json();family=data.children;pending=[...data.pending_requests.map(item=>({...item,noticeKey:'request-'+item.id})),...(data.pending_tasks||[]).map(item=>({...item,kind:'task',noticeKey:'task-'+item.id}))];window.ogkFamily=family;render();document.querySelector('#family-status')?.replaceChildren('Cập nhật mỗi 5 giây · Thời gian tính từ Agent của từng bé.');}catch(error){document.querySelector('#family-status')?.replaceChildren(`${error.message} Trạng thái hiển thị có thể đã cũ.`);}finally{busy=false;}}
  window.ogkConfirmUnblock=async(item,hash)=>{
    const response=await fetch('/api/family');if(!response.ok)throw new Error('Không tải được danh sách bé để xác nhận.');family=(await response.json()).children;
    const child=family.find(row=>row.id===item.child_id);if(!child)throw new Error('Không tìm thấy hồ sơ trẻ.');
    return new Promise(resolve=>{
      const dialog=el('dialog',undefined,'unblock-dialog'),form=el('form');form.method='dialog';
      const title=el('h2',`Bạn có chắc muốn bỏ chặn ${item.subject} cho bé ${shortName(child.name)}?`);title.id='unblock-title';dialog.setAttribute('aria-labelledby',title.id);
      form.append(title,el('p',item.target_type==='domain'?'Cho phép miền này và miền con. Giới hạn thời gian và lịch tuần vẫn áp dụng.':`Chỉ bỏ chặn ${hash?`tệp SHA-256 ${hash.slice(0,12)}…`:'cảnh báo theo tên ứng dụng'}. Không gỡ các luật khác.`));
      const siblings=family.filter(row=>row.id!==item.child_id);
      if(siblings.length){const box=el('fieldset',undefined,'sibling-options');box.append(el('legend','Áp dụng thêm cho bé khác (tùy chọn)'));for(const sibling of siblings){const label=el('label'),checkbox=el('input');checkbox.type='checkbox';checkbox.value=sibling.id;label.append(checkbox,el('span',`Áp dụng cho cả bé ${shortName(sibling.name)} ${sibling.icon}`));box.append(label);}form.append(box);}
      const status=el('p',undefined,'muted');status.textContent='Chỉ áp dụng khi bạn bấm xác nhận. Agent nhận luật mới khi đồng bộ.';form.append(status);
      const actions=el('div',undefined,'decision-row'),cancel=el('button','Hủy','button secondary'),confirm=el('button','Xác nhận bỏ chặn','button primary');cancel.type='button';confirm.type='submit';actions.append(cancel,confirm);form.append(actions);dialog.append(form);document.body.append(dialog);
      let done=false;const finish=value=>{if(done)return;done=true;dialog.close();dialog.remove();resolve(value);};cancel.addEventListener('click',()=>finish(null));dialog.addEventListener('cancel',event=>{event.preventDefault();finish(null);});form.addEventListener('submit',event=>{event.preventDefault();finish([...form.querySelectorAll('input:checked')].map(input=>Number(input.value)));});dialog.showModal();cancel.focus();
    });
  };
  const avatars={cat:'🐱 Mèo',dog:'🐶 Cún',rabbit:'🐰 Thỏ',panda:'🐼 Gấu trúc',bear:'🐻 Gấu',fox:'🦊 Cáo',robot:'🤖 Robot',astronaut:'🧑‍🚀 Phi hành gia'};
  const create=document.querySelector('#create-profile');if(create){const label=el('label','Nhân vật của bé'),select=el('select');select.name='avatar';for(const [key,name]of Object.entries(avatars)){const option=el('option',name);option.value=key;select.append(option);}label.append(select);create.querySelector('[type=submit]').before(label);}
  document.querySelector('#avatar-form')?.addEventListener('submit',async event=>{event.preventDefault();const form=event.currentTarget,button=form.querySelector('[type=submit]');button.disabled=true;try{const response=await fetch(`/api/children/${form.dataset.childId}/avatar`,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({avatar:form.elements.avatar.value})});const data=await response.json();if(!response.ok)throw new Error(errorText(data));document.querySelectorAll('[data-child-avatar]').forEach(slot=>{const img=slot.querySelector('img');if(img)img.src=`/static/pets/${safeAvatar(data.avatar)}.png`;else slot.replaceChildren(avatarImg(data.avatar,'lg'));});document.querySelector('#avatar-status').textContent='Đã lưu nhân vật riêng cho bé.';await refresh();}catch(error){document.querySelector('#avatar-status').textContent=error.message;}finally{button.disabled=false;}});
  document.addEventListener('ogk:refresh-requests',refresh);document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh();});window.addEventListener('scroll',notify,{passive:true});refresh();setInterval(()=>{if(!document.hidden)refresh();},5000);
})();
