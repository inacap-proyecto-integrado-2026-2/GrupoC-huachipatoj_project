/* Selector rápido de destinatarios para rutinas individuales o grupales */
(() => {
  const checkboxes = [...document.querySelectorAll('[data-player-checkbox]')];
  if (!checkboxes.length) return;

  const countEl = document.querySelector('[data-pick-count]');
  const sessionSelect = document.querySelector('[data-pick-session]');
  const dataEl = document.getElementById('routine-sessions-data');
  let sessionMap = {};
  if (dataEl) {
    try {
      sessionMap = JSON.parse(dataEl.textContent || '{}');
    } catch {
      sessionMap = {};
    }
  }

  function updateCount(extraNote = '') {
    const n = checkboxes.filter((c) => c.checked).length;
    if (countEl) {
      const zeroLabel = countEl.dataset.zeroLabel || '';
      const base = n === 0 && zeroLabel
        ? zeroLabel
        : `${n} deportista${n === 1 ? '' : 's'} seleccionado${n === 1 ? '' : 's'}.`;
      countEl.textContent = extraNote ? `${base} ${extraNote}` : base;
    }
  }

  checkboxes.forEach((c) => c.addEventListener('change', () => updateCount()));

  document.querySelector('[data-pick-all]')?.addEventListener('click', () => {
    checkboxes.forEach((c) => { c.checked = true; });
    if (sessionSelect) sessionSelect.value = '';
    updateCount();
  });

  document.querySelector('[data-pick-none]')?.addEventListener('click', () => {
    checkboxes.forEach((c) => { c.checked = false; });
    if (sessionSelect) sessionSelect.value = '';
    updateCount();
  });

  document.querySelectorAll('[data-pick-cat]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const cat = btn.dataset.pickCat;
      checkboxes.forEach((c) => { c.checked = c.dataset.cat === cat; });
      if (sessionSelect) sessionSelect.value = '';
      updateCount(`Categoría ${btn.textContent.trim()} marcada.`);
    });
  });

  sessionSelect?.addEventListener('change', () => {
    const sesId = sessionSelect.value;
    if (!sesId) return;
    const ids = new Set((sessionMap[sesId] || []).map(String));
    checkboxes.forEach((c) => { c.checked = ids.has(String(c.value)); });
    updateCount(ids.size
      ? 'Asistentes de la sesión marcados (puedes desmarcar para armar subgrupos).'
      : 'Esa sesión no tiene presentes ni atrasados registrados.');
  });

  updateCount();
})();
