// Shared browser core: safe templates, API client, forms, dialogs, lists, language and documents.
import { art } from './art.js?v=__ASSET_VERSION__';
// Every value placed in h`...` is escaped unless it is itself an h`...` result.

export const S = { me: null, token: read('tnhr_token') || '', lang: document.documentElement.lang === 'bn' ? 'bn' : 'en', digits: read('tnhr_digits') === 'en' ? 'en' : 'bn', route: { view: 'home', sub: '', arg: '' } };
export const HR = ['Super Admin', 'HR Admin', 'HR'], PAY = [...HR, 'Finance'];
export const isHR = () => !!S.me && HR.includes(S.me.role), isPay = () => !!S.me && PAY.includes(S.me.role), isAdmin = () => S.me?.role === 'Super Admin';
export const motionOK = () => document.documentElement.classList.contains('motion');
export const STAGES = ['Applied', 'Screening', 'Shortlisted', 'Exam', 'Interview', 'Offer', 'Hired'];

export function read(k, d = null) { try { return localStorage.getItem(k) ?? d; } catch { return d; } }
export function save(k, v) { try { v === null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch { /* private mode */ } }

// ---------- language ----------
let BN = null;
export async function loadLang() { if (S.lang === 'bn' && !BN) BN = await import('./bn.js?v=__ASSET_VERSION__'); }
/** Translate fixed interface text. `{name}` parts are filled from vars. */
export function t(s, vars) {
  let out = (S.lang === 'bn' && BN?.TEXT[s]) || s;
  if (out === s && vars?.n === '1') out = out.replace('{n} people are', '{n} person is').replace('{n} people', '{n} person').replace('questions have', 'question has').replace(/(\{n\} \w+?)s\b/, '$1'); // one item: singular
  if (vars) out = out.replace(/\{(\w+)\}/g, (m, k) => vars[k] ?? m);
  return out;
}
/** Translate text that came from the server (errors, notifications). Unknown text is shown as it is. */
export function tx(s) {
  if (S.lang !== 'bn' || !BN || !s) return s ?? '';
  if (BN.TEXT[s]) return BN.TEXT[s];
  for (const [re, to] of BN.PATTERNS) if (re.test(s)) return s.replace(re, (...m) => to.replace(/\$(\d)/g, (_, n) => BN.TEXT[m[n]] || m[n] || ''));
  return s;
}
/** Bangla text can keep English digits: `nu-latn` changes the digits and nothing else. */
const bnLoc = () => (S.digits === 'en' ? 'bn-BD-u-nu-latn' : 'bn-BD');
const loc = () => (S.lang === 'bn' ? bnLoc() : 'en-GB');
export const num = (n, d = 0) => (n === null || n === undefined || n === '' ? '—' : Number(n).toLocaleString(S.lang === 'bn' ? bnLoc() : 'en-US', { maximumFractionDigits: d }));
export const money = (n) => (n === null || n === undefined ? '—' : '৳\u00a0' + Number(n).toLocaleString(S.lang === 'bn' ? bnLoc() : 'en-US', { minimumFractionDigits: Number.isInteger(+n) ? 0 : 2, maximumFractionDigits: 2 }));
export function day(s, o = { day: 'numeric', month: 'short', year: 'numeric' }) {
  if (!s) return '—';
  const d = new Date(String(s).length <= 10 ? s + 'T00:00' : s); return isNaN(d) ? s : d.toLocaleDateString(loc(), o);
}
export const when = (s) => (s ? day(s, { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit', hourCycle: 'h23' }) : '—');
export const clock = (s) => (s ? new Date('2000-01-01T' + s).toLocaleTimeString(loc(), { hour: 'numeric', minute: '2-digit', hourCycle: 'h23' }) : '—');
export const monthName = (m) => day(m + '-01', { month: 'short', year: 'numeric' });
export const isoDay = (d = new Date()) => new Date(d - d.getTimezoneOffset() * 6e4).toISOString().slice(0, 10);
export const thisMonth = () => isoDay().slice(0, 7);

// ---------- templates ----------
class Html { constructor(s) { this.s = s; } toString() { return this.s; } }
export const esc = (s) => String(s ?? '').replace(/[&<>"'`]/g, (c) => `&#${c.charCodeAt(0)};`);
export const raw = (s) => new Html(s);
const val = (v) => (v === null || v === undefined || v === false || v === true ? '' : v instanceof Html ? v.s : Array.isArray(v) ? v.map(val).join('') : esc(v));
export const h = (s, ...v) => new Html(s.reduce((a, x, i) => a + x + (i < v.length ? val(v[i]) : ''), ''));
export const paint = (el, html) => { el.innerHTML = val(html); return el; };
export const $ = (q, el = document) => el.querySelector(q), $$ = (q, el = document) => [...el.querySelectorAll(q)];

const ICONS = {
  home: 'M3 11l9-8 9 8v9a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1z', case: 'M4 8h16v11H4zM9 8V5h6v3M4 13h16', user: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21c0-4 4-6 8-6s8 2 8 6',
  users: 'M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM2 20c0-3.5 3.5-5 7-5s7 1.500 7 5M16 4.500a3.500 3.500 0 0 1 0 6.500M18 15.500c2.500.7 4 2.200 4 4.500', pen: 'M4 20l1-5L16 4l4 4L9 19zM14 6l4 4', shield: 'M12 3l8 3v6c0 5-3.500 8-8 9-4.500-1-8-4-8-9V6zM9 12l2 2 4-4',
  clock: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 2', leaf: 'M5 20c0-9 5-14 15-15 0 10-5 15-12 14M5 20c2-5 5-8 9-10', cash: 'M3 6h18v12H3zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM6.500 9v.010M17.500 15v.010', doc: 'M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6',
  cal: 'M4 6h16v14H4zM4 10h16M8 3v4M16 3v4', check: 'M4 12l5 5L20 6', bell: 'M6 16V11a6 6 0 0 1 12 0v5l2 2H4zM10 21h4', chart: 'M4 20V4M4 20h16M8 16v-4M13 16V8M18 16v-6', gear: 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM12 2v3M12 19v3M4.900 4.900l2.100 2.100M17 17l2.100 2.100M2 12h3M19 12h3M4.900 19.100L7 17M17 7l2.100-2.100',
  bolt: 'M13 2L5 14h6l-1 8 8-12h-6z', chat: 'M4 5h16v11H9l-5 4z', trash: 'M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13', search: 'M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM16 16l5 5', x: 'M5 5l14 14M19 5L5 19', eye: 'M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z',
  ok: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM8 12l3 3 5-6', warn: 'M12 3.500L2.500 20h19zM12 10v4.500M12 17v.010', bad: 'M8 3h8l5 5v8l-5 5H8l-5-5V8zM9 9l6 6M15 9l-6 6',
  moon: 'M20 14A8 8 0 0 1 10 4a8 8 0 1 0 10 10z', lang: 'M3 6h10M8 4v2c0 5-2 8-5 9M5 10c1 3 4 5 7 5M12 20l4-10 4 10M13.500 17h5', out: 'M10 4H5v16h5M14 8l4 4-4 4M18 12H9', menu: 'M4 7h16M4 12h16M4 17h16', board: 'M4 4h4v16H4zM10 4h4v10h-4zM16 4h4v13h-4z', mic: 'M12 14a3 3 0 0 0 3-3V6a3 3 0 0 0-6 0v5a3 3 0 0 0 3 3zM6 11a6 6 0 0 0 12 0M12 17v4',
};
export const icon = (n) => raw(`<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="${ICONS[n] || ICONS.doc}"/></svg>`);
const TONE = { ok: ['Active', 'Approved', 'Paid', 'Hired', 'Completed', 'Published', 'Live', 'Scored', 'Sent', 'Selected', 'Present', 'Submitted', 'Offer Accepted', 'Reimbursed', 'Marked', 'accept'], bad: ['Rejected', 'Absent', 'Inactive', 'Exited', 'Window Closed', 'Failed', 'Not Selected', 'Offer Declined', 'Disabled', 'Revoked', 'decline', 'auto-submitted'], warn: ['Pending', 'Pending Activation', 'Unpaid', 'Queued', 'Upcoming', 'Draft', 'Under Review', 'In Progress', 'Invited'] };
/** A status label. Good, waiting and refused each have their own icon shape, so colour is never the only sign. */
export const pill = (s, tone) => { const k = tone || Object.keys(TONE).find((x) => TONE[x].includes(s)) || ''; return s ? h`<span class="pill ${k}">${ICONS[k] && icon(k)}${t(s)}</span>` : ''; };
export const code = (s) => h`<span class="code">${s}</span>`;
/** An empty screen. `pic` names an illustration in art.js; leave it out inside small panels. */
export const empty = (title, text, action, pic) => h`<div class="empty">${pic && raw(art(pic))}<b>${title}</b>${text && h`<p>${text}</p>`}${action}</div>`;
export const note = (text, tone = '') => h`<div class="note ${tone}" role="${tone === 'bad' ? 'alert' : 'status'}">${ICONS[tone] && icon(tone)}<div>${text}</div></div>`;
export const pipe = (status) => h`<ol class="pipe" tabindex="0" aria-label="${t('Progress')}">${STAGES.map((s, i) => { const at = STAGES.indexOf(status); return h`<li class="${i < at ? 'done' : i === at ? 'now' : ''}" ${i === at ? raw('aria-current="step"') : ''}>${t(s)}</li>`; })}</ol>`;
export const btn = (label, act, o = {}) => h`<button type="button" class="btn ${o.cls || 'ghost'}" data-act="${act}" data-id="${o.id ?? ''}" data-v="${o.v ?? ''}" ${o.aria ? h`aria-label="${o.aria}"` : ''} ${o.off ? raw('disabled') : ''}>${o.icon ? icon(o.icon) : ''}${label}</button>`;
export const link = (label, href, cls = 'btn ghost') => h`<a class="${cls}" href="#/${href}">${label}</a>`;
export const kv = (pairs) => h`<dl class="kv">${pairs.filter((p) => p).map(([k, v]) => h`<div><dt>${k}</dt><dd>${v === '' || v === null || v === undefined ? '—' : v}</dd></div>`)}</dl>`;
export const skeleton = () => h`<div class="skel" role="status" aria-label="${t('Loading')}"><i></i><i></i><i></i></div>`;

// ---------- API ----------
export class ApiError extends Error { constructor(msg, status, data) { super(msg); this.status = status; this.data = data || {}; } }
export async function call(path, { method = 'GET', body, token = S.token, keepalive = false } = {}) {
  let r;
  try {
    r = await fetch(path, { method, keepalive, headers: { ...(body === undefined ? {} : { 'Content-Type': 'application/json' }), ...(token ? { Authorization: 'Bearer ' + token } : {}) }, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch { throw new ApiError(t('No connection. Check your internet and try again.'), 0); }
  if (r.ok) return r;
  let d = {}; try { d = await r.json(); } catch { /* not JSON */ }
  if (r.status === 401 && d.error === 'Login required' && token && token === S.token) { signOutLocal(); location.hash = '#/login'; }
  if (d.must_change_password) location.hash = '#/password';
  throw new ApiError(tx(d.error) || t('Something went wrong. Please try again.'), r.status, d);
}
export const api = async (path, o) => (await call(path, o)).json();
export const post = (path, body = {}, o = {}) => api(path, { method: 'POST', body, ...o });
export const put = (path, body = {}) => api(path, { method: 'PUT', body });
export const del = (path, body = {}) => api(path, { method: 'DELETE', body });
export function signIn(r) { S.token = r.token; S.me = r.user; save('tnhr_token', r.token); }
export function signOutLocal() { S.token = ''; S.me = null; save('tnhr_token', null); }

// ---------- routing ----------
export function go(path) { const to = '#/' + path; if (location.hash === to) refresh(); else location.hash = to; }
let _refresh = async () => {}; export const setRefresh = (f) => { _refresh = f; }; export const refresh = () => _refresh();
let leavers = []; export const onLeave = (f) => leavers.push(f); export const runLeave = () => { const l = leavers; leavers = []; l.forEach((f) => f()); };

// ---------- actions: one listener for the whole page, no inline handlers ----------
const ACTS = {}; export const on = (map) => Object.assign(ACTS, map);
async function run(name, el, ev, data) {
  const f = ACTS[name]; if (!f) return;
  const b = ev.type === 'submit' ? ev.submitter || $('button[type=submit],button:not([type])', el) : el;
  if (b?.getAttribute('aria-busy') === 'true') return;
  const isButton = b instanceof HTMLButtonElement; if (isButton) b.setAttribute('aria-busy', 'true');
  try { await f(el, data ?? el.dataset, ev); } catch (e) {
    const box = ev.type === 'submit' && $('.form-msg', el);
    if (box) { paint(box, note(e.message, 'bad')); box.scrollIntoView({ block: 'nearest' }); } else toast(e.message, { bad: true });
    if (!(e instanceof ApiError)) console.error(e);
  } finally { if (isButton) b.removeAttribute('aria-busy'); }
}
document.addEventListener('click', (e) => { const el = e.target.closest('[data-act]'); if (el && !el.disabled) { if (el.tagName === 'A') e.preventDefault(); run(el.dataset.act, el, e); } });
document.addEventListener('submit', (e) => { const f = e.target.closest('form'); if (!f) return; e.preventDefault(); if (f.dataset.form && checkForm(f)) { const m = $('.form-msg', f); if (m) m.textContent = ''; run(f.dataset.form, f, e, formData(f)); } });
for (const type of ['input', 'change']) document.addEventListener(type, (e) => { const el = e.target.closest(`[data-${type}]`); if (el) ACTS[el.dataset[type]]?.(el, el.dataset, e); if (e.target.getAttribute?.('aria-invalid')) clearErr(e.target); });

// ---------- forms ----------
/** Field spec: {name,label,type,value,options,required,hint,min,max,step,pattern,placeholder,wide,auto}. */
export function field(f) {
  const id = 'f_' + f.name + '_' + Math.random().toString(36).slice(2, 7), v = f.value ?? '', req = f.required ? raw(' required') : '';
  const extra = ['min', 'max', 'step', 'pattern', 'minlength', 'maxlength', 'placeholder', 'inputmode'].filter((k) => f[k] !== undefined).map((k) => h` ${raw(k)}="${f[k]}"`);
  if (f.type === 'checkbox') return h`<label class="check ${f.wide ? 'wide' : ''}"><input type="checkbox" name="${f.name}" ${v ? raw('checked') : ''}${req}><span>${f.label}${f.hint && h`<small class="mut">${f.hint}</small>`}</span></label>`;
  if (f.type === 'checks') return h`<fieldset class="wide"><legend>${f.label}</legend>${f.options.map((o) => h`<label class="check"><input type="checkbox" name="${f.name}[]" value="${o[0]}" ${(v || []).includes(o[0]) ? raw('checked') : ''}><span>${o[1]}</span></label>`)}</fieldset>`;
  if (f.type === 'csvfile') return h`<div class="f wide"><label for="${id}"><span class="lab">${f.label}</span></label><input type="file" id="${id}" accept=".csv,text/csv" data-change="csvfile" data-v="${f.into || 'csv'}"></div>`;
  let c;
  if (f.type === 'select') c = h`<select id="${id}" name="${f.name}"${req}>${f.options.map((o) => { const [k, l] = Array.isArray(o) ? o : [o, t(o)]; return h`<option value="${k}" ${String(k) === String(v) ? raw('selected') : ''}>${l}</option>`; })}</select>`;
  else if (f.type === 'textarea') c = h`<textarea id="${id}" name="${f.name}"${req}${extra} rows="${f.rows || 4}">${v}</textarea>`;
  else c = h`<input id="${id}" name="${f.name}" type="${f.type || 'text'}" value="${v}"${req}${extra} autocomplete="${f.auto || 'off'}">`;
  if (f.type === 'password') c = h`<span class="pw" style="display:block">${c}<button type="button" class="icon-btn" data-act="pw" aria-label="${t('Show or hide password')}">${icon('eye')}</button></span>`;
  return h`<div class="f ${f.wide || f.type === 'textarea' ? 'wide' : ''}"><label for="${id}"><span class="lab">${f.label}${f.required && h` <span class="req" aria-hidden="true">*</span>`}</span></label>${c}${f.hint && h`<small>${f.hint}</small>`}</div>`;
}
export const fields = (list) => h`<div class="fields">${list.filter(Boolean).map(field)}</div>`;
export const form = (name, list, submit, o = {}) => h`<form data-form="${name}" novalidate class="stack" ${o.id ? h`data-id="${o.id}"` : ''}><div class="form-msg"></div>${fields(list)}<div class="row"><button class="btn ${o.cls || 'main'}">${submit}</button>${o.more}</div></form>`;
on({ csvfile: async (i) => { if (i.files[0]) i.form.elements[i.dataset.v].value = await i.files[0].text(); }, pw: (b) => { const i = $('input', b.parentElement); i.type = i.type === 'password' ? 'text' : 'password'; } });
export function formData(f) {
  const out = {};
  for (const e of f.elements) {
    if (!e.name || e.disabled) continue;
    if (e.name.endsWith('[]')) { const k = e.name.slice(0, -2); out[k] ??= []; if (e.checked) out[k].push(e.value); } else if (e.type === 'checkbox') out[e.name] = e.checked;
    else if (e.type === 'radio') { if (e.checked) out[e.name] = e.value; else out[e.name] ??= ''; } else if (e.type === 'number') out[e.name] = e.value === '' ? '' : +e.value; else out[e.name] = e.value.trim();
  }
  return out;
}
function clearErr(e) { e.removeAttribute('aria-invalid'); e.removeAttribute('aria-describedby'); $('.err', e.closest('.f,.check') || document.createElement('i'))?.remove(); }
/** Check a form with our own messages, so Bangla users do not get the browser's English ones. */
export function checkForm(f) {
  let first = null;
  for (const e of f.elements) {
    if (!e.name || !e.willValidate) continue;
    clearErr(e); const v = e.validity; if (v.valid) continue;
    const msg = v.valueMissing ? (e.type === 'checkbox' ? t('Please tick this box to continue') : t('Please fill in this field')) : v.typeMismatch ? t('Enter a valid email address')
      : v.tooShort ? t('Use at least {n} characters', { n: num(e.minLength) }) : v.rangeUnderflow ? t('Must be {n} or more', { n: num(e.min, 2) }) : v.rangeOverflow ? t('Must be {n} or less', { n: num(e.max, 2) }) : v.patternMismatch && e.name.match(/mobile|phone/) ? t('Enter a mobile number like 01712345678') : t('Please check this value');
    const box = e.closest('.f,.check') || e.parentElement, id = 'e' + Math.random().toString(36).slice(2, 8);
    box.insertAdjacentHTML('beforeend', h`<div class="err" id="${id}">${msg}</div>`.s); e.setAttribute('aria-invalid', 'true'); e.setAttribute('aria-describedby', id); first ??= e;
  }
  first?.focus(); return !first;
}
export const PHONE = '(\\+?88)?01[3-9][0-9]{8}';

// ---------- dialogs and toasts ----------
/** Open a dialog. `body(close)` returns html. Resolves with the value passed to close(). */
export function dialog({ title, body, foot, cls = '', ready }) {
  return new Promise((done) => {
    const d = document.createElement('dialog'); d.className = cls; d.setAttribute('aria-label', title);
    let out; const close = (v) => { out = v; d.close(); };
    paint(d, h`<div class="d-head"><h3>${title}</h3><button type="button" class="icon-btn" data-x aria-label="${t('Close')}">${icon('x')}</button></div>${body}${foot}`);
    d.addEventListener('click', (e) => { if (e.target.closest('[data-x]') || e.target === d) close(); const c = e.target.closest('[data-close]'); if (c) close(c.dataset.close); });
    d.addEventListener('close', () => { d.remove(); done(out); });
    document.body.append(d); d.showModal(); ready?.(d, close);
  });
}
export const ask = (title, text, o = {}) => dialog({ title, body: h`<div class="d-body"><p>${text}</p></div>`, foot: h`<div class="d-foot"><button type="button" class="btn ghost" data-x>${t('Cancel')}</button><button type="button" class="btn ${o.danger ? 'danger' : 'main'}" data-close="1">${o.yes || t('Confirm')}</button></div>` }).then((v) => v === '1');
/** Form in a dialog. `save(data)` runs on submit; its error is shown inside the dialog. */
export function formDialog({ title, intro, list, submit, save: act, cls, danger }) {
  return dialog({
    title, cls, body: h`<form data-form="_dialog" novalidate style="display:contents"><div class="d-body stack">${intro && h`<p class="mut">${intro}</p>`}<div class="form-msg"></div>${fields(list)}</div><div class="d-foot"><button type="button" class="btn ghost" data-x>${t('Cancel')}</button><button class="btn ${danger ? 'danger' : 'main'}">${submit || t('Save')}</button></div></form>`,
    ready: (d, close) => { $('form', d)._save = async (data) => close((await act(data)) ?? true); $('input,select,textarea', d)?.focus(); },
  });
}
on({ _dialog: (f, data) => f._save(data) });
/** Show a one-time secret. It cannot be read again after closing. */
export const showSecret = (title, items, text) => dialog({ title, body: h`<div class="d-body stack"><p>${text || t('This is shown only once. Copy it now and share it privately.')}</p>${items.map(([k, v]) => h`<div><span class="lab">${k}</span><div class="secret">${v}</div></div>`)}</div>`, foot: h`<div class="d-foot"><button type="button" class="btn main" data-x>${t('I have copied it')}</button></div>` });
export function toast(msg, { bad, undo } = {}) {
  let box = $('#toasts'); if (!box) { box = document.createElement('div'); box.id = 'toasts'; box.setAttribute('aria-live', 'polite'); if (box.showPopover) box.popover = 'manual'; document.body.append(box); }
  const el = document.createElement('div'); el.className = 'toast' + (bad ? ' bad' : ''); if (bad) el.role = 'alert';
  paint(el, h`${icon(bad ? 'bad' : 'ok')}<span>${msg}</span>${undo && h`<button type="button">${t('Undo')}</button>`}`);
  $('button', el)?.addEventListener('click', async () => { el.remove(); try { await undo(); toast(t('Undone')); refresh(); } catch (e) { toast(e.message, { bad: true }); } });
  box.append(el); if (box.showPopover) { try { box.hidePopover(); } catch { /* not open */ } box.showPopover(); } // above open dialogs
  setTimeout(() => el.remove(), undo ? 9000 : bad ? 7000 : 4000);
}

/** Show a decision at once: the row fades while the server answers, and comes back if it refuses. The message still waits for the answer. */
export async function optimistic(el, work) {
  const row = el.closest('tr,.item,.card'); row?.classList.add('going');
  try { return await work(); } catch (e) { row?.classList.remove('going'); throw e; }
}

// ---------- documents and downloads ----------
/** Fetch a printable A4 page with the sign-in header and show it with a print button. */
/** Wait for the document's fonts, at most 3 seconds, so a printed page never uses the stand-in font. */
const fontsIn = (doc) => Promise.race([Promise.all([...doc.fonts].map((x) => x.load().catch(() => {}))), new Promise((ok) => setTimeout(ok, 3000))]);
export async function openDoc(path, o = {}) {
  let html = await (await call(path, o)).text();
  if (html.includes('data-qr=')) { const { qrSvg } = await import('./qr.js?v=__ASSET_VERSION__'); html = html.replace(/data-qr="([^"]+)">[^<]*(<br>[^<]*)?</g, (m, v) => `style="border:0">${qrSvg(new DOMParser().parseFromString(v, 'text/html').body.textContent)}<`); }
  return dialog({
    title: t('Document'), cls: 'doc', body: h`<iframe title="${t('Document')}"></iframe>`,
    foot: h`<div class="d-foot"><button type="button" class="btn ghost" data-x>${t('Close')}</button><button type="button" class="btn main" data-prn>${t('Print or save PDF')}</button></div>`,
    ready: (d) => { const f = $('iframe', d); f.srcdoc = html.replace('</head>', '<style>.printbtn{display:none}body{padding:22px}@media print{body{padding:0}}</style></head>'); $('[data-prn]', d).onclick = async () => { await fontsIn(f.contentDocument); f.contentWindow.focus(); f.contentWindow.print(); }; },
  });
}
export async function download(path, name, o) {
  const blob = await (await call(path, o)).blob(); saveFile(blob, name);
}
export function saveFile(data, name) { const a = document.createElement('a'); a.href = URL.createObjectURL(data instanceof Blob ? data : new Blob([data])); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000); }
on({ doc: (el) => openDoc(el.dataset.v), dl: (el) => download(el.dataset.v, el.dataset.id) });

// ---------- lists: search, filters, saved filters, paging, selection ----------
const LISTS = {};
export const table = (cols, rows, o = {}) => h`<div class="tblwrap"><table class="rt">${o.caption && h`<caption>${o.caption}</caption>`}<thead><tr>${cols.map((c) => h`<th scope="col" class="${c.n ? 'n' : ''}">${c.h || h`<span class="sr">${t('Actions')}</span>`}</th>`)}</tr></thead><tbody>${rows.map((r) => h`<tr>${cols.map((c, i) => h`<td data-l="${c.sel ? '' : c.h || ''}" class="${c.n ? 'n' : ''} ${c.lead ?? i === (cols[0].sel ? 1 : 0) ? 'lead' : ''} ${c.h && !c.sel ? '' : 'act'}">${c.v(r)}</td>`)}</tr>`)}</tbody></table></div>`;
/**
 * A list with search, filters, saved filters, paging, selection and bulk actions.
 * spec: {key, rows, cols, text(row), filters:[{name,label,options,get(row)}], bulk:[{label,act}], none:html}
 */
export function list(spec) {
  const st = (LISTS[spec.key] = { q: '', f: {}, page: 1, sel: new Set(), ...(LISTS[spec.key] ? { q: LISTS[spec.key].q, f: LISTS[spec.key].f } : {}), spec });
  return h`<div class="stack" data-list="${spec.key}"><div class="toolbar" ${spec.rows.length ? '' : raw('hidden')}>
    <input type="search" value="${st.q}" placeholder="${t('Search this list')}" aria-label="${t('Search this list')}" data-input="l.q">
    ${(spec.filters || []).map((f) => h`<select data-change="l.f" data-v="${f.name}" aria-label="${f.label}"><option value="">${f.label}</option>${f.options.map((o) => h`<option value="${o}" ${st.f[f.name] === o ? raw('selected') : ''}>${t(o)}</option>`)}</select>`)}
    <span data-saved class="row">${savedRow(spec.key)}</span></div><div data-rows>${listRows(st)}</div></div>`;
}
const savedAll = () => { try { return JSON.parse(read('tnhr_filters', '{}')); } catch { return {}; } };
const savedRow = (key) => { const s = savedAll()[key] || []; return h`${s.length ? h`<select data-change="l.load" aria-label="${t('Saved filters')}"><option value="">${t('Saved filters')}</option>${s.map((x, i) => h`<option value="${i}">${x.name}</option>`)}</select>` : ''}<button type="button" class="btn ghost" data-act="l.save">${t('Save filter')}</button>`; };
function listRows(st) {
  const { spec } = st, q = st.q.toLowerCase(), size = spec.size || 50;
  const hits = spec.rows.filter((r) => (!q || String(spec.text(r)).toLowerCase().includes(q)) && (spec.filters || []).every((f) => !st.f[f.name] || String(f.get(r) ?? '') === st.f[f.name]));
  if (!spec.rows.length) return spec.none || empty(t('Nothing here yet'));
  if (!hits.length) return empty(t('No matches'), t('Try a different search or clear the filters.'), btn(t('Clear filters'), 'l.clear'));
  const part = hits.slice(0, size * st.page), sel = spec.bulk && { h: '', sel: true, v: (r) => h`<input type="checkbox" data-change="l.sel" value="${r.id}" aria-label="${t('Select')} ${spec.name?.(r) || r.id}" ${st.sel.has(+r.id) ? raw('checked') : ''}>` };
  return h`${table(sel ? [sel, ...spec.cols] : spec.cols, part)}<p class="mut" style="margin-top:8px">${t('Showing {a} of {b}', { a: num(part.length), b: num(hits.length) })} ${part.length < hits.length && btn(t('Show more'), 'l.more', { cls: 'ghost small' })}</p>
   ${spec.bulk && h`<div class="bulk" ${st.sel.size ? '' : raw('hidden')}><b data-n>${t('{n} selected', { n: num(st.sel.size) })}</b>${spec.bulk.map((b) => btn(b.label, b.act, { cls: b.cls || 'main', v: spec.key }))}<button type="button" class="btn ghost" data-act="l.none">${t('Clear')}</button></div>`}`;
}
const lst = (el) => { const box = el.closest('[data-list]'); return [LISTS[box.dataset.list], box]; };
const redraw = (el, keep) => { const [st, box] = lst(el); if (!keep) st.page = 1; paint($('[data-rows]', box), listRows(st)); };
export const selected = (key) => [...LISTS[key].sel];
on({
  'l.q': (el) => { lst(el)[0].q = el.value; redraw(el); }, 'l.f': (el) => { lst(el)[0].f[el.dataset.v] = el.value; redraw(el); }, 'l.more': (el) => { lst(el)[0].page++; redraw(el, true); },
  'l.clear': (el) => { const [st, box] = lst(el); st.q = ''; st.f = {}; $$('.toolbar select,.toolbar input', box).forEach((x) => { x.value = ''; }); redraw(el); },
  'l.sel': (el) => { const [st, box] = lst(el); el.checked ? st.sel.add(+el.value) : st.sel.delete(+el.value); const b = $('.bulk', box); b.hidden = !st.sel.size; $('[data-n]', b).textContent = t('{n} selected', { n: num(st.sel.size) }); },
  'l.none': (el) => { lst(el)[0].sel.clear(); redraw(el, true); },
  'l.save': async (el) => { const [st, box] = lst(el); if (!st.q && !Object.values(st.f).some(Boolean)) return toast(t('Search or choose a filter first, then save it.')); const key = st.spec.key;
    await formDialog({ title: t('Save filter'), list: [{ name: 'name', label: t('Filter name'), required: true, maxlength: 40 }], save: (d) => { const all = savedAll(); all[key] = [...(all[key] || []), { name: d.name, q: st.q, f: st.f }].slice(-12); save('tnhr_filters', JSON.stringify(all)); } }); paint($('[data-saved]', box), savedRow(key)); },
  'l.load': (el) => { const [st, box] = lst(el), s = savedAll()[st.spec.key]?.[el.value]; if (!s) return; st.q = s.q; st.f = { ...s.f }; $('input[type=search]', box).value = s.q; $$('[data-change="l.f"]', box).forEach((x) => { x.value = s.f[x.dataset.v] || ''; }); redraw(el); },
});
export const tabs = (name, items, cur) => h`<div class="tabs" role="tablist">${items.map(([k, l]) => h`<button type="button" role="tab" aria-selected="${String(k === cur)}" data-act="${name}" data-v="${k}">${l}</button>`)}</div>`;
export const pick = (rows, key = 'name', id = 'id') => rows.map((r) => [r[id], r[key]]);
export const uniq = (rows, f) => [...new Set(rows.map(f).filter(Boolean))].sort();
