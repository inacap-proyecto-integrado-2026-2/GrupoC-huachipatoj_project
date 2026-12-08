/* ==========================================================================
   Evaluación en Pista — Guardado asíncrono, barras niveladas 1–10 y cola local
   ========================================================================== */

(() => {
  const container = document.querySelector('.pista-list');
  const csrfInput = document.querySelector('[name=csrfmiddlewaretoken]');
  if (!container || !csrfInput) return;

  const QUEUE_KEY = `cdh_pista_queue_v2_${container.dataset.user}`;
  const saveUrl = container.dataset.saveUrl;
  const token = csrfInput.value;
  const pending = new Set();
  const rows = [...container.querySelectorAll('.player')];
  const progressEl = document.querySelector('[data-pista-progress]');
  const filterInput = document.querySelector('[data-pista-filter]');
  const tabButtons = [...document.querySelectorAll('[data-pista-tab]')];
  const emptyFilterRow = container.querySelector('[data-pista-empty-filter]');
  const markAllBtn = document.querySelector('[data-mark-all-present]');
  const offlineBanner = document.querySelector('[data-offline-banner]');
  const offlineCountEl = document.querySelector('[data-offline-count]');
  const syncBtn = document.querySelector('[data-sync-queue]');
  const rowControllers = [];
  const controllerByKey = new Map();
  let syncingQueue = false;
  let activeTab = 'all';

  function readQueue() {
    try {
      const raw = window.sessionStorage.getItem(QUEUE_KEY);
      if (!raw) return {};
      const parsed = JSON.parse(raw);
      return parsed && typeof parsed === 'object' ? parsed : {};
    } catch (_) {
      return {};
    }
  }

  function writeQueue(queue) {
    try {
      const keys = Object.keys(queue);
      if (!keys.length) {
        window.sessionStorage.removeItem(QUEUE_KEY);
      } else {
        window.sessionStorage.setItem(QUEUE_KEY, JSON.stringify(queue));
      }
    } catch (_) {
      // Ignora restricciones de almacenamiento privado.
    }
    refreshOfflineBanner(queue);
  }

  function refreshOfflineBanner(queue = readQueue()) {
    const count = Object.keys(queue).length;
    if (offlineCountEl) {
      offlineCountEl.textContent = String(count);
    }
    if (offlineBanner) {
      offlineBanner.hidden = count === 0;
    }
  }

  function queueKey(sessionId, playerId) {
    return `${sessionId}_${playerId}`;
  }

  function enqueuePayload(payload) {
    const queue = readQueue();
    queue[queueKey(payload.sesion, payload.jugador)] = payload;
    writeQueue(queue);
  }

  function dequeuePayload(sessionId, playerId) {
    const queue = readQueue();
    const key = queueKey(sessionId, playerId);
    if (Object.hasOwn(queue, key)) {
      delete queue[key];
      writeQueue(queue);
    }
  }

  window.addEventListener('beforeunload', (event) => {
    if (pending.size || Object.keys(readQueue()).length) {
      event.preventDefault();
      event.returnValue = '';
    }
  });

  function updateProgress() {
    const evaluated = rows.filter((row) => {
      const sel = row.querySelector('.attendance');
      return sel && sel.value !== '';
    }).length;
    const pendingCount = rows.length - evaluated;
    if (progressEl) {
      progressEl.textContent = `${evaluated} de ${rows.length}`;
    }
    tabButtons.forEach((btn) => {
      const mode = btn.dataset.pistaTab;
      if (mode === 'all') btn.textContent = `Todos (${rows.length})`;
      else if (mode === 'pending') btn.textContent = `Pendientes (${pendingCount})`;
      else if (mode === 'done') btn.textContent = `Evaluados (${evaluated})`;
    });
  }

  function applyFilter() {
    const rawQuery = filterInput ? filterInput.value.trim().toLowerCase() : '';
    const compactQuery = rawQuery.replace(/[\s.\-]/g, '');
    let visibleCount = 0;

    rows.forEach((row) => {
      const text = (row.dataset.search || '').toLowerCase();
      const compactText = text.replace(/[\s.\-]/g, '');
      const matchesText = !rawQuery || text.includes(rawQuery) || (compactQuery && compactText.includes(compactQuery));
      const sel = row.querySelector('.attendance');
      const isDone = Boolean(sel && sel.value !== '');
      const matchesTab = activeTab === 'all' || (activeTab === 'pending' && !isDone) || (activeTab === 'done' && isDone);
      const visible = matchesText && matchesTab;
      row.hidden = !visible;
      if (visible) visibleCount++;
    });

    if (emptyFilterRow) {
      emptyFilterRow.hidden = !(rows.length > 0 && visibleCount === 0);
    }
  }

  async function postScore(payload) {
    const response = await fetch(saveUrl, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': token,
      },
      body: JSON.stringify(payload),
      signal: AbortSignal.timeout(10000),
    });

    let body = {};
    try {
      body = await response.json();
    } catch (_) {
      body = {};
    }

    if (!response.ok || body.ok !== true) {
      const err = new Error(body.error || 'No guardado');
      err.httpStatus = response.status;
      throw err;
    }
    return body;
  }

  function isNetworkFailure(err) {
    if (!navigator.onLine) return true;
    if (!err) return false;
    if (typeof err.httpStatus === 'number') {
      return err.httpStatus >= 500;
    }
    return err.name === 'TypeError' || err.name === 'TimeoutError' || err.name === 'AbortError';
  }

  function levelForScore(val) {
    if (val <= 0) return 'none';
    if (val <= 4) return 'low';
    if (val <= 7) return 'mid';
    return 'high';
  }

  rows.forEach((row) => {
    let busy = false;
    const attendance = row.querySelector('.attendance');
    const status = row.querySelector('.status');
    const retry = row.querySelector('.retry');
    const key = queueKey(row.dataset.session, row.dataset.player);
    row.dataset.justified = attendance.value === 'J' ? '1' : '0';

    function paintSkillGroup(group, previewValue) {
      const val = Math.max(0, Math.min(10, Number(previewValue ?? group.dataset.value) || 0));
      const level = levelForScore(val);
      const control = group.closest('.skill-control');
      const badge = control ? control.querySelector('[data-score-badge]') : null;
      const range = group.querySelector('.score-range');
      const ticks = group.querySelectorAll('.range-ticks span');

      if (control) {
        control.dataset.level = level;
      }
      if (badge) {
        badge.textContent = val > 0 ? `${val} / 10` : 'Sin nota';
        badge.dataset.level = level;
      }
      if (range) {
        range.value = String(val);
        range.style.setProperty('--pct', `${val * 10}%`);
      }
      ticks.forEach((tick, idx) => {
        tick.classList.toggle('filled', idx + 1 <= val);
      });
    }

    function paint() {
      const absent = ['A', 'J'].includes(attendance.value);
      const locked = row.dataset.locked === '1';
      const skillsDisabled = busy || absent || !attendance.value || locked;
      const attendanceLocked = busy || row.dataset.justified === '1' || locked;

      row.classList.toggle('absent', absent);
      row.querySelectorAll('.scores').forEach((group) => {
        const val = Number(group.dataset.value) || 0;
        paintSkillGroup(group, val);
        const range = group.querySelector('.score-range');
        const decBtn = group.querySelector('[data-step="-1"]');
        const incBtn = group.querySelector('[data-step="1"]');
        if (range) range.disabled = skillsDisabled;
        if (decBtn) decBtn.disabled = skillsDisabled || val <= 0;
        if (incBtn) incBtn.disabled = skillsDisabled || val >= 10;
      });

      attendance.disabled = attendanceLocked;
      row.querySelectorAll('[data-attendance]').forEach((button) => {
        const code = button.dataset.attendance;
        const blockedMinor = ['P', 'T'].includes(code) && row.dataset.eligible === '0';
        const active = code === attendance.value;
        button.disabled = attendanceLocked || blockedMinor;
        button.setAttribute('aria-pressed', String(active));
        button.classList.toggle('active', active);
      });
    }

    function applySavedResult(result) {
      status.textContent = 'Guardado';
      row.dataset.justified = attendance.value === 'J' ? '1' : '0';
      status.classList.remove('error');
      retry.hidden = true;
      const link = row.querySelector('.observation');
      if (link && result.evaluacion) {
        link.href = `/evaluaciones/${result.evaluacion}/observacion/`;
        link.hidden = false;
      }
      pending.delete(row);
      dequeuePayload(row.dataset.session, row.dataset.player);
      updateProgress();
    }

    async function save() {
      if (busy) return false;
      busy = true;
      pending.add(row);
      paint();

      status.textContent = 'Guardando…';
      status.classList.remove('error');
      retry.hidden = true;

      const data = {
        jugador: Number(row.dataset.player),
        sesion: Number(row.dataset.session),
        asistencia: attendance.value,
      };
      row.querySelectorAll('.scores').forEach((group) => {
        data[group.dataset.key] = Number(group.dataset.value);
      });

      try {
        const result = await postScore(data);
        applySavedResult(result);
        return true;
      } catch (err) {
        if (isNetworkFailure(err)) {
          enqueuePayload(data);
          status.textContent = 'En cola local (sin red)';
        } else {
          dequeuePayload(row.dataset.session, row.dataset.player);
          status.textContent = err.message || 'No guardado. Reintenta.';
        }
        status.classList.add('error');
        retry.hidden = false;
        return false;
      } finally {
        busy = false;
        paint();
      }
    }

    row.querySelectorAll('.scores').forEach((group) => {
      const label = group.getAttribute('aria-label') || 'Nota';

      const decBtn = document.createElement('button');
      decBtn.type = 'button';
      decBtn.className = 'button-secondary score-step';
      decBtn.dataset.step = '-1';
      decBtn.textContent = '−';
      decBtn.setAttribute('aria-label', `Disminuir ${label}`);

      const trackWrap = document.createElement('div');
      trackWrap.className = 'range-track-wrap';

      const range = document.createElement('input');
      range.type = 'range';
      range.className = 'score-range';
      range.min = '0';
      range.max = '10';
      range.step = '1';
      range.value = String(Number(group.dataset.value) || 0);
      range.setAttribute('aria-label', label);

      const ticks = document.createElement('div');
      ticks.className = 'range-ticks';
      ticks.setAttribute('aria-hidden', 'true');
      for (let i = 1; i <= 10; i++) {
        ticks.appendChild(document.createElement('span'));
      }

      trackWrap.appendChild(range);
      trackWrap.appendChild(ticks);

      const incBtn = document.createElement('button');
      incBtn.type = 'button';
      incBtn.className = 'button-secondary score-step';
      incBtn.dataset.step = '1';
      incBtn.textContent = '+';
      incBtn.setAttribute('aria-label', `Aumentar ${label}`);

      range.addEventListener('input', () => {
        paintSkillGroup(group, Number(range.value));
      });
      range.addEventListener('change', () => {
        group.dataset.value = String(Number(range.value));
        save();
      });

      const stepHandler = (delta) => {
        const current = Number(group.dataset.value) || 0;
        const next = Math.max(0, Math.min(10, current + delta));
        if (next === current) return;
        group.dataset.value = String(next);
        save();
      };
      decBtn.addEventListener('click', () => stepHandler(-1));
      incBtn.addEventListener('click', () => stepHandler(1));

      group.appendChild(decBtn);
      group.appendChild(trackWrap);
      group.appendChild(incBtn);
    });

    row.querySelectorAll('[data-attendance]').forEach((button) => {
      button.addEventListener('click', () => {
        attendance.value = button.dataset.attendance;
        attendance.dispatchEvent(new Event('change'));
      });
    });

    attendance.addEventListener('change', () => {
      if (!attendance.value) return;
      if (['A', 'J'].includes(attendance.value)) {
        row.querySelectorAll('.scores').forEach((group) => {
          group.dataset.value = 0;
        });
      }
      save();
    });

    retry.addEventListener('click', save);

    const initialQueue = readQueue();
    if (Object.hasOwn(initialQueue, key) && row.dataset.locked !== '1' && attendance.value !== 'J') {
      const queued = initialQueue[key];
      attendance.value = queued.asistencia || attendance.value;
      row.querySelectorAll('.scores').forEach((group) => {
        const val = queued[group.dataset.key];
        if (typeof val === 'number') {
          group.dataset.value = val;
        }
      });
      status.textContent = 'En cola local (sin red)';
      status.classList.add('error');
      retry.hidden = false;
    }

    paint();

    const ctrl = {
      row,
      attendance,
      isBusy: () => busy,
      save,
      applySavedResult,
    };
    rowControllers.push(ctrl);
    controllerByKey.set(key, ctrl);
  });

  async function syncQueue() {
    if (syncingQueue) return;
    const queue = readQueue();
    const entries = Object.entries(queue);
    if (!entries.length) {
      refreshOfflineBanner(queue);
      return;
    }

    syncingQueue = true;
    if (syncBtn) {
      syncBtn.disabled = true;
      syncBtn.textContent = 'Sincronizando…';
    }

    try {
      for (const [key, payload] of entries) {
        try {
          const result = await postScore(payload);
          const ctrl = controllerByKey.get(key);
          if (ctrl) {
            ctrl.applySavedResult(result);
          } else {
            dequeuePayload(payload.sesion, payload.jugador);
          }
        } catch (err) {
          if (typeof err.httpStatus === 'number' && err.httpStatus >= 400 && err.httpStatus < 500) {
            dequeuePayload(payload.sesion, payload.jugador);
          }
        }
      }
    } finally {
      syncingQueue = false;
      if (syncBtn) {
        syncBtn.disabled = false;
        syncBtn.textContent = 'Reintentar sincronización';
      }
      refreshOfflineBanner();
    }
  }

  if (syncBtn) {
    syncBtn.addEventListener('click', syncQueue);
  }
  window.addEventListener('online', syncQueue);
  refreshOfflineBanner();
  updateProgress();

  if (filterInput) {
    filterInput.addEventListener('input', applyFilter);
  }
  tabButtons.forEach((btn) => {
    btn.addEventListener('click', () => {
      activeTab = btn.dataset.pistaTab || 'all';
      tabButtons.forEach((other) => {
        const isCurrent = other === btn;
        other.setAttribute('aria-pressed', String(isCurrent));
        other.classList.toggle('button-secondary', !isCurrent);
      });
      applyFilter();
    });
  });

  if (markAllBtn) {
    markAllBtn.addEventListener('click', async () => {
      const targets = rowControllers.filter(
        (ctrl) => !ctrl.row.hidden && ctrl.row.dataset.locked !== '1' && ctrl.row.dataset.eligible !== '0' && ctrl.attendance.value === '' && !ctrl.isBusy(),
      );
      if (!targets.length) return;
      const originalText = markAllBtn.textContent;
      markAllBtn.disabled = true;
      markAllBtn.textContent = 'Marcando presentes…';
      try {
        for (const ctrl of targets) {
          ctrl.attendance.value = 'P';
          await ctrl.save();
        }
      } finally {
        markAllBtn.disabled = false;
        markAllBtn.textContent = originalText;
      }
    });
  }
})();
