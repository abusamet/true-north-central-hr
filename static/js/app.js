// Shell: routes, header, menus, language, theme, motion and the command palette.
import { S, $, $$, h, paint, t, api, post, go, on, icon, note, link, empty, skeleton, loadLang, setRefresh, runLeave, signOutLocal, save, read, isHR, isPay, motionOK, dialog, toast, num } from './core.js?v=__ASSET_VERSION__';

const V = '?v=__ASSET_VERSION__';
const M = { public: () => import('./public.js?v=__ASSET_VERSION__'), auth: () => import('./auth.js?v=__ASSET_VERSION__'), exam: () => import('./exam.js?v=__ASSET_VERSION__'), portals: () => import('./portals.js?v=__ASSET_VERSION__'), staff: () => import('./staff.js?v=__ASSET_VERSION__') };
/** view -> [module, function, title, needs sign-in] */
const VIEWS = {
  home: ['public', 'vHome', ''], jobs: ['public', 'vJobs', 'Careers'], guest: ['public', 'vGuest', 'Guest dashboard'], checkin: ['public', 'vCheckin', 'Written test and status'],
  mine: ['public', 'vMine', 'My applications', 1], profile: ['public', 'vProfile', 'My profile', 1], notices: ['public', 'vNotices', 'Notices'], org: ['public', 'vOrg', 'Organization'],
  login: ['auth', 'vLogin', 'Sign in'], password: ['auth', 'vChangePassword', 'Set a new password', 1],
  examportal: ['exam', 'vExamPortal', 'Online exam'], viva: ['portals', 'vViva', 'Viva panel'], examiner: ['portals', 'vExaminer', 'External examiner'], joining: ['portals', 'vJoining', 'Joining and onboarding'],
  staff: ['staff', 'vStaff', 'Staff workspace', 1], missing: ['public', 'vMissing', 'Page not found'],
};
const ALIAS = { admin: 'staff/jobs', people: 'staff/employees', exam: 'examportal' };
const MENU = [['home', 'home', 'Home'], ['jobs', 'case', 'Careers'], ['guest', 'user', 'Guest dashboard'], ['examportal', 'pen', 'Online exam'], ['checkin', 'check', 'Written test and status'], ['joining', 'doc', 'Joining and onboarding'], ['viva', 'mic', 'Viva panel'], ['examiner', 'shield', 'External examiner'], ['org', 'users', 'Organization'], ['notices', 'bell', 'Notices']];

let ticket = 0, shown = '', unread = 0;
const isStaff = () => S.me && S.me.role !== 'Candidate';

function parse() {
  let raw = location.hash.replace(/^#\/?/, '');
  const job = raw.match(/^job-(\d+)$/); if (job) raw = 'jobs/' + job[1];
  const g = raw.match(/^google(_error)?=(.*)$/); if (g) { history.replaceState(null, '', '#/login'); return { view: 'login', sub: g[1] ? 'gerror' : 'gticket', arg: g[2] }; }
  if (ALIAS[raw]) raw = ALIAS[raw];
  const [view, sub = '', arg = ''] = raw.split('/').map(decodeURIComponent);
  return { view: VIEWS[view] ? view : raw ? 'missing' : 'home', sub, arg };
}

/** Render the current address. A slow page never overwrites a newer one. */
async function render({ quiet } = {}) {
  const mine = ++ticket, r = parse(), [mod, fn, title, auth] = VIEWS[r.view];
  if (auth && !S.me) { sessionStorage.setItem('tnhr_next', location.hash.slice(2)); location.replace('#/login'); return; }
  S.route = r; const app = $('#app'), key = r.view + '/' + r.sub, box = document.createElement('div');
  const wait = quiet ? 0 : setTimeout(() => { if (mine === ticket) paint(app, skeleton()); }, 180);
  try { const m = await M[mod](); await m[fn](box, r); } catch (e) {
    console.error(e); paint(box, h`${note(e.message, 'bad')}<p style="margin-top:14px"><button class="btn ghost" type="button" data-act="retry">${t('Try again')}</button></p>`);
  }
  clearTimeout(wait); if (mine !== ticket) return;
  const swap = () => {
    runLeave(); app.className = r.view === 'home' ? 'wrap homewrap' : 'wrap'; app.replaceChildren(box);
    document.title = (title ? t(title) + ' · ' : '') + 'True North Central HR'; chrome(); enhance(box); box.dispatchEvent(new Event('mounted'));
  };
  const y = scrollY;
  if (!quiet && key !== shown && document.startViewTransition && motionOK()) { try { await document.startViewTransition(swap).updateCallbackDone; } catch { /* replaced by a newer page */ } } else swap();
  if (quiet || key === shown) scrollTo({ top: y, behavior: 'instant' }); else { scrollTo({ top: 0, behavior: 'instant' }); if (shown) app.focus({ preventScroll: true }); }
  shown = key;
}
setRefresh(() => render({ quiet: true }));
addEventListener('hashchange', () => { $('#menu')?.close(); if (location.hash !== '#app' && ready) render(); });
let demo = false, ready = false; // true once we know who is signed in, so an early link never shows the wrong page

// ---------- header, bottom bar, footer ----------
const cur = (v) => (S.route.view === v ? 'aria-current=page' : '');
function chrome() {
  document.documentElement.lang = S.lang; $('#topnav').setAttribute('aria-label', t('Main navigation')); $('#bottomnav').setAttribute('aria-label', t('Quick navigation'));
  paint($('#topnav'), h`${[['jobs', 'Careers'], ['examportal', 'Online exam'], ['joining', 'Joining'], ['notices', 'Notices']].map(([v, l]) => h`<a href="#/${v}" ${cur(v)}>${t(l)}</a>`)}`);
  paint($('#headtools'), h`<button type="button" class="icon-btn hide-xs" data-act="lang" aria-label="${S.lang === 'bn' ? 'Switch to English' : 'বাংলায় দেখুন'}" lang="${S.lang === 'bn' ? 'en' : 'bn'}"><b>${S.lang === 'bn' ? 'EN' : 'বাং'}</b></button>
   ${isStaff() ? h`<button type="button" class="icon-btn hide-xs" data-act="palette" aria-label="${t('Search and commands')}">${icon('search')}</button><button type="button" class="icon-btn" data-act="bell" aria-label="${t('Notifications')}">${icon('bell')}<span class="badge" id="bellnum" hidden></span></button>` : ''}
   ${S.me ? h`<a class="signin-btn me" href="#/${isStaff() ? 'staff/home' : 'mine'}" aria-label="${S.me.name}"><span class="hide-xs">${S.me.name.split(' ')[0]}</span><span class="only-xs" aria-hidden="true">${[...S.me.name][0]}</span></a>` : h`<a class="signin-btn" href="#/login">${t('Sign in')}</a>`}`);
  badge();
  const bar = isStaff() ? [['staff/home', 'home', 'Home'], ['staff/leave', 'leaf', 'Leave'], isPay() || S.me.role === 'Dept Head' ? ['staff/approvals', 'check', 'Approvals'] : ['staff/self', 'cash', 'Payslips'], ['staff/calendar', 'cal', 'Calendar']]
    : [['home', 'home', 'Home'], ['jobs', 'case', 'Jobs'], ['examportal', 'pen', 'Exam'], S.me ? ['mine', 'doc', 'Applications'] : ['guest', 'user', 'Status']];
  paint($('#bottomnav'), h`${bar.map(([v, i, l]) => h`<a href="#/${v}" ${v === S.route.view || v === `${S.route.view}/${S.route.sub || 'home'}` ? 'aria-current=page' : ''}>${icon(i)}<span>${t(l)}</span></a>`)}<a href="#/home" data-act="menu">${icon('menu')}<span>${t('More')}</span></a>`);
  paint($('#footer'), h`<div class="foot-in"><div><div class="logo">TRUE NORTH <span>CENTRAL HR</span></div><p>© 2026 True North Digital${demo && h`<br>${t('Demo workspace with sample data')}`}</p></div>
   <nav aria-label="${t('Footer')}">${[['login', 'Staff sign in'], ['jobs', 'Careers'], ['examportal', 'Online exam'], ['viva', 'Viva panel'], ['examiner', 'External examiner'], ['joining', 'Joining and onboarding']].map(([v, l]) => h`<a href="#/${v}">${t(l)}</a>`)}<a href="/faq">${t('Questions')}</a><a href="/privacy">${t('Privacy')}</a><a href="/terms">${t('Terms')}</a><a href="/status">${t('System status')}</a></nav></div>`);
  $('.skip').textContent = t('Skip to content'); $('#burger').setAttribute('aria-label', t('Open menu'));
}
function badge() { const b = $('#bellnum'); if (b) { b.hidden = !unread; b.textContent = num(Math.min(unread, 99)); } }
async function pollBell() { if (!isStaff() || document.hidden || !navigator.onLine) return; 
  try { const d = await api('/api/staff/notifications'), now = JSON.stringify([d.unread, d.items.map((i) => [i.title, i.detail, i.at])]); const news = lastNews !== '' && now !== lastNews; lastNews = now; unread = d.unread; badge(); if (news) freshen(); } catch { /* shown on next poll */ } }
let lastNews = '';
/** Redraw a page that shows waiting work, but never while someone is typing, choosing or reading a dialog. */
function freshen() {
  if (S.route.view !== 'staff' || !['', 'home', 'approvals', 'leave', 'notices'].includes(S.route.sub)) return;
  if ($('dialog[open]') || document.activeElement?.matches('input,textarea,select') || $('.going,[aria-busy=true]') || String(getSelection())) return;
  render({ quiet: true });
}
setInterval(pollBell, 20000); document.addEventListener('visibilitychange', pollBell); addEventListener('online', pollBell);

function toggleMenu() {
  if ($('#menu')) return closeMenu();
  const staff = isStaff();
  const p = dialog({ title: t('Menu'), body: h`<nav aria-label="${t('Main navigation')}">
    ${staff ? h`<a href="#/staff/home">${icon('board')}${t('Staff workspace')}</a>` : ''}<div data-staffmenu></div>${staff ? h`<h4>${t('Public pages')}</h4>` : ''}
    ${MENU.map(([v, i, l]) => h`<a href="#/${v}" ${cur(v)}>${icon(i)}${t(l)}</a>`)}
    <h4>${t('Your account')}</h4>${S.me ? h`${S.me.role === 'Candidate' ? h`<a href="#/mine">${icon('doc')}${t('My applications')}</a>` : ''}<a href="#/profile">${icon('user')}${t('My profile')}</a><button type="button" data-act="logout">${icon('out')}${t('Sign out')}</button>` : h`<a href="#/login">${icon('user')}${t('Sign in')}</a>`}
    <h4>${t('Display')}</h4><button type="button" data-act="lang">${icon('lang')}${S.lang === 'bn' ? 'English' : 'বাংলা'}</button>${S.lang === 'bn' && h`<button type="button" data-act="digits">${icon('chart')}${S.digits === 'en' ? 'বাংলা সংখ্যা দেখান (১২৩)' : 'ইংরেজি সংখ্যা দেখান (123)'}</button>`}<button type="button" data-act="dark">${icon('moon')}${document.documentElement.dataset.theme === 'dark' ? t('Light mode') : t('Dark mode')}</button>
    <button type="button" data-act="density">${icon('menu')}${document.body.classList.contains('compact') ? t('Comfortable spacing') : t('Compact spacing')}</button>${staff && h`<button type="button" class="hide-touch" data-act="keys">${icon('board')}${t('Keyboard shortcuts')}</button>`}<button type="button" data-act="install" ${installer ? '' : 'hidden'}>${icon('bolt')}${t('Install app')}</button></nav>` });
  const d = $('dialog:last-of-type'); d.id = 'menu'; $('#burger').setAttribute('aria-expanded', 'true');
  d.addEventListener('click', (e) => { if (e.target.closest('a')) d.close(); });
  if (staff) M.staff().then((m) => paint($('[data-staffmenu]', d), m.menuHtml()));
  return p.then(() => $('#burger').setAttribute('aria-expanded', 'false'));
}
const closeMenu = () => $('#menu')?.close();
async function toggleLang() { S.lang = S.lang === 'bn' ? 'en' : 'bn'; save('tnhr_lang', S.lang); document.documentElement.lang = S.lang; closeMenu(); await loadLang(); render({ quiet: true }); }
function toggleDark() { const d = document.documentElement, dark = d.dataset.theme !== 'dark'; d.dataset.theme = dark ? 'dark' : 'light'; save('tnhr_dark', dark ? '1' : '0'); closeMenu(); }
function toggleDigits() { S.digits = S.digits === 'en' ? 'bn' : 'en'; save('tnhr_digits', S.digits); closeMenu(); render({ quiet: true }); }

let installer = null; addEventListener('beforeinstallprompt', (e) => { e.preventDefault(); installer = e; });
on({
  menu: () => { toggleMenu(); }, lang: toggleLang, dark: toggleDark, digits: toggleDigits, retry: () => render(), skip: () => { $('#app').focus(); $('#app').scrollIntoView(); }, density: () => { save('tnhr_compact', document.body.classList.toggle('compact') ? '1' : '0'); closeMenu(); },
  install: async () => { closeMenu(); await installer?.prompt(); installer = null; },
  logout: async () => { closeMenu(); try { await post('/api/auth/logout'); } catch { /* the local sign-out below still happens */ } signOutLocal(); unread = 0; lastNews = ''; go('home'); toast(t('You are signed out')); },
  palette: async () => { if (!isStaff() || document.body.classList.contains('in-exam') || $('dialog[open]')) return; (await M.staff()).palette(); },
  bell: async () => { const d = await api('/api/staff/notifications'); unread = 0; badge(); post('/api/staff/notifications').catch(() => {});
    dialog({ title: t('Notifications'), body: h`<div class="d-body">${(await M.staff()).noticeItems(d.items)}</div>`, ready: (x) => x.addEventListener('click', (e) => { if (e.target.closest('a')) x.close(); }) }); },
  jump: (el) => { document.getElementById(el.dataset.v)?.scrollIntoView(); },
});
addEventListener('keydown', (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k' && isStaff()) { e.preventDefault(); document.dispatchEvent(new Event('palette')); }
  if (oneKey(e)) return;
  if (e.key === '/' && keysOn() && !e.target.matches('input,textarea,select') && !$('dialog[open]')) { const s = $('#app input[type=search]'); if (s) { e.preventDefault(); s.focus(); } }
  if (e.target.matches('[role=tab]') && /^Arrow(Left|Right)$/.test(e.key)) { const all = $$('[role=tab]', e.target.parentElement), n = all[(all.indexOf(e.target) + (e.key === 'ArrowRight' ? 1 : -1) + all.length) % all.length]; n.focus(); n.click(); }
});
// ---------- single-key shortcuts: G then a letter opens a page, ? lists them. They can be switched off (WCAG 2.1.4). ----------
const GO = { h: 'home', l: 'leave', r: 'self', c: 'calendar', a: 'approvals', e: 'employees', t: 'attendance', j: 'jobs', p: 'payroll' };
const keysOn = () => read('tnhr_keys') !== '0'; let gAt = 0;
function oneKey(e) {
  if (!keysOn() || !isStaff() || e.metaKey || e.ctrlKey || e.altKey || e.target.matches('input,textarea,select,[contenteditable]') || $('dialog[open]') || document.body.classList.contains('in-exam')) return false;
  const k = e.key.toLowerCase();
  if (k === '?') { e.preventDefault(); showKeys(); return true; }
  if (k === 'g') { gAt = Date.now(); return true; }
  if (GO[k] && Date.now() - gAt < 1200) { gAt = 0; e.preventDefault(); M.staff().then((m) => { if (m.pageName(GO[k])) go('staff/' + GO[k]); }); return true; }
  return false;
}
async function showKeys() {
  const m = await M.staff(), rows = Object.entries(GO).map(([k, v]) => [m.pageName(v), ['G', k.toUpperCase()]]).filter((x) => x[0]), extra = [[t('Search and commands'), ['Ctrl', 'K']], [t('Search this list'), ['/']], [t('Keyboard shortcuts'), ['?']]];
  dialog({ title: t('Keyboard shortcuts'), body: h`<div class="d-body stack">${!keysOn() && note(t('Single-key shortcuts are off.'))}<ul class="keys">${[...extra, ...rows].map(([l, k]) => h`<li><span>${l}</span><span>${k.map((x) => h`<kbd>${x}</kbd> `)}</span></li>`)}</ul></div>`, foot: h`<div class="d-foot"><button type="button" class="btn ghost" data-act="keys.flip">${keysOn() ? t('Turn off single-key shortcuts') : t('Turn on single-key shortcuts')}</button><button type="button" class="btn" data-x>${t('Close')}</button></div>` });
}
on({ keys: () => { closeMenu(); showKeys(); }, 'keys.flip': (b) => { const off = keysOn(); save('tnhr_keys', off ? '0' : null); b.closest('dialog').close(); toast(off ? t('Single-key shortcuts are off.') : t('Single-key shortcuts are on.')); } });
document.addEventListener('palette', async () => { if (!document.body.classList.contains('in-exam') && !$('dialog[open]')) (await M.staff()).palette(); });

// ---------- motion: every effect is optional and stops when nobody can see it ----------
const seen = 'IntersectionObserver' in window && new IntersectionObserver((list) => list.forEach((x) => { if (!x.isIntersecting) return; seen.unobserve(x.target); x.target.classList.add('in'); $$('[data-count]', x.target).concat(x.target.matches('[data-count]') ? x.target : []).forEach(countUp); }), { threshold: 0.12 });
function countUp(el) { const end = +el.dataset.count, start = performance.now(); if (!end || !motionOK()) return; const f = (now) => { const p = Math.min(1, (now - start) / 700); el.textContent = num(Math.round(end * (1 - (1 - p) ** 3))); if (p < 1) requestAnimationFrame(f); }; requestAnimationFrame(f); }
function enhance(box) {
  $$('.reveal,[data-count]', box).forEach((el) => (seen && motionOK() ? seen.observe(el) : el.classList.add('in')));
  // The hero scene is CSS only and rests when it is off screen.
  const scene = $('.scene', box); if (scene && 'IntersectionObserver' in window) new IntersectionObserver(([e]) => scene.classList.toggle('paused', !e.isIntersecting)).observe(scene);
}
if (motionOK() && matchMedia('(hover:hover) and (pointer:fine)').matches) {
  let live = null, at = null; // one measurement per frame, however fast the mouse reports
  const drop = () => { if (live) { live.classList.remove('live'); live.style.removeProperty('--rx'); live.style.removeProperty('--ry'); live = null; } };
  const turn = () => {
    const { target, clientX: x, clientY: y } = at; at = null;
    const hero = target.closest?.('.hero2'), stage = hero && $('.stage', hero);
    if (stage) { stage.style.setProperty('--sy', `${(x / innerWidth - 0.5) * 12}deg`); stage.style.setProperty('--sx', `${(0.5 - y / innerHeight) * 8}deg`); }
    const el = target.closest?.('.tilt'); if (el !== live) drop(); if (!el) return;
    const b = el.getBoundingClientRect(), max = 2 * Math.min(8, +(el.dataset.tilt || 8)); live = el; el.classList.add('live');
    el.style.setProperty('--ry', `${((x - b.left) / b.width - 0.5) * max}deg`); el.style.setProperty('--rx', `${(0.5 - (y - b.top) / b.height) * max}deg`);
  };
  document.addEventListener('pointermove', (e) => { if (!at) requestAnimationFrame(turn); at = e; }, { passive: true });
  document.addEventListener('pointerleave', drop);
}

// ---------- start ----------
const net = () => { const o = $('#offline'); o.hidden = navigator.onLine; o.textContent = t('You are offline. Pages you have opened still show, but changes cannot be saved.'); };
addEventListener('online', net); addEventListener('offline', net);
(async () => {
  await loadLang(); net();
  if (S.token) { try { S.me = await api('/api/auth/me'); } catch (e) { if (e.status === 401 || e.status === 403) signOutLocal(); } }
  api('/api/health').then((r) => { demo = r.sandbox; chrome(); }, () => {});
  ready = true; await render(); pollBell();
  if ('serviceWorker' in navigator && (location.protocol === 'https:' || location.hostname === 'localhost' || location.hostname === '127.0.0.1')) navigator.serviceWorker.register('/sw.js').catch(() => {});
})();
