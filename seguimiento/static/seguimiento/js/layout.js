/* ==========================================================================
   Layout Dashboard — Control del menú lateral móvil y confirmaciones seguras
   ========================================================================== */

(() => {
  const toggleBtn = document.querySelector('[data-sidebar-toggle]');
  const backdrop = document.querySelector('[data-sidebar-backdrop]');
  const sidebar = document.getElementById('app-sidebar');

  if (toggleBtn && sidebar) {
    function setOpen(open) {
      document.body.classList.toggle('sidebar-open', open);
      toggleBtn.setAttribute('aria-expanded', String(open));
      sidebar.inert = !open && window.innerWidth <= 959;
      if (open) sidebar.querySelector('a, button')?.focus();
      else toggleBtn.focus();
      if (backdrop) {
        backdrop.hidden = !open;
      }
    }

    const syncViewport = () => {
      sidebar.inert = window.innerWidth <= 959 && !document.body.classList.contains('sidebar-open');
      if (window.innerWidth > 959) {
        document.body.classList.remove('sidebar-open');
        if (backdrop) backdrop.hidden = true;
        toggleBtn.setAttribute('aria-expanded', 'false');
      }
    };
    syncViewport();
    window.addEventListener('resize', syncViewport);
    sidebar.querySelectorAll('a').forEach(link => link.addEventListener('click', () => setOpen(false)));
    toggleBtn.addEventListener('click', () => {
      setOpen(!document.body.classList.contains('sidebar-open'));
    });

    if (backdrop) {
      backdrop.addEventListener('click', () => setOpen(false));
    }

    document.addEventListener('keydown', (event) => {
      if (event.key === 'Tab' && document.body.classList.contains('sidebar-open')) {
        const focusable = [...sidebar.querySelectorAll('a, button, input, select')].filter(el => !el.disabled && el.offsetParent !== null);
        const first = focusable[0], last = focusable[focusable.length - 1];
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus(); }
        else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); }
      }
      if (event.key === 'Escape' && document.body.classList.contains('sidebar-open')) {
        setOpen(false);
      }
    });
  }

  const search = document.querySelector('[data-plantel-search]');
  if (search) {
    const rows = [...document.querySelectorAll('[data-plantel-row]')];
    const countEl = document.querySelector('[data-plantel-count]');
    const normalize = text => text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[.\-]/g, '');
    const filter = () => {
      const query = normalize(search.value.trim());
      let count = 0;
      rows.forEach(row => { row.hidden = !normalize(row.textContent).includes(query); if (!row.hidden) count++; });
      if (countEl) {
        countEl.textContent = count === 0 ? '0 resultados: no hay coincidencias.' : `${count} resultados visibles.`;
      }
    };
    search.addEventListener('input', filter);
  }

  document.addEventListener('click', (event) => {
    const trigger = event.target.closest('button[data-confirm], a[data-confirm]');
    if (!trigger) return;
    if (!window.confirm(trigger.dataset.confirm)) {
      event.preventDefault();
    }
  });

  document.addEventListener('submit', (event) => {
    const submitted = event.target;
    if (submitted.action && new URL(submitted.action, location.href).pathname === '/accounts/logout/') {
      for (const key of Object.keys(sessionStorage)) if (key.startsWith('cdh_pista_queue_')) sessionStorage.removeItem(key);
    }
    const form = event.target.closest('form[data-confirm]');
    if (!form) return;
    if (!window.confirm(form.dataset.confirm)) {
      event.preventDefault();
    }
  });

  document.querySelectorAll('[data-toggle-password]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const input = document.getElementById(btn.dataset.togglePassword);
      if (!input) return;
      const show = input.type === 'password';
      input.type = show ? 'text' : 'password';
      btn.setAttribute('aria-pressed', String(show));
      btn.setAttribute('aria-label', show ? 'Ocultar contraseña' : 'Mostrar contraseña');
      const eye = btn.querySelector('.icon-eye');
      const eyeOff = btn.querySelector('.icon-eye-off');
      if (eye) eye.hidden = show;
      if (eyeOff) eyeOff.hidden = !show;
    });
  });

  const loader = document.getElementById('page-loader');
  const loaderText = loader?.querySelector('[data-loader-text]');
  let loaderTimer = null;

  function hidePageLoader() {
    if (loaderTimer) {
      window.clearTimeout(loaderTimer);
      loaderTimer = null;
    }
    if (loader) loader.hidden = true;
    document.body.classList.remove('is-navigating');
    document.querySelectorAll('.is-loading').forEach((el) => el.classList.remove('is-loading'));
  }

  function showPageLoader(message, triggerEl) {
    if (!loader) return;
    if (loaderText) loaderText.textContent = message || 'Cargando vista...';
    loader.hidden = false;
    document.body.classList.add('is-navigating');
    if (triggerEl) triggerEl.classList.add('is-loading');
    if (loaderTimer) window.clearTimeout(loaderTimer);
    loaderTimer = window.setTimeout(hidePageLoader, 12000);
  }

  function isDownloadUrl(urlObj) {
    const path = urlObj.pathname.toLowerCase();
    if (path.includes('/exportar/') || path.includes('/plantilla/')) return true;
    if (path.endsWith('/archivo/') && urlObj.searchParams.get('ver') !== '1') return true;
    const fmt = (urlObj.searchParams.get('formato') || '').toLowerCase();
    if (fmt === 'pdf' || fmt === 'csv' || fmt === 'xlsx') return true;
    return false;
  }

  window.addEventListener('pageshow', (event) => {
    hidePageLoader();
    if (event.persisted) {
      window.location.reload();
    }
  });

  document.addEventListener('click', (event) => {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    const link = event.target.closest('a[href]');
    if (!link) return;
    const rawHref = (link.getAttribute('href') || '').trim();
    if (!rawHref || rawHref.startsWith('#') || link.hasAttribute('download') || (link.target && link.target !== '_self')) return;
    let targetUrl;
    try {
      targetUrl = new URL(link.href, window.location.href);
    } catch {
      return;
    }
    if (!['http:', 'https:'].includes(targetUrl.protocol) || targetUrl.origin !== window.location.origin) return;
    if (targetUrl.pathname === window.location.pathname && targetUrl.search === window.location.search && targetUrl.hash) return;
    if (isDownloadUrl(targetUrl)) return;

    const navLabel = link.classList.contains('nav-link') ? link.querySelector('span')?.textContent?.trim() : '';
    const msg = navLabel ? `Cargando ${navLabel}...` : 'Cargando vista...';
    showPageLoader(msg, link);
  });

  document.addEventListener('submit', (event) => {
    if (event.defaultPrevented) return;
    const form = event.target;
    if (!form || (form.target && form.target !== '_self')) return;
    const submitter = event.submitter;
    if (submitter && submitter.name === 'formato' && ['pdf', 'csv', 'xlsx'].includes((submitter.value || '').toLowerCase())) return;

    let actionUrl;
    try {
      actionUrl = new URL(form.action || window.location.href, window.location.href);
    } catch {
      actionUrl = window.location;
    }
    if (actionUrl.origin === window.location.origin && isDownloadUrl(actionUrl)) return;

    const method = (form.getAttribute('method') || 'get').toLowerCase();
    const isLogin = actionUrl.pathname.includes('/accounts/login');
    const isLogout = actionUrl.pathname.includes('/accounts/logout');
    const msg = isLogin ? 'Iniciando sesión...' : isLogout ? 'Cerrando sesión...' : method === 'post' ? 'Guardando cambios...' : 'Cargando resultados...';
    showPageLoader(msg, submitter || null);
  });
  document.querySelectorAll('select[data-auto-submit]').forEach((select) => {
    select.addEventListener('change', () => {
      if (select.form) {
        showPageLoader('Cargando deportista...', select);
        select.form.submit();
      }
    });
  });

  // Panel de diseño y temas (persistido en localStorage)
  const PREFS_KEY = 'cdh_ui_prefs';
  const DEFAULT_PREFS = { theme: 'light', density: 'comfortable', font: 'normal', layout: 'default' };
  const THEME_COLORS = { light: '#0c2d57', huachipato: '#07254d', dark: '#0b1322', contrast: '#000000' };
  const panel = document.getElementById('appearance-panel');
  const toggleButtons = [...document.querySelectorAll('[data-appearance-toggle]')];

  function loadPrefs() {
    try {
      const parsed = JSON.parse(window.localStorage.getItem(PREFS_KEY) || '{}');
      return {
        theme: ['light', 'dark', 'huachipato', 'contrast'].includes(parsed.theme) ? parsed.theme : DEFAULT_PREFS.theme,
        density: ['comfortable', 'compact'].includes(parsed.density) ? parsed.density : DEFAULT_PREFS.density,
        font: ['normal', 'large'].includes(parsed.font) ? parsed.font : DEFAULT_PREFS.font,
        layout: ['default', 'rail'].includes(parsed.layout) ? parsed.layout : DEFAULT_PREFS.layout,
      };
    } catch {
      return { ...DEFAULT_PREFS };
    }
  }

  function applyPrefs(prefs, save = true) {
    const root = document.documentElement;
    root.dataset.theme = prefs.theme;
    root.dataset.density = prefs.density;
    root.dataset.font = prefs.font;
    root.dataset.layout = prefs.layout;

    const metaTheme = document.querySelector('meta[name="theme-color"]');
    if (metaTheme) metaTheme.setAttribute('content', THEME_COLORS[prefs.theme] || '#0c2d57');

    if (panel) {
      panel.querySelectorAll('[data-pref-key]').forEach((btn) => {
        const key = btn.dataset.prefKey;
        btn.setAttribute('aria-pressed', String(prefs[key] === btn.dataset.prefValue));
      });
    }

    if (save) {
      try {
        window.localStorage.setItem(PREFS_KEY, JSON.stringify(prefs));
      } catch {
        // Ignorar storage bloqueado
      }
    }
    window.dispatchEvent(new CustomEvent('cdh:theme-change', { detail: prefs }));
  }

  let currentPrefs = loadPrefs();
  applyPrefs(currentPrefs, false);

  if (panel && toggleButtons.length) {
    function setPanelOpen(open) {
      panel.hidden = !open;
      toggleButtons.forEach((b) => b.setAttribute('aria-expanded', String(open)));
      if (open) {
        panel.querySelector('[data-pref-key]')?.focus();
      }
    }

    toggleButtons.forEach((btn) => {
      btn.addEventListener('click', (event) => {
        event.stopPropagation();
        setPanelOpen(panel.hidden);
      });
    });

    panel.querySelector('[data-appearance-close]')?.addEventListener('click', () => setPanelOpen(false));

    panel.querySelectorAll('[data-pref-key]').forEach((btn) => {
      btn.addEventListener('click', () => {
        currentPrefs = { ...currentPrefs, [btn.dataset.prefKey]: btn.dataset.prefValue };
        applyPrefs(currentPrefs, true);
      });
    });

    panel.querySelector('[data-pref-reset]')?.addEventListener('click', () => {
      currentPrefs = { ...DEFAULT_PREFS };
      applyPrefs(currentPrefs, true);
    });

    document.addEventListener('click', (event) => {
      if (!panel.hidden && !panel.contains(event.target) && !event.target.closest('[data-appearance-toggle]')) {
        setPanelOpen(false);
      }
    });

    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape' && !panel.hidden) {
        setPanelOpen(false);
        toggleButtons[0]?.focus();
      }
    });
  }
})();
