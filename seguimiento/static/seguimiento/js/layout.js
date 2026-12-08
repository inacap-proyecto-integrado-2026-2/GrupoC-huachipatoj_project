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
})();
