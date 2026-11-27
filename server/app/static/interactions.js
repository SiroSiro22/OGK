/* Local assets only. Browser timers are informational, never usage events. */
((root) => {
  'use strict';
  function countdownState(snapshot, elapsed, failed = false) {
    const age = Math.max(0, elapsed);
    const stale = failed || age >= snapshot.estimate_valid_seconds;
    const rate = snapshot.online && snapshot.allowed_now ? snapshot.active_devices : 0;
    const balance = Math.max(0, snapshot.remaining_seconds - Math.min(age, snapshot.estimate_valid_seconds) * rate);
    const seconds = Math.ceil(balance);
    const hours = Math.floor(seconds / 3600), minutes = Math.floor(seconds / 60) % 60;
    const text = `${hours ? `${hours}:` : ''}${String(hours ? minutes : Math.floor(seconds / 60)).padStart(2, '0')}:${String(seconds % 60).padStart(2, '0')}`;
    const status = stale ? 'Chờ đồng bộ lại · đồng hồ tạm dừng' :
      !snapshot.online ? 'Agent chưa kết nối · đồng hồ tạm dừng' :
      !snapshot.allowed_now ? 'Ngoài lịch cho phép · đồng hồ tạm dừng' :
      !snapshot.active_devices ? 'Bé đang nghỉ hoặc máy đã khóa · đồng hồ tạm dừng' :
      !seconds ? 'Đã hết thời gian hôm nay · bé có thể xin thêm giờ' :
      `Đang sử dụng · ước tính từ ${snapshot.active_devices} thiết bị`;
    return {seconds, balance, text, status, stale, running: !stale && rate > 0 && seconds > 0,
      percent: Math.max(0, Math.min(100, snapshot.quota_seconds ? seconds / snapshot.quota_seconds * 100 : 0))};
  }
  function reconcileCountdown(previous, incoming, elapsed) {
    // A heartbeat can arrive before the next usage batch. Keep a continuous
    // estimate rather than jumping backwards every five seconds while active.
    const continuous = previous && previous.child_id === incoming.child_id &&
      previous.usage_date === incoming.usage_date && previous.policy_version === incoming.policy_version &&
      previous.quota_seconds === incoming.quota_seconds && incoming.used_seconds >= previous.used_seconds &&
      previous.online && incoming.online && previous.allowed_now && incoming.allowed_now &&
      previous.active_devices === incoming.active_devices && incoming.active_devices > 0;
    return continuous ? {...incoming, remaining_seconds: Math.min(incoming.remaining_seconds, countdownState(previous, elapsed).balance)} : incoming;
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = {countdownState, reconcileCountdown};
  if (!root.document) return;
  const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches || document.body.classList.contains('motion-paused');
  const top = document.querySelector('#back-to-top'), progress = document.querySelector('#reading-progress-fill');
  let frame = false;
  function scrollState() {
    const height = document.documentElement.scrollHeight - innerHeight;
    if (top) top.hidden = scrollY < 400;
    if (progress) progress.style.transform = `scaleX(${height > 0 ? Math.max(0, Math.min(1, scrollY / height)) : 0})`;
    frame = false;
  }
  addEventListener('scroll', () => {if (!frame) {frame = true; requestAnimationFrame(scrollState);}}, {passive: true});
  addEventListener('resize', scrollState); scrollState();
  top?.addEventListener('click', () => {window.scrollTo({top: 0, behavior: reduced() ? 'instant' : 'smooth'}); document.querySelector('.brand')?.focus({preventScroll: true});});
  const connection = document.querySelector('#connection-status');
  function connectivity() {if (connection) connection.hidden = navigator.onLine;}
  addEventListener('online', connectivity); addEventListener('offline', connectivity); connectivity();
  for (const input of document.querySelectorAll('#policy-form input[name="daily_limit_minutes"],#policy-form input[name="weekend_limit_minutes"],#policy-form input[name="warning_minutes"]')) {
    const title = input.labels?.[0]?.textContent.trim() || 'Số phút';
    const control = document.createElement('div'); control.className = 'quota-slider';
    const slider = document.createElement('input'); slider.type = 'range'; slider.min = input.min; slider.max = input.max; slider.step = '1';
    slider.setAttribute('aria-label', `Kéo điều chỉnh ${title.toLowerCase()}`);
    const output = document.createElement('span'); output.className = 'quota-slider-value';
    const sync = () => {slider.value = input.value; output.textContent = `${input.value} phút`; slider.setAttribute('aria-valuetext', `${input.value} phút`);};
    slider.addEventListener('input', () => {input.value = slider.value; input.dispatchEvent(new Event('input', {bubbles: true}));});
    input.addEventListener('input', sync); document.addEventListener('ogk:policy-loaded', sync);
    control.append(slider, output);
    const label = input.closest('label'), group = document.createElement('div'); group.className = 'quota-control';
    label.before(group); group.append(label, control); sync();
  }
  document.addEventListener('click', event => {
    const button = event.target.closest('button,a.button');
    if (!button || button.disabled || reduced()) return;
    button.getAnimations().filter(animation => animation.id === 'ogk-press').forEach(animation => animation.cancel());
    const effect = button.animate([{scale: '1'}, {scale: '.96'}, {scale: '1'}], {duration: 220, easing: 'ease-out'}); effect.id = 'ogk-press';
  });
  for (const card of document.querySelectorAll('[data-countdown-child]')) {
    let snapshot = null, received = 0, failed = false, busy = false, frozenAge = 0;
    const digits = card.querySelector('[data-countdown-value]'), label = card.querySelector('[data-countdown-status]');
    const track = card.querySelector('[role="progressbar"]'), fill = card.querySelector('[data-countdown-fill]');
    const refreshButton = card.querySelector('[data-countdown-refresh]');
    function render() {
      if (!snapshot) return;
      const state = countdownState(snapshot, failed ? frozenAge : (performance.now() - received) / 1000, failed);
      digits.textContent = state.text; digits.setAttribute('aria-label', `${state.seconds} giây còn lại`);
      if (label.textContent !== state.status) label.textContent = state.status;
      card.classList.toggle('countdown-running', state.running); card.classList.toggle('countdown-low', state.seconds <= 300);
      fill.style.width = `${state.percent}%`; track.setAttribute('aria-valuenow', String(Math.round(state.percent)));
      track.setAttribute('aria-valuetext', `${state.seconds} giây còn lại`);
    }
    async function refresh() {
      if (busy || document.hidden) return;
      busy = true; refreshButton.disabled = true; refreshButton.setAttribute('aria-busy', 'true');
      const controller = new AbortController(), timeout = setTimeout(() => controller.abort(), 8000);
      try {
        const response = await fetch(`/api/children/${card.dataset.countdownChild}/time-status`, {signal: controller.signal, cache: 'no-store'});
        if (!response.ok) throw new Error('Không tải được thời gian');
        const data = await response.json();
        if (data.child_id !== Number(card.dataset.countdownChild) ||
            !['remaining_seconds','quota_seconds','active_devices','estimate_valid_seconds'].every(key => Number.isFinite(data[key]) && data[key] >= 0) ||
            typeof data.allowed_now !== 'boolean' || typeof data.online !== 'boolean') throw new Error('Dữ liệu thời gian không hợp lệ');
        snapshot = reconcileCountdown(failed ? null : snapshot, data, (performance.now() - received) / 1000);
        received = performance.now(); failed = false;
      } catch {
        if (!failed) frozenAge = (performance.now() - received) / 1000;
        failed = true;
        if (!snapshot) label.textContent = 'Chưa kết nối được server. Bấm cập nhật để thử lại.';
      } finally {clearTimeout(timeout); busy = false; refreshButton.disabled = false; refreshButton.removeAttribute('aria-busy'); render();}
    }
    refreshButton.addEventListener('click', refresh);
    addEventListener('online', refresh);
    addEventListener('offline', () => {if (!failed) frozenAge = (performance.now() - received) / 1000; failed = true; render();});
    document.addEventListener('visibilitychange', () => {if (!document.hidden) {render(); refresh();}});
    refresh(); setInterval(() => {if (!document.hidden) render();}, 1000); setInterval(refresh, 5000);
  }
})(typeof window === 'undefined' ? globalThis : window);
