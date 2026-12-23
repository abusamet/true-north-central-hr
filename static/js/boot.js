/* Runs before first paint so the saved theme and language never flash. */
(function () {
  var d = document.documentElement, get = function (k) { try { return localStorage.getItem(k); } catch (e) { return null; } };
  d.lang = get('tnhr_lang') === 'bn' ? 'bn' : 'en';
  var saved = get('tnhr_dark'), sys = matchMedia('(prefers-color-scheme: dark)');
  var theme = function () { d.dataset.theme = saved === '1' || (saved === null && sys.matches) ? 'dark' : 'light'; };
  theme(); sys.addEventListener('change', function () { saved = get('tnhr_dark'); if (saved === null) theme(); });
  document.addEventListener('DOMContentLoaded', function () {
    document.body.classList.toggle('compact', get('tnhr_compact') === '1');
  });
  var still = matchMedia('(prefers-reduced-motion: reduce)').matches || (navigator.connection && navigator.connection.saveData);
  if (!still) d.classList.add('motion');
})();
