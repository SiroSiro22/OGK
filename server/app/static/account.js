(() => {
  const message=data=>typeof data.detail==='string'?data.detail:(data.detail||[]).map(item=>item.msg).join('; ')||'Không thể xử lý, vui lòng thử lại.';
  const showCode=code=>{document.querySelector('[data-recovery-code]').textContent=code;};
  const register=document.querySelector('#register-form'),recover=document.querySelector('#recover-form');
  for(const [form,path,statusId] of [[register,'/auth/register','register-message'],[recover,'/auth/recover','recover-message']]){
    if(!form)continue;
    form.addEventListener('submit',async event=>{
      event.preventDefault();const button=form.querySelector('[type="submit"]');if(button.disabled)return;button.disabled=true;
      const status=document.getElementById(statusId);status.textContent='Đang xử lý…';status.classList.remove('is-error');
      try{
        const values=Object.fromEntries(new FormData(form));if(register===form)values.consent=form.elements.consent.checked;
        const password=values.password??values.new_password;
        if(password!==values.password_confirm)throw new Error('Hai lần nhập mật khẩu chưa khớp.');
        const response=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(values)});const data=await response.json();if(!response.ok)throw new Error(message(data));
        form.reset();form.hidden=true;document.querySelector('#auth-success').hidden=false;showCode(data.recovery_code);
        if(data.email)document.querySelector('#auth-success-message').textContent=`Đã tạo tài khoản cho ${data.email}. Bạn có thể đăng nhập và tạo hồ sơ cho con.`;
      }catch(error){status.textContent=error.message;status.classList.add('is-error');}finally{button.disabled=false;}
    });
  }
  document.querySelectorAll('[data-copy-recovery]').forEach(button=>button.addEventListener('click',async()=>{const code=document.querySelector('[data-recovery-code]').textContent;try{await navigator.clipboard.writeText(code);button.textContent='Đã sao chép — hãy lưu mã ở nơi riêng tư';}catch{button.textContent='Hãy chọn và sao chép mã phía trên';}}));
  const profile=document.querySelector('#parent-profile-form');
  if(profile){
    fetch('/auth/profile').then(async response=>{const data=await response.json();if(!response.ok)throw new Error(message(data));document.querySelector('#profile-email').value=data.email;for(const key of ['full_name','phone','relationship'])profile.elements[key].value=data[key];document.querySelector('#recovery-configured').textContent=data.recovery_configured?'Bạn đã có mã khôi phục. Chỉ tạo lại nếu cần thay mã.':'Chưa có mã khôi phục; bạn có thể tạo bằng mật khẩu hiện tại.';}).catch(error=>document.querySelector('#profile-message').textContent=error.message);
    profile.addEventListener('submit',async event=>{event.preventDefault();const button=profile.querySelector('[type="submit"]');if(button.disabled)return;button.disabled=true;const status=document.querySelector('#profile-message');try{const response=await fetch('/auth/profile',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(Object.fromEntries(new FormData(profile)))});const data=await response.json();if(!response.ok)throw new Error(message(data));status.textContent='Đã lưu thông tin phụ huynh.';document.querySelectorAll('[data-parent-name]').forEach(element=>element.textContent=data.full_name);}catch(error){status.textContent=error.message;}finally{button.disabled=false;}});
  }
  const codeForm=document.querySelector('#recovery-code-form');
  codeForm?.addEventListener('submit',async event=>{event.preventDefault();const button=codeForm.querySelector('[type="submit"]');if(button.disabled)return;button.disabled=true;const status=document.querySelector('#recovery-code-message');try{const response=await fetch('/auth/recovery-code',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(Object.fromEntries(new FormData(codeForm)))});const data=await response.json();if(!response.ok)throw new Error(message(data));codeForm.reset();document.querySelector('#profile-recovery-result').hidden=false;showCode(data.recovery_code);status.textContent='Mã cũ đã vô hiệu. Hãy lưu mã mới.';}catch(error){status.textContent=error.message;}finally{button.disabled=false;}});
})();
