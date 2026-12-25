/* Offline shell. Pages are fetched from the network first. /api is never cached, so personal data stays off the disk. */
const NAME = 'tnhr-__ASSET_VERSION__', V = '?v=__ASSET_VERSION__';
const SHELL = ['/', '/static/css/tokens.css' + V, '/static/css/fonts.css' + V, '/static/css/app.css' + V, '/static/js/boot.js' + V, '/static/js/app.js' + V, '/static/js/core.js' + V, '/static/js/art.js' + V, '/static/js/public.js' + V, '/static/js/bn.js' + V, '/static/fonts/inter.woff2', '/static/fonts/sora.woff2', '/static/fonts/noto-sans-bengali.woff2', '/static/fonts/jetbrains-mono.woff2', '/static/icons/icon.svg'];
self.addEventListener('install', (e) => e.waitUntil(caches.open(NAME).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting())));
self.addEventListener('activate', (e) => e.waitUntil(caches.keys().then((k) => Promise.all(k.filter((x) => x.startsWith('tnhr-') && x !== NAME).map((x) => caches.delete(x)))).then(() => self.clients.claim())));
self.addEventListener('fetch', (e) => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== location.origin || u.pathname.startsWith('/api')) return;
  if (e.request.mode === 'navigate') { if (u.pathname === '/') e.respondWith(fetch(e.request).then((r) => { const copy = r.clone(); if (r.ok) caches.open(NAME).then((c) => c.put('/', copy)); return r; }).catch(() => caches.match('/'))); return; }
  if (u.pathname.startsWith('/static/')) e.respondWith(caches.match(e.request).then((hit) => hit || fetch(e.request).then((r) => { if (r.ok) { const copy = r.clone(); caches.open(NAME).then((c) => c.put(e.request, copy)); } return r; })));
});
