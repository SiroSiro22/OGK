/* OGK Modern UI Controller (v0.3.0) — Sidebar Tabs, Dark Mode, Drag-Paint Heatmap, Visual Toggles & SVG Ring. */
(() => {
  'use strict';

  /* 1. Light / Dark Mode Toggle */
  const themeBtn = document.querySelector('#theme-toggle');
  if (themeBtn) {
    const label = themeBtn.querySelector('[data-theme-label]');
    const svg = themeBtn.querySelector('svg');
    const SUN = '<circle cx="12" cy="12" r="5"/><line x1="12" y1="1" x2="12" y2="3"/><line x1="12" y1="21" x2="12" y2="23"/><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"/><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"/><line x1="1" y1="12" x2="3" y2="12"/><line x1="21" y1="12" x2="23" y2="12"/><line x1="4.22" y1="19.78" x2="5.64" y2="18.36"/><line x1="18.36" y1="5.64" x2="19.78" y2="4.22"/>';
    const MOON = '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>';
    const syncThemeUi = () => {
      const dark = document.documentElement.dataset.theme === 'dark';
      themeBtn.setAttribute('aria-pressed', String(dark));
      if (label) label.textContent = dark ? 'Giao diện sáng' : 'Giao diện tối';
      if (svg) svg.innerHTML = dark ? SUN : MOON;
    };
    themeBtn.addEventListener('click', () => {
      const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
      document.documentElement.dataset.theme = next;
      try { localStorage.setItem('ogk-theme', next); } catch {}
      syncThemeUi();
    });
    syncThemeUi();
  }

  /* 2. App Shell Sidebar Tab Controller */
  const shell = document.querySelector('[data-app-shell]');
  if (shell) {
    const stage = shell.querySelector('#app-stage');
    const tabs = [...shell.querySelectorAll('[data-tab-target]')];
    const blocks = [...stage.querySelectorAll('[data-tab-group]')];
    const showAllBtn = shell.querySelector('#sidebar-show-all');
    const modeKey = `ogk-tab:${shell.dataset.shellMode || 'parent'}`;
    let showAll = false;
    let activeTab = 'overview';

    const applyTab = (tabName, { persist = true, scrollTop = false } = {}) => {
      if (!tabs.some(btn => btn.dataset.tabTarget === tabName)) tabName = 'overview';
      activeTab = tabName;
      for (const btn of tabs) {
        const selected = !showAll && btn.dataset.tabTarget === activeTab;
        btn.classList.toggle('is-active', selected);
        btn.setAttribute('aria-selected', String(selected));
      }
      for (const block of blocks) {
        const visible = showAll || block.dataset.tabGroup === activeTab;
        block.dataset.tabHidden = visible ? 'false' : 'true';
      }
      if (showAllBtn) {
        showAllBtn.setAttribute('aria-pressed', String(showAll));
        showAllBtn.textContent = showAll ? 'Quay lại chế độ từng mục' : 'Xem tất cả trên một trang';
      }
      if (persist) {
        try { sessionStorage.setItem(modeKey, showAll ? '__all__' : activeTab); } catch {}
      }
      if (scrollTop) window.scrollTo({ top: 0, behavior: 'smooth' });
    };

    const revealElement = (el) => {
      if (!el) return;
      const group = el.closest('[data-tab-group]');
      if (group && !showAll) applyTab(group.dataset.tabGroup, { persist: true, scrollTop: false });
      if (el.tagName === 'DETAILS') el.open = true;
      for (let p = el.parentElement; p; p = p.parentElement) {
        if (p.tagName === 'DETAILS') p.open = true;
      }
    };

    tabs.forEach(btn => btn.addEventListener('click', () => {
      showAll = false;
      applyTab(btn.dataset.tabTarget, { persist: true, scrollTop: true });
    }));

    showAllBtn?.addEventListener('click', () => {
      showAll = !showAll;
      applyTab(activeTab, { persist: true, scrollTop: false });
    });

    // Intercept anchor links pointing to elements inside tabbed sections
    document.addEventListener('click', (event) => {
      const link = event.target.closest('a[href^="#"]');
      if (!link) return;
      const id = link.getAttribute('href').slice(1);
      if (!id) return;
      const target = document.getElementById(id);
      if (target && stage.contains(target)) {
        revealElement(target);
        requestAnimationFrame(() => target.scrollIntoView({ behavior: 'smooth', block: 'start' }));
      }
    });

    // Restore tab from hash or sessionStorage
    const hashTarget = location.hash ? document.getElementById(location.hash.slice(1)) : null;
    if (hashTarget && stage.contains(hashTarget)) {
      const group = hashTarget.closest('[data-tab-group]');
      applyTab(group ? group.dataset.tabGroup : 'overview', { persist: false });
      revealElement(hashTarget);
    } else {
      let saved = 'overview';
      try { saved = sessionStorage.getItem(modeKey) || 'overview'; } catch {}
      if (saved === '__all__') { showAll = true; applyTab('overview', { persist: false }); }
      else applyTab(saved, { persist: false });
    }

    // Sync pending request count to sidebar badge live
    const pendingCount = document.getElementById('pending-request-count');
    const sidebarBadge = document.getElementById('sidebar-pending-badge');
    if (pendingCount && sidebarBadge) {
      const syncBadge = () => {
        const count = Number(pendingCount.textContent.trim()) || 0;
        sidebarBadge.textContent = String(count);
        sidebarBadge.hidden = count <= 0;
      };
      new MutationObserver(syncBadge).observe(pendingCount, { childList: true, characterData: true, subtree: true });
      syncBadge();
    }
  }

  /* 3. Policy Sub-Tabs */
  const policySubtabs = [...document.querySelectorAll('[data-policy-tab]')];
  const policyPanes = [...document.querySelectorAll('[data-policy-pane]')];
  if (policySubtabs.length && policyPanes.length) {
    const activatePolicyPane = (name) => {
      for (const tab of policySubtabs) {
        const active = tab.dataset.policyTab === name;
        tab.classList.toggle('is-active', active);
        tab.setAttribute('aria-selected', String(active));
      }
      for (const pane of policyPanes) {
        pane.dataset.paneHidden = pane.dataset.policyPane === name ? 'false' : 'true';
      }
    };
    policySubtabs.forEach(tab => tab.addEventListener('click', () => activatePolicyPane(tab.dataset.policyTab)));
  }

  /* 4. Interactive Click-and-Drag 7x48 Schedule Heatmap Painting */
  const heatmapTable = document.querySelector('.schedule-heatmap-table');
  if (heatmapTable) {
    let painting = false;
    let paintValue = true;
    const setCell = (box, value) => {
      if (box.checked === value) return;
      box.checked = value;
      box.dispatchEvent(new Event('change', { bubbles: true }));
    };
    heatmapTable.addEventListener('mousedown', (event) => {
      const box = event.target.closest('input[type="checkbox"][data-day][data-slot]');
      if (!box || event.button !== 0) return;
      event.preventDefault();
      painting = true;
      paintValue = !box.checked;
      setCell(box, paintValue);
    });
    heatmapTable.addEventListener('mouseover', (event) => {
      if (!painting) return;
      const box = event.target.closest('input[type="checkbox"][data-day][data-slot]');
      if (box) setCell(box, paintValue);
    });
    window.addEventListener('mouseup', () => { painting = false; });
  }

  /* 5. Visual Web Category Segmented Controls synced with <select data-category> */
  const syncCategoryVisuals = () => {
    document.querySelectorAll('[data-cat-row]').forEach(row => {
      const select = row.querySelector('select[data-category]');
      if (!select) return;
      row.querySelectorAll('[data-choice]').forEach(btn => {
        btn.classList.toggle('is-selected', btn.dataset.choice === select.value);
      });
    });
  };
  document.querySelectorAll('[data-cat-row]').forEach(row => {
    const select = row.querySelector('select[data-category]');
    if (!select) return;
    row.querySelectorAll('[data-choice]').forEach(btn => {
      btn.addEventListener('click', () => {
        select.value = btn.dataset.choice;
        select.dispatchEvent(new Event('change', { bubbles: true }));
        syncCategoryVisuals();
      });
    });
  });
  document.addEventListener('ogk:policy-loaded', syncCategoryVisuals);
  document.querySelectorAll('[data-age-preset]').forEach(btn => {
    btn.addEventListener('click', () => requestAnimationFrame(syncCategoryVisuals));
  });
  syncCategoryVisuals();

  /* 6. Child View: Dynamic SVG Circular Progress Ring */
  const svgRing = document.querySelector('[data-svg-ring]');
  const countdownTrack = document.querySelector('.countdown-card [role="progressbar"]');
  if (svgRing) {
    const circle = svgRing.querySelector('.svg-ring-progress');
    const circumference = 2 * Math.PI * 64;
    if (circle) {
      circle.style.strokeDasharray = String(circumference);
      const updateRing = (percent) => {
        const clamped = Math.max(0, Math.min(100, Number(percent) || 0));
        circle.style.strokeDashoffset = String(circumference * (1 - clamped / 100));
        svgRing.classList.toggle('is-low', clamped <= 15);
      };
      updateRing(svgRing.dataset.initialPercent || 50);
      if (countdownTrack) {
        new MutationObserver(() => {
          updateRing(countdownTrack.getAttribute('aria-valuenow'));
        }).observe(countdownTrack, { attributes: true, attributeFilter: ['aria-valuenow'] });
      }
    }
  }

  /* 7. Login Page Segmented Role Tabs synced with #login-role */
  const loginRoleSelect = document.querySelector('#login-role');
  const loginTabs = [...document.querySelectorAll('[data-login-role-tab]')];
  if (loginRoleSelect && loginTabs.length) {
    const syncRoleTabs = () => {
      loginTabs.forEach(tab => {
        const active = tab.dataset.loginRoleTab === loginRoleSelect.value;
        tab.classList.toggle('is-active', active);
        tab.setAttribute('aria-selected', String(active));
      });
    };
    loginTabs.forEach(tab => tab.addEventListener('click', () => {
      loginRoleSelect.value = tab.dataset.loginRoleTab;
      loginRoleSelect.dispatchEvent(new Event('change', { bubbles: true }));
      syncRoleTabs();
    }));
    loginRoleSelect.addEventListener('change', syncRoleTabs);
    syncRoleTabs();
  }

  /* 8. Visual 3D Avatar Picker synced with #avatar-form select[name="avatar"] */
  const avatarForm = document.querySelector('#avatar-form');
  if (avatarForm) {
    const select = avatarForm.elements.avatar;
    const cards = [...avatarForm.querySelectorAll('[data-avatar-pick]')];
    const syncAvatarCards = () => {
      cards.forEach(card => {
        const selected = card.dataset.avatarPick === select.value;
        card.classList.toggle('is-selected', selected);
        card.setAttribute('aria-pressed', String(selected));
      });
    };
    cards.forEach(card => card.addEventListener('click', () => {
      select.value = card.dataset.avatarPick;
      select.dispatchEvent(new Event('change', { bubbles: true }));
      syncAvatarCards();
    }));
    select?.addEventListener('change', syncAvatarCards);
    syncAvatarCards();
  }
})();
