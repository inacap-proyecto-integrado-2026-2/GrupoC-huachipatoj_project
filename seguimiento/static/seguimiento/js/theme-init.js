/* Inicialización temprana de preferencias visuales (sin parpadeo al cargar) */
(() => {
  try {
    const raw = window.localStorage.getItem('cdh_ui_prefs');
    if (!raw) return;
    const prefs = JSON.parse(raw);
    const root = document.documentElement;
    if (['light', 'dark', 'huachipato', 'contrast'].includes(prefs.theme)) {
      root.dataset.theme = prefs.theme;
    }
    if (['comfortable', 'compact'].includes(prefs.density)) {
      root.dataset.density = prefs.density;
    }
    if (['normal', 'large'].includes(prefs.font)) {
      root.dataset.font = prefs.font;
    }
    if (['default', 'rail'].includes(prefs.layout)) {
      root.dataset.layout = prefs.layout;
    }
  } catch {
    // Ignorar storage bloqueado o JSON inválido
  }
})();
