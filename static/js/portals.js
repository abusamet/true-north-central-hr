// Guest portals with their own sign-in: viva panel, external examiner, joining.
import { PHONE, $, h, paint, t, tx, api, post, on, refresh, btn, link, pill, note, form, field, fields, ask, toast, openDoc, num, money, day, when, empty, tabs, kv } from './core.js?v=__ASSET_VERSION__';

const tok = (k) => sessionStorage.getItem(k) || '';
/** Load with a portal token; on 401 forget it and return null so the sign-in form shows. */
async function load(k, path) { if (!tok(k)) return null; try { return await api(path, { token: tok(k) }); } catch (e) { if (e.status !== 401) throw e; sessionStorage.removeItem(k); return null; } }
const signForm = (title, text, act, id, ph) => h`<div class="auth-wrap"><div class="card stack"><h1>${title}</h1><p class="mut">${text}</p>${form(act, [{ name: 'code', label: id, required: true, placeholder: ph, auto: 'username' }, { name: 'passcode', type: 'password', label: t('Passcode'), required: true, auto: 'current-password' }], t('Sign in'))}</div></div>`;
const top = (title, text, k) => h`<div class="head"><div><h1>${title}</h1><p class="mut">${text}</p></div>${btn(t('Sign out'), 'pt.out', { v: k })}</div>`;
on({ 'pt.out': async (b) => { await post('/api/auth/logout', {}, { token: tok(b.dataset.v) }).catch(() => {}); sessionStorage.removeItem(b.dataset.v); refresh(); } });

export async function vViva(el) {
  const s = await load('tnhr_panel', '/api/panel/sessions');
  if (!s) return paint(el, signForm(t('Viva panel'), t('Sign in with the Panelist ID and passcode from HR.'), 'viva.in', t('Panelist ID'), 'PANEL-001'));
  paint(el, h`<div class="stack">${top(t('Your viva sessions'), t('A submitted score is final.'), 'tnhr_panel')}${s.length ? s.map((v) => h`<article class="card stack"><div class="row between"><div><h2 class="h3">${v.candidate}</h2><span class="mut">${v.app_id} · ${v.job_title} · ${when(v.at)} · ${v.venue}</span></div>${pill(v.status)}</div>
    ${v.status === 'Scored' ? h`<p>${t('Your score')}: <b class="num">${num(v.score, 1)}/${num(100)}</b>${v.remarks && ` · ${v.remarks}`}</p>` : form('viva.score', [{ name: 'score', type: 'number', label: t('Score out of 100'), required: true, min: 0, max: 100, step: 0.5 }, { name: 'remarks', label: t('Remarks') }], t('Submit score'), { id: v.id })}</article>`) : empty(t('No sessions yet'), t('HR will assign your candidates here.'), '', 'people')}</div>`);
}
on({
  'viva.in': async (f, d) => { sessionStorage.setItem('tnhr_panel', (await post('/api/panel/login', d, { token: '' })).token); refresh(); },
  'viva.score': async (f, d) => { if (!(await ask(t('Submit this score?'), t('{n} out of 100. You cannot change it later.', { n: num(d.score, 1) })))) return; await post(`/api/panel/sessions/${f.dataset.id}/score`, d, { token: tok('tnhr_panel') }); toast(t('Score submitted')); refresh(); },
});

export async function vExaminer(el) {
  const q = await load('tnhr_examiner', '/api/examiner/queue');
  if (!q) return paint(el, signForm(t('External examiner'), t('Scripts are blind: you never see who wrote them.'), 'exr.in', t('Examiner ID'), 'EXAMINER-001'));
  paint(el, h`<div class="stack">${top(t('Scripts to mark'), t('{n} waiting. Names are hidden.', { n: num(q.length) }), 'tnhr_examiner')}${q.length ? q.map((s) => h`<article class="card stack"><h2 class="h3">${s.exam} · ${t('Script {n}', { n: num(s.attempt_id) })}</h2>${s.written.map((w) => h`<div><p><b>${w.question}</b> <span class="mut">(${t('{n} marks', { n: num(w.marks, 1) })})</span></p><div class="admit" style="white-space:pre-wrap">${w.answer || h`<span class="mut">${t('No answer')}</span>`}</div></div>`)}
    ${form('exr.mark', [{ name: 'marks', type: 'number', label: t('Marks out of {n}', { n: num(s.written_total, 1) }), required: true, min: 0, max: s.written_total, step: 0.5 }, { name: 'remarks', label: t('Remarks') }], t('Submit marks'), { id: s.attempt_id })}</article>`) : empty(t('All scripts are marked'), t('New scripts appear here when candidates submit.'), '', 'clear')}</div>`);
}
on({
  'exr.in': async (f, d) => { sessionStorage.setItem('tnhr_examiner', (await post('/api/examiner/login', d, { token: '' })).token); refresh(); },
  'exr.mark': async (f, d) => { if (!(await ask(t('Submit these marks?'), t('{n} marks. You cannot change them later.', { n: num(d.marks, 1) })))) return; await post(`/api/examiner/attempts/${f.dataset.id}/mark`, d, { token: tok('tnhr_examiner') }); toast(t('Marks submitted')); refresh(); },
});

// ---------- joining ----------
let mode = 'code', cred = null;
const doc = (k) => ({ nid: t('National ID'), photo: t('Passport photo'), education_certificate: t('Education certificate') }[k] || tx(k));
export async function vJoining(el, r) {
  if (!cred) return paint(el, h`<div class="auth-wrap"><div class="card stack"><h1>${t('Joining and onboarding')}</h1><p class="mut">${t('Read your appointment letter, answer the offer and send your joining details.')}</p>${tabs('join.mode', [['code', t('Application Code')], ['token', t('Onboarding token')]], mode)}
    ${form('join.in', [mode === 'code' ? { name: 'code', label: t('Application Code'), required: true, placeholder: 'TN-2026-0001' } : { name: 'token', label: t('Onboarding token'), required: true, placeholder: 'TN-ONB-XXXXXXXX' }, { name: 'mobile', type: 'tel', label: t('Registered mobile number'), required: true, pattern: PHONE, placeholder: '01XXXXXXXXX' }], t('Open joining page'))}</div></div>`);
  let d; try { d = await post('/api/joining/access', cred, { token: '' }); } catch (e) { cred = null; throw e; }
  const f = d.form || {}, docs = f.documents || {}, open = d.offer && !d.offer_decision;
  paint(el, h`<div class="stack"><div class="head"><div><h1>${d.candidate}</h1><p class="mut">${d.job_title} · ${d.company} · ${d.app_id}</p></div><div class="row">${pill(d.offer_decision ? (d.offer_decision === 'accept' ? 'Offer Accepted' : 'Offer Declined') : d.onboarding_status)}${btn(t('Sign out'), 'join.out')}</div></div>
   ${d.offer ? h`<section class="card stack"><h2 class="h3">${t('Your offer')}</h2>${kv([[t('Monthly salary'), money(d.offer.salary)], [t('Joining date'), day(d.offer.joining)], d.offer_decided_at && [t('You answered on'), when(d.offer_decided_at)]])}<div class="admit" style="white-space:pre-line">${d.appointment_letter}</div><div class="row">${btn(t('Open appointment letter'), 'join.letter')}${open && h`${btn(t('Accept offer'), 'join.answer', { v: 'accept', cls: 'main' })}${btn(t('Decline'), 'join.answer', { v: 'decline' })}`}</div></section>`
    : note(t('Your offer is not ready yet. The appointment letter appears here after HR approves it.'))}
   ${d.offer_decision !== 'decline' && h`<section class="card stack"><h2 class="h3">${t('Joining details')}</h2>${form('join.save', [{ name: 'bank_name', label: t('Bank name'), value: f.bank_name, required: true }, { name: 'bank_account', label: t('Account number'), value: f.bank_account, required: true, inputmode: 'numeric' }, { name: 'emergency_name', label: t('Emergency contact name'), value: f.emergency_name, required: true }, { name: 'emergency_phone', type: 'tel', label: t('Emergency contact mobile'), value: f.emergency_phone, required: true, pattern: PHONE }, { name: 'documents', type: 'checks', label: t('Papers you have ready to bring'), value: Object.keys(docs).filter((k) => docs[k]), options: d.checklist.map((k) => [k, doc(k)]) }], t('Send joining details'))}</section>`}</div>`);
}
on({
  'join.mode': (b) => { mode = b.dataset.v; refresh(); }, 'join.out': () => { cred = null; refresh(); },
  'join.in': async (f, d) => { await post('/api/joining/access', d, { token: '' }); cred = d; refresh(); },
  'join.letter': () => openDoc('/api/joining/appointment-letter', { method: 'POST', body: cred, token: '' }),
  'join.answer': async (b) => { const yes = b.dataset.v === 'accept'; if (!(await ask(yes ? t('Accept this offer?') : t('Decline this offer?'), t('Your answer is recorded with the time and is final.'), { yes: yes ? t('Accept offer') : t('Decline'), danger: !yes }))) return; await post('/api/joining/offer-decision', { ...cred, decision: b.dataset.v }, { token: '' }); toast(yes ? t('Offer accepted. Welcome to True North.') : t('Your answer is recorded')); refresh(); },
  'join.save': async (f, d) => { const r = await post('/api/joining/submit', { ...cred, form: { ...d, documents: Object.fromEntries(['nid', 'photo', 'education_certificate'].map((k) => [k, d.documents.includes(k)])) } }, { token: '' }); toast(r.missing.length ? t('Saved. Still missing: {list}', { list: r.missing.map((x) => doc(String(x).replace('document:', ''))).join(', ') }) : t('Joining details sent')); refresh(); },
});
