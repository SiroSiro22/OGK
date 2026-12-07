(() => {
  const root=document.querySelector('#totp-settings');if(!root)return;
  const message=root.querySelector('#totp-message'),setup=root.querySelector('#totp-setup'),disable=root.querySelector('#totp-disable'),pending=root.querySelector('#totp-pending');
  let expiryTimer=null;
  async function refresh(){try{const response=await fetch('/auth/totp'),data=await response.json();if(!response.ok)throw new Error(data.detail);root.querySelector('#totp-status').textContent=data.enabled?'Đang bật hai bước. Mỗi mã chỉ dùng một lần; chờ mã mới nếu vừa xác nhận.':'Chưa bật hai bước.';setup.hidden=data.enabled;disable.hidden=!data.enabled;}catch(error){message.textContent=error.message;}}
  for(const [id,path] of [['totp-setup','setup'],['totp-confirm','confirm'],['totp-disable','disable']]){
    const form=root.querySelector('#'+id);form.addEventListener('submit',async event=>{event.preventDefault();const button=form.querySelector('[type=submit]');if(button.disabled)return;button.disabled=true;message.textContent='Đang xử lý…';try{const response=await fetch('/auth/totp/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(Object.fromEntries(new FormData(form)))}),data=await response.json();if(!response.ok)throw new Error(typeof data.detail==='string'?data.detail:'Kiểm tra lại mật khẩu và mã 6 số.');form.reset();if(expiryTimer)clearTimeout(expiryTimer);if(path==='setup'){expiryTimer=setTimeout(()=>{pending.hidden=true;root.querySelector('#totp-secret').textContent='';message.textContent='Khóa chờ đã hết hạn. Hãy bắt đầu thiết lập lại.';},data.expires_in_seconds*1000);pending.hidden=false;root.querySelector('#totp-secret').textContent=data.secret;message.textContent='Nhập khóa vào ứng dụng xác thực rồi xác nhận mã.';}else{root.querySelector('#totp-secret').textContent='';pending.hidden=true;message.textContent=path==='confirm'?'Đã bật hai bước; các phiên đăng nhập khác đã được thu hồi.':'Đã tắt hai bước; các phiên khác đã được thu hồi.';await refresh();}}catch(error){message.textContent=error.message;}finally{button.disabled=false;}});
  }
  root.querySelector('#totp-copy-secret')?.addEventListener('click',async()=>{
    const secret=root.querySelector('#totp-secret')?.textContent?.trim();
    if(!secret)return;
    try{if(navigator.clipboard?.writeText){await navigator.clipboard.writeText(secret);message.textContent='Đã sao chép khóa TOTP vào bộ nhớ tạm.';}else{message.textContent='Hãy chọn và sao chép khóa thủ công.';}}catch{message.textContent='Không thể tự sao chép; hãy sao chép thủ công.';}
  });
  refresh();
})();
