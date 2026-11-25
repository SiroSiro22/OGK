document.querySelector('#logout-button')?.addEventListener('click',async()=>{const response=await fetch('/auth/logout',{method:'POST'});if(response.ok)location.href='/login';});
document.querySelector('#change-password')?.addEventListener('submit',async event=>{event.preventDefault();const form=event.currentTarget;const button=form.querySelector('button');button.disabled=true;try{const response=await fetch('/auth/change-password',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(Object.fromEntries(new FormData(form)))});const data=await response.json();if(!response.ok)throw new Error(data.detail);location.href='/login';}catch(error){document.querySelector('#password-message').textContent=error.message;}finally{button.disabled=false;}});
const toast = (message, isError = false) => {
  const node = document.getElementById("toast");
  if (!node) return;
  node.textContent = message;
  node.className = `toast show ${isError ? "error" : ""}`;
  setTimeout(() => { node.className = "toast"; }, 3000);
};

const lines = (value) => value.split(/\r?\n/).map(v => v.trim()).filter(Boolean);
document.querySelector('#reset-child-pin')?.addEventListener('submit',async event=>{event.preventDefault();const form=event.currentTarget;const button=form.querySelector('button');button.disabled=true;try{const response=await fetch(`/api/children/${form.dataset.childId}/pin`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({pin:form.elements.pin.value})});const data=await response.json();if(!response.ok)throw new Error(typeof data.detail==='string'?data.detail:'PIN phải gồm 4–12 số.');form.reset();document.querySelector('#pin-result').textContent='Đã cấp lại PIN và đăng xuất các phiên của trẻ.';}catch(error){document.querySelector('#pin-result').textContent=error.message;}finally{button.disabled=false;}});

document.querySelector('#delete-profile')?.addEventListener('submit',async event=>{
  event.preventDefault();const form=event.currentTarget;const button=form.querySelector('button');button.disabled=true;
  try{const response=await fetch(`/api/children/${form.dataset.childId}`,{method:'DELETE',headers:{'X-Confirm-Delete':form.elements.confirmation.value}});const data=await response.json();if(!response.ok)throw new Error(data.detail);location.href='/';}catch(error){document.querySelector('#delete-result').textContent=error.message;button.disabled=false;}
});
document.querySelector('#create-profile')?.addEventListener('submit',async event=>{
  event.preventDefault();const form=event.currentTarget;const values=Object.fromEntries(new FormData(form));values.age=Number(values.age);const button=form.querySelector('button');button.disabled=true;
  try{const response=await fetch('/api/children',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(values)});const data=await response.json();if(!response.ok)throw new Error(typeof data.detail==='string'?data.detail:'Hãy kiểm tra tên, tuổi và PIN.');location.href='/?child_id='+data.id;}catch(error){document.querySelector('#create-result').textContent=error.message;button.disabled=false;}
});
document.querySelector('#add-device')?.addEventListener('submit',async event=>{
  event.preventDefault();const form=event.currentTarget;const button=form.querySelector('button');button.disabled=true;
  try{const response=await fetch(`/api/children/${form.dataset.childId}/devices`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:form.elements.name.value})});const data=await response.json();if(!response.ok)throw new Error(data.detail);location.href=`/?child_id=${data.child_id}&device_id=${encodeURIComponent(data.id)}`;}catch(error){document.querySelector('#add-device-result').textContent=error.message;button.disabled=false;}
});
const deletionList=document.querySelector('#deletion-status');
if(deletionList){const refresh=async()=>{try{const response=await fetch('/api/deletions');const rows=await response.json();if(!response.ok)throw new Error(rows.detail);deletionList.replaceChildren();for(const item of rows){const node=document.createElement('li');node.textContent=`${item.device_id}: ${{pending:'Chờ thiết bị kết nối và xóa cache',confirmed:'Thiết bị đã xác nhận xóa',manual_cleanup_required:'Token cũ không còn: cần dọn cache trực tiếp tại máy lab'}[item.status]}`;deletionList.append(node);}if(!rows.length)deletionList.textContent='Không có yêu cầu xóa.';}catch(error){deletionList.textContent=error.message;}};refresh();setInterval(refresh,15000);}

document.querySelectorAll('[data-device-action]').forEach(button=>button.addEventListener('click',async()=>{
  button.disabled=true;const output=document.querySelector('#device-result');
  try{const response=await fetch(`/api/devices/${encodeURIComponent(button.dataset.deviceId)}/${button.dataset.deviceAction}`,{method:'POST'});const data=await response.json();if(!response.ok)throw new Error(data.detail);output.textContent=data.code?`Mã ghép: ${data.code} · hết hạn sau 10 phút, dùng một lần.`:'Đã thu hồi token thiết bị.';}catch(error){output.textContent=error.message;}finally{button.disabled=false;}
}));
const sharedReport=document.querySelector('#shared-report');
document.querySelectorAll('[data-device-command]').forEach(button=>button.addEventListener('click',async()=>{
  const reason=document.querySelector('#command-reason').value.trim();const output=document.querySelector('#command-status');
  if(reason.length<3){output.textContent='Hãy nhập lý do ít nhất 3 ký tự.';return;}
  button.disabled=true;
  try{const response=await fetch(`/api/devices/${button.dataset.deviceId}/commands`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({idempotency_key:crypto.randomUUID(),kind:button.dataset.deviceCommand,reason})});const data=await response.json();if(!response.ok)throw new Error(data.detail);output.textContent='Đã ghi nhận lệnh, đang chờ Agent phản hồi.';}catch(error){output.textContent=error.message;}finally{button.disabled=false;}
}));
const commandList=document.querySelector('#command-history');
if(commandList){const update=async()=>{try{const response=await fetch(`/api/devices/${commandList.dataset.deviceId}/commands`);const rows=await response.json();if(!response.ok)return;commandList.replaceChildren();for(const row of rows){const node=document.createElement('li');node.textContent=`${row.kind}: ${{pending:'Đang chờ',applied:'Đã áp dụng',preview:'Preview, không thực thi',failed:'Chưa thực hiện được',expired:'Hết hạn'}[row.status]} · ${row.reason}`;commandList.append(node);}}catch{}};update();setInterval(update,2000);}
if(sharedReport){(async()=>{try{
  const response=await fetch(`/api/children/${sharedReport.dataset.childId}/report`);const data=await response.json();if(!response.ok)throw new Error(data.detail);
  document.querySelector('#report-status').textContent=`Tổng: ${Math.floor(data.total_seconds/60)} phút`;
  for(const day of data.days){const row=document.createElement('tr');for(const value of [day.date,Math.floor(day.duration_sec/60)]){const cell=document.createElement('td');cell.textContent=value;row.append(cell);}document.querySelector('#report-days').append(row);}
  for(const app of data.top_apps){const row=document.createElement('li');row.textContent=`${app.name}: ${Math.floor(app.duration_sec/60)} phút`;document.querySelector('#report-apps').append(row);}
  const heading=document.createElement('h3');heading.textContent='10 miền được ghi nhận nhiều nhất';sharedReport.append(heading);
  const domainList=document.createElement('ul');sharedReport.append(domainList);
  for(const domain of data.top_domains||[]){const row=document.createElement('li');row.textContent=`${domain.name}: ${domain.observations} lượt ghi nhận`;domainList.append(row);}
  const summary=document.createElement('p');summary.textContent=`${data.blocked_observations||0} lượt hạn chế được ghi nhận. DNS lấy mẫu tối đa một lượt/miền/loại/phút.`;sharedReport.append(summary);
}catch(error){document.querySelector('#report-status').textContent=error.message;}})();}

const policyForm = document.getElementById("policy-form");
if (policyForm) {
  const rulesNode=document.querySelector('#app-rules');
  rulesNode.addEventListener('click',event=>{if(event.target.closest('.remove-app-rule'))event.target.closest('.app-rule').remove();});
  document.querySelector('#add-app-rule').addEventListener('click',()=>{
    const row=document.createElement('div');row.className='app-rule';
    for(const [field,text] of [['name','Tên ứng dụng'],['sha256','SHA-256'],['action','Hành động'],['reason','Lý do']]){
      const label=document.createElement('label');label.textContent=text;
      const input=document.createElement(field==='action'?'select':'input');input.dataset.field=field;
      if(field==='action'){for(const [value,title] of [['block','Hạn chế'],['allow','Cho phép']]){const option=document.createElement('option');option.value=value;option.textContent=title;input.append(option);}}
      else{input.required=true;input.maxLength=field==='sha256'?64:field==='name'?128:250;if(field==='sha256')input.pattern='[a-fA-F0-9]{64}';if(field==='reason')input.minLength=3;}
      label.append(input);row.append(label);
    }
    const remove=document.createElement('button');remove.type='button';remove.className='remove-app-rule';remove.textContent='Xóa luật';row.append(remove);rulesNode.append(row);
  });
  document.querySelector('#apply-daily-window').addEventListener('click',()=>{
    const minutes=value=>Number(value.slice(0,2))*60+Number(value.slice(3));
    const start=minutes(policyForm.elements.allowed_start.value),end=minutes(policyForm.elements.allowed_end.value);
    policyForm.querySelectorAll('[data-day][data-slot]').forEach(box=>{const value=Number(box.dataset.slot)*30;box.checked=start<=end?start<=value&&value<end:value>=start||value<end;});
  });
  policyForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = new FormData(policyForm);
    const payload = {
      application_rules:Array.from(rulesNode.querySelectorAll('.app-rule'),row=>Object.fromEntries(Array.from(row.querySelectorAll('[data-field]'),input=>[input.dataset.field,input.value]))),
      safe_search:form.has('safe_search'),
      category_actions:Object.fromEntries(Array.from(policyForm.querySelectorAll('[data-category]'),input=>[input.dataset.category,input.value])),
      weekend_limit_minutes: Number(form.get('weekend_limit_minutes')),
      weekly_slots: Array.from({length:7},(_,day)=>Array.from({length:48},(_,slot)=>policyForm.querySelector(`[data-day="${day}"][data-slot="${slot}"]`).checked)),
      daily_limit_minutes: Number(form.get("daily_limit_minutes")),
      warning_minutes: Number(form.get("warning_minutes")),
      allowed_start: form.get("allowed_start"),
      allowed_end: form.get("allowed_end"),
      blocked_apps: lines(form.get("blocked_apps")),
      blocked_domains: lines(form.get("blocked_domains")),
      safe_domains: lines(form.get("safe_domains")),
    };
    const statusNode = document.getElementById("policy-status");
    statusNode.textContent = "Đang lưu…";
    try {
      const response = await fetch(`/api/children/${policyForm.dataset.childId}/policy`, {
        method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload)
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail?.[0]?.msg || data.detail || "Không thể lưu");
      statusNode.textContent = "Đã lưu và ghi nhật ký minh bạch.";
      toast("Đã cập nhật chính sách");
    } catch (error) {
      statusNode.textContent = error.message;
      toast(error.message, true);
    }
  });
}

document.querySelectorAll("[data-decision]").forEach((button) => {
  button.addEventListener("click", async () => {
    const card = button.closest("[data-request-id]");
    const responseText = card.querySelector(".response-input")?.value || "";
    button.disabled = true;
    try {
      const response = await fetch(`/api/requests/${card.dataset.requestId}/decision`, {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({decision: button.dataset.decision, response: responseText})
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Không thể xử lý");
      toast(button.dataset.decision === "approved" ? "Đã duyệt yêu cầu" : "Đã từ chối yêu cầu");
      setTimeout(() => location.reload(), 500);
    } catch (error) {
      button.disabled = false;
      toast(error.message, true);
    }
  });
});

const requestKind = document.getElementById("request-kind");
if (requestKind) {
  requestKind.addEventListener("change", () => {
    const wrongBlock = requestKind.value === "wrong_block";
    document.getElementById("minutes-field").hidden = wrongBlock;
    document.getElementById("subject-field").hidden = !wrongBlock;
  });
}

const childForm = document.getElementById("child-request-form");
if (childForm) {
  childForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = new FormData(childForm);
    const kind = form.get("kind");
    const payload = {
      kind,
      requested_minutes: kind === "extra_time" ? Number(form.get("requested_minutes")) : 0,
      subject: kind === "wrong_block" ? form.get("subject") : "",
      reason: form.get("reason"),
    };
    const statusNode = document.getElementById("request-status");
    statusNode.textContent = "Đang gửi…";
    try {
      const response = await fetch(`/api/children/${childForm.dataset.childId}/requests`, {
        method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload)
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail?.[0]?.msg || data.detail || "Không thể gửi");
      statusNode.textContent = "Đã gửi. Phụ huynh sẽ nhìn thấy yêu cầu này.";
      toast("Đã gửi yêu cầu");
      childForm.reset();
      setTimeout(() => location.reload(), 700);
    } catch (error) {
      statusNode.textContent = error.message;
      toast(error.message, true);
    }
  });
}

