/* Navigation and metadata editors. Unsaved drafts stay in RAM only. */
(() => {
  'use strict';
  const dirty = new Set(), policy = document.querySelector('#policy-form');
  policy?.addEventListener('input', () => dirty.add(policy));
  policy?.addEventListener('change', () => dirty.add(policy));
  policy?.addEventListener('click', event => {
    if (event.target.closest('#apply-daily-window,#add-app-rule,.remove-app-rule')) dirty.add(policy);
  });
  document.addEventListener('ogk:policy-loaded', () => dirty.delete(policy));
  window.addEventListener('beforeunload', event => {if (dirty.size) {event.preventDefault(); event.returnValue = '';}});
  const nav = document.querySelector('.section-nav');
  const links = nav ? [...nav.querySelectorAll('a')] : [];
  const sections = links.map(link => document.getElementById(link.hash.slice(1))).filter(Boolean);
  let scheduled = false;
  function selectSection() {
    const marker = (nav?.getBoundingClientRect().bottom || 0) + 100;
    const current = sections.filter(section => section.getBoundingClientRect().top <= marker).at(-1) || sections[0];
    for (const link of links) {
      if (current?.id === link.hash.slice(1)) link.setAttribute('aria-current', 'location'); else link.removeAttribute('aria-current');
    }
    scheduled = false;
  }
  addEventListener('scroll', () => {if (!scheduled) {scheduled = true; requestAnimationFrame(selectSection);}}, {passive:true});
  addEventListener('resize', selectSection); selectSection();
  function openFragment() {
    const target = document.getElementById(location.hash.slice(1));
    if (!target) return;
    if (target.tagName === 'DETAILS') target.open = true;
    for (let parent = target.parentElement; parent; parent = parent.parentElement) if (parent.tagName === 'DETAILS') parent.open = true;
  }
  addEventListener('hashchange', openFragment); openFragment();
  try {
    if (sessionStorage.getItem('ogk-metadata-saved') === '1') {
      sessionStorage.removeItem('ogk-metadata-saved');
      const toast = document.querySelector('#toast');
      if (toast) {toast.textContent = 'Đã lưu thông tin và cập nhật toàn bộ trang.'; toast.classList.add('show'); setTimeout(() => toast.classList.remove('show'), 4000);}
    }
  } catch { /* Storage is optional. No profile data is saved here. */ }
  const errorText = data => typeof data.detail === 'string' ? data.detail :
    Array.isArray(data.detail) ? `Kiểm tra lại thông tin: ${data.detail.map(item => item.msg).join('; ')}` : 'Chưa xử lý được. Hãy thử lại.';
  for (const form of document.querySelectorAll('[data-metadata-form]')) {
    const output = form.querySelector('[data-metadata-status]');
    const submit = form.querySelector('[type="submit"]'), reload = form.querySelector('[data-metadata-reload]');
    let busy = false;
    form.addEventListener('input', () => dirty.add(form));
    function setBusy(value) {busy = value; submit.disabled = value; reload.disabled = value; form.setAttribute('aria-busy', String(value));}
    async function request(options) {
      const controller = new AbortController(), timeout = setTimeout(() => controller.abort(), 10000);
      try {
        const response = await fetch(form.dataset.endpoint, {...options, signal:controller.signal, cache:'no-store'});
        const data = await response.json();
        if (!response.ok) throw new Error(response.status === 401 ? 'Phiên đăng nhập đã hết. Hãy đăng nhập lại trước khi lưu.' : errorText(data));
        return data;
      } finally {clearTimeout(timeout);}
    }
    reload.addEventListener('click', async () => {
      if (busy || (dirty.has(form) && !confirm('Tải thông tin mới sẽ bỏ thay đổi chưa lưu trong form này. Bạn muốn tiếp tục?'))) return;
      setBusy(true); output.textContent = 'Đang tải thông tin mới…';
      try {
        const data = await request({method:'GET'});
        for (const name of ['name','age']) if (form.elements.namedItem(name)) form.elements.namedItem(name).value = data[name];
        form.dataset.revision = String(data.profile_revision); dirty.delete(form);
        output.textContent = 'Đã tải bản mới. Bạn có thể chỉnh sửa rồi lưu.';
      } catch (error) {output.textContent = error.name === 'AbortError' ? 'Kết nối quá lâu. Thông tin đang nhập được giữ.' : error.message;}
      finally {setBusy(false);}
    });
    form.addEventListener('submit', async event => {
      event.preventDefault(); if (busy) return;
      setBusy(true); output.textContent = 'Đang lưu…';
      const payload = Object.fromEntries(new FormData(form));
      if ('age' in payload) payload.age = Number(payload.age);
      payload.expected_revision = Number(form.dataset.revision);
      try {
        const data = await request({method:'PUT', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)});
        form.dataset.revision = String(data.profile_revision); dirty.delete(form);
        output.textContent = 'Đã lưu. Đang cập nhật trang…';
        if (dirty.size) {
          output.textContent = 'Đã lưu. Các mục đang sửa khác được giữ. ';
          const link = document.createElement('a'); link.href = location.href; link.textContent = 'Tải lại trang sau khi lưu các mục còn lại.'; output.append(link);
        } else {
          try {sessionStorage.setItem('ogk-metadata-saved', '1');} catch {}
          location.reload();
        }
      } catch (error) {output.textContent = error.name === 'AbortError' ? 'Kết nối quá lâu; kết quả chưa rõ. Tải thông tin mới trước khi thử lại.' : error.message;}
      finally {setBusy(false);}
    });
  }
})();
