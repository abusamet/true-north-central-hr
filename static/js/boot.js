/* Runs before first paint so the saved theme and language never flash. */
(function () {
  var d = document.documentElement, get = function (k) { try { return localStorage.getItem(k); } catch (e) { return null; } };
  d.lang = get('tnhr_lang') === 'bn' ? 'bn' : 'en';
  document.addEventListener('DOMContentLoaded', function () {
    var saved = get('tnhr_dark');
    document.body.classList.toggle('dark', saved === '1' || (saved === null && matchMedia('(prefers-color-scheme: dark)').matches));
    document.body.classList.toggle('compact', get('tnhr_compact') === '1');
  });
  var still = matchMedia('(prefers-reduced-motion: reduce)').matches || (navigator.connection && navigator.connection.saveData);
  if (!still) d.classList.add('motion');
})();
