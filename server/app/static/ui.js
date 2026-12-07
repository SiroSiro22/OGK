/* UI preferences are cosmetic only. No analytics or remote assets. */
(() => {
  const svgNS='http://www.w3.org/2000/svg';
  const icon=name=>{const svg=document.createElementNS(svgNS,'svg');svg.setAttribute('class','ui-icon');svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');svg.setAttribute('focusable','false');const use=document.createElementNS(svgNS,'use');use.setAttribute('href',`#icon-${name}`);svg.append(use);return svg;};
  const read=key=>{try{return localStorage.getItem(key);}catch{return null;}};
  const store=(key,value)=>{try{localStorage.setItem(key,value);}catch{}};
  const reduced=matchMedia('(prefers-reduced-motion: reduce)');
  let paused=read('ogk-ui-motion')==='paused'||reduced.matches;
  const BUDDIES={
    cat:{name:'Mèo Mây',pick:'Mèo Mây ở đây để lắng nghe con.',wave:'Meo! Chúc con một ngày học vui, nghỉ khỏe.'},
    dog:{name:'Cún Nắng',pick:'Cún Nắng sẵn sàng đồng hành cùng con!',wave:'Gâu gâu! Cùng làm từng việc nhỏ thôi nhé.'},
    rabbit:{name:'Thỏ Bông',pick:'Thỏ Bông rất vui được học cùng con!',wave:'Nhảy tót nào! Nghỉ mắt chút rồi học tiếp nhé.'},
    panda:{name:'Gấu Trúc',pick:'Gấu Trúc cổ vũ cho con mỗi ngày!',wave:'Chậm mà chắc! Con đang làm rất tốt đấy.'},
  };
  const savedBuddy=read('ogk-ui-buddy');
  let buddy=savedBuddy&&BUDDIES[savedBuddy]?savedBuddy:'cat';

  function applyMotion(){
    document.body.classList.toggle('motion-paused',paused||reduced.matches);
    for(const button of document.querySelectorAll('[data-motion-toggle]')){
      button.hidden=!document.querySelector('.pet-svg');
      const stopped=paused||reduced.matches;
      button.setAttribute('aria-pressed',String(stopped));
      const label=stopped?(reduced.matches?'Chuyển động đã giảm theo thiết bị':'Bật hoạt hình'):'Tạm dừng hoạt hình';
      button.setAttribute('aria-label',label);button.title=label;
      button.querySelector('[data-motion-label]').textContent=label;
      button.querySelector('use').setAttribute('href',stopped?'#icon-play':'#icon-pause');
    }
  }
  function applyBuddy(){
    for(const stage of document.querySelectorAll('[data-buddy-stage]')){
      for(const character of stage.querySelectorAll('[data-buddy]'))character.hidden=character.dataset.buddy!==buddy;
      stage.querySelector('[data-buddy-name]').textContent=(BUDDIES[buddy]||BUDDIES.cat).name;
    }
    for(const button of document.querySelectorAll('[data-buddy-choice]'))button.setAttribute('aria-pressed',String(button.dataset.buddyChoice===buddy));
  }
  function showPassword(button,input,show){
    input.type=show?'text':'password';button.setAttribute('aria-pressed',String(show));button.setAttribute('aria-label',`${show?'Ẩn':'Hiện'} ${button.dataset.passwordName||'mật khẩu'}`);button.querySelector('[data-password-label]').textContent=show?'Ẩn':'Hiện';button.querySelector('use').setAttribute('href',show?'#icon-eye-off':'#icon-eye');
  }

  function enhancePasswords(root){
    for(const input of root.querySelectorAll('input[type="password"]')){
      if(input.closest('.password-control'))continue;
      const caption=input.labels?.[0]?.textContent.replace(/\s+/g,' ').trim();
      if(caption&&!input.hasAttribute('aria-label'))input.setAttribute('aria-label',caption);
      if(!input.id){let index=0;while(document.getElementById(`password-field-${index}`))index++;input.id=`password-field-${index}`;}
      const control=document.createElement('span');control.className='password-control';input.before(control);control.append(input);
      const button=document.createElement('button');button.type='button';button.className='password-toggle';button.dataset.togglePassword=input.id;button.dataset.passwordName=input.name.toLowerCase().includes('pin')?'PIN':'mật khẩu';button.setAttribute('aria-controls',input.id);button.setAttribute('aria-pressed','false');button.setAttribute('aria-label',`Hiện ${button.dataset.passwordName}`);
      const text=document.createElement('span');text.dataset.passwordLabel='';text.textContent='Hiện';button.append(icon('eye'),text);control.append(button);
    }
  }
  const buttonIcon=label=>{
    for(const [pattern,name] of [[/Đăng nhập/i,'login'],[/Đăng xuất/i,'logout'],[/Mèo|Cún|Chào bạn/i,'paw'],[/Trang trước/i,'arrow-left'],[/Trang sau/i,'arrow-right'],[/Từ chối/i,'x'],[/Xóa|Xoá/i,'trash'],[/Gỡ khóa/i,'unlock'],[/khóa|khoá/i,'lock'],[/Tải|đồng bộ/i,'refresh'],[/mật khẩu|PIN/i,'key'],[/Thêm hồ sơ|Tạo hồ sơ/i,'user-plus'],[/Thêm|Cộng/i,'user-plus'],[/Gửi/i,'send'],[/Duyệt|Lưu|Đồng ý|Áp dụng/i,'check']])if(pattern.test(label))return name;
    return 'arrow-right';
  };
  function enhanceButtons(root){
    const buttons=[...(root.matches?.('button,a.button')?[root]:[]),...root.querySelectorAll('button,a.button')];
    for(const button of buttons){
      if(button.dataset.uiIcon||button.querySelector('svg')||button.matches('[data-motion-toggle],.notice-close,.back-to-top,.policy-subtab,.category-seg button,.login-role-tabs button,[data-quick-minutes],[data-age-preset],[data-schedule-preset],.sidebar-mode-toggle,#theme-toggle,.avatar-choice-card,[data-buddy-choice]'))continue;
      const label=button.textContent.trim();if(!label)continue;
      button.dataset.uiIcon='true';button.prepend(icon(buttonIcon(label)));
    }
  }
  document.addEventListener('click',event=>{
    const toggle=event.target.closest('[data-toggle-password]');
    if(toggle){
      const input=document.getElementById(toggle.dataset.togglePassword);if(!input)return;
      showPassword(toggle,input,input.type==='password');
    }
    const choice=event.target.closest('[data-buddy-choice]');
    if(choice){const next=choice.dataset.buddyChoice;buddy=BUDDIES[next]?next:'cat';store('ogk-ui-buddy',buddy);applyBuddy();const message=choice.closest('.buddy-widget').querySelector('[data-buddy-message]');message.textContent=BUDDIES[buddy].pick;}
    const wave=event.target.closest('[data-buddy-wave]');
    if(wave){const widget=wave.closest('.buddy-widget');widget.classList.remove('buddy-greeting');requestAnimationFrame(()=>widget.classList.add('buddy-greeting'));widget.querySelector('[data-buddy-message]').textContent=(BUDDIES[buddy]||BUDDIES.cat).wave;setTimeout(()=>widget.classList.remove('buddy-greeting'),1600);}
    if(event.target.closest('[data-motion-toggle]')){paused=reduced.matches?true:!paused;store('ogk-ui-motion',paused?'paused':'playing');applyMotion();}
    const shortcut=event.target.closest('[data-open-panel]');
    if(shortcut){const panel=document.getElementById(shortcut.dataset.openPanel);if(panel){event.preventDefault();panel.open=true;panel.scrollIntoView({behavior:paused||reduced.matches?'auto':'smooth',block:'center'});panel.querySelector('summary')?.focus({preventScroll:true});}}
  });
  document.addEventListener('reset',event=>{for(const button of event.target.querySelectorAll('[data-toggle-password]')){const input=document.getElementById(button.dataset.togglePassword);if(input)showPassword(button,input,false);}});
  reduced.addEventListener('change',applyMotion);
  enhancePasswords(document);enhanceButtons(document);applyBuddy();applyMotion();
  const observer=new MutationObserver(changes=>{for(const change of changes)for(const added of change.addedNodes)if(added.nodeType===1){enhancePasswords(added);enhanceButtons(added);}});
  observer.observe(document.body,{childList:true,subtree:true});
})();
