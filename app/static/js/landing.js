/*
  Landing : le lien de langue recharge la page dans l'autre langue, au même endroit. On garde la position
  de défilement dans sessionStorage juste avant de partir, et on la rend avant le premier affichage.
  Tout le reste du comportement (nav, moment, fragments) vient du kit tasteskill (system.js).
*/
(function () {
  const KEY = 'toolbox.landing.scroll';
  const saved = sessionStorage.getItem(KEY);
  if (saved !== null) {
    sessionStorage.removeItem(KEY);
    if ('scrollRestoration' in history) history.scrollRestoration = 'manual';
    const y = parseInt(saved, 10) || 0;
    const restore = () => window.scrollTo(0, y);
    document.addEventListener('DOMContentLoaded', restore, { once: true });
    window.addEventListener('load', restore, { once: true });
  }
  document.addEventListener('click', (event) => {
    const link = event.target.closest('a[data-lang-link]');
    if (link) sessionStorage.setItem(KEY, String(window.scrollY));
  });
})();
