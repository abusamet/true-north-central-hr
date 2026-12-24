// Exam hall: windows, check-in, waiting room, paper, autosave and the screen-lock rule.
// The server decides everything that matters (window, single attempt, leaves, time). This page only reports to it.
import { S, PHONE, $, $$, h, raw, paint, t, tx, api, post, go, on, onLeave, refresh, note, pill, btn, link, form, field, ask, toast, num, when, empty } from './core.js?v=__ASSET_VERSION__';

const KEY = 'tnhr_exam';
const kept = () => { try { return JSON.parse(sessionStorage.getItem(KEY)); } catch { return null; } };
const keep = (v) => (v ? sessionStorage.setItem(KEY, JSON.stringify(v)) : sessionStorage.removeItem(KEY));
const O = { token: '' };
const parts = (s) => [[Math.floor(s / 86400), t('days')], [Math.floor(s / 3600) % 24, t('hours')], [Math.floor(s / 60) % 60, t('minutes')], [s % 60, t('seconds')]];
const count = (s) => h`<div class="count" role="timer">${parts(Math.max(0, Math.round(s))).map(([n, l]) => h`<div><b>${num(n)}</b>${l}</div>`)}</div>`;
/** Count down from the seconds the server gave, using the monotonic clock (changing the device clock does nothing). */
function countdown(sec, tick, end) {
  const stop = performance.now() + sec * 1000; let done = false;
  const f = () => { const left = (stop - performance.now()) / 1000; tick(left); if (left <= 0 && !done) { done = true; clearInterval(id); end?.(); } };
  const id = setInterval(f, 500); f(); onLeave(() => clearInterval(id)); return () => clearInterval(id);
}
const facts = (w) => h`<p class="mut">${w.company ? w.company + ' · ' : ''}${w.job_title || ''}</p><div class="row">${pill(w.state)}${w.revised_schedule && pill(t('Revised schedule'), 'warn')}<span class="pill">${t('{n} MCQ', { n: num(w.sections.mcq_count) })}</span><span class="pill">${t('{n} written', { n: num(w.sections.written_count) })}</span><span class="pill">${t('{n} minutes', { n: num(w.duration_min) })}</span><span class="pill">${t('{n} marks', { n: num(w.sections.total_marks, 1) })}</span></div><p style="margin-top:10px">${w.starts_at ? when(w.starts_at) : t('Open now')} · ${tx(w.venue)}</p>`;

export async function vExamPortal(el, r) {
  const k = kept();
  if (k) { try { const w = await api('/api/exam/waiting-room', { token: k.token }); if (['waiting', 'live'].includes(w.attempt_state)) return waiting(el, w); keep(null); } catch (e) { if (!e.status) throw e; keep(null); } }
  const wins = await api('/api/exam-windows'), w = wins.find((x) => x.id === +r.sub);
  if (w) return entryForm(el, w);
  wins.sort((a, b) => ['Live', 'Upcoming', 'Window Closed'].indexOf(a.state) - ['Live', 'Upcoming', 'Window Closed'].indexOf(b.state));
  paint(el, h`<div class="stack"><div><h1>${t('Online exam')}</h1><p class="mut">${t('Choose your paper. You need your roll or Application Code and the Hall PIN from HR.')}</p></div>
   ${wins.length ? wins.map((x) => h`<article class="card"><h2 class="h3">${x.title}</h2>${facts(x)}${x.state === 'Upcoming' ? h`<div data-cd="${x.seconds_to_start}">${count(x.seconds_to_start)}</div>` : ''}${x.state === 'Window Closed' ? h`<p class="mut">${t('This exam has ended.')}</p>` : link(t('Check in'), 'examportal/' + x.id, 'btn gold')}</article>`) : empty(t('No exam is scheduled'), t('HR will publish your exam window here.'), '', 'exam')}
   <div class="card"><h2 class="h3">${t('Before you start')}</h2>${rules()}</div></div>`);
  $$('[data-cd]', el).forEach((c) => el.addEventListener('mounted', () => countdown(+c.dataset.cd, (s) => paint(c, count(s)), refresh), { once: true }));
}
const rules = () => h`<ul><li>${t('You have one attempt. Check-in is final and the timer cannot be paused.')}</li><li>${t('One timer covers the MCQ and written parts. Answers are saved while you work and sent when time ends.')}</li><li>${t('Do not leave the exam screen. The first time, you have 5 seconds to come back. A longer absence, or a second one, ends the exam and sends your answers.')}</li><li>${t('Turn off calls and notifications before you begin.')}</li></ul>`;

function entryForm(el, w) {
  const me = S.me?.role === 'Candidate' ? S.me : null;
  paint(el, h`<div class="auth-wrap" style="max-width:640px"><div class="card stack"><div><h1>${w.title}</h1>${facts(w)}</div><div class="note warn"><b>${t('Screen-lock rule')}</b><br>${t('Do not leave the exam screen. The first time, you have 5 seconds to come back. A longer absence, or a second one, ends the exam and sends your answers.')}</div>
   ${form('exam.in', [{ name: 'hall_pin', label: t('Hall PIN'), required: true, hint: t('Given by HR for this exam') }, { name: 'full_name', label: t('Full name'), required: true, value: me?.name, auto: 'name' }, { name: 'mobile', type: 'tel', label: t('Mobile number'), required: true, pattern: PHONE, value: me?.profile.phone, placeholder: '01XXXXXXXXX' }, { name: 'email', type: 'email', label: t('Email address'), required: true, value: me?.email }, { name: 'roll_id', label: t('Exam roll'), placeholder: 'TN-EXAM-0001', hint: t('Printed on your admit card') }, { name: 'code', label: t('Application Code'), placeholder: 'TN-2026-0001', hint: t('Only if you do not have the roll') },
    { name: 'declaration', type: 'checkbox', required: true, wide: true, label: t('I understand: one attempt only, and leaving the screen can end my exam.') }], t('Check in and enter'), { id: w.id, more: link(t('Back'), 'examportal') })}</div></div>`);
}
on({
  'exam.in': async (f, d) => { if (!d.roll_id && !d.code) throw new Error(t('Enter your exam roll or your Application Code')); const r = await post('/api/exam/entry', { ...d, exam_id: +f.dataset.id }, O); keep({ token: r.entry_token, exam: +f.dataset.id }); go('examportal'); },
  'exam.drop': async () => { if (await ask(t('Use another candidate?'), t('Your check-in stays recorded. You can check in again with the same details.'))) { keep(null); refresh(); } },
  'exam.open': () => openPaper(),
});

function waiting(el, r) {
  const w = r.window, live = r.paper_unlocked;
  paint(el, h`<div class="auth-wrap" style="max-width:640px"><div class="card stack"><div><h1>${w.title}</h1>${facts(w)}</div>${live ? h`${note(t('The paper is open and the timer is running.'), 'ok')}${r.leave_count > 0 && note(t('You already left the screen once. Leaving again ends the exam.'), 'bad')}` : h`<div><b>${t('The exam starts in')}</b><div data-cd>${count(w.seconds_to_start)}</div></div>${note(t('You are checked in. The paper opens by itself at the start time. Keep this page open.'))}`}
   <div class="row">${btn(t('Open exam paper'), 'exam.open', { cls: 'gold', off: !live })}${btn(t('Use another candidate'), 'exam.drop')}</div></div></div>`);
  if (!live) el.addEventListener('mounted', () => {
    const c = $('[data-cd]', el); let id = 0;
    countdown(w.seconds_to_start, (s) => paint(c, count(s)), () => { id = setInterval(check, 2000); check(); });
    const check = async () => { try { const n = await api('/api/exam/waiting-room', { token: kept().token }); if (n.paper_unlocked) { clearInterval(id); refresh(); } } catch { /* try again on the next tick */ } };
    onLeave(() => clearInterval(id));
  }, { once: true });
}

// ---------- the paper ----------
let X = null; // {token, exam, qs, leaves, away, timer, done, dirty}
const answers = () => Object.fromEntries(X.qs.map((q, i) => [i, q.type === 'written' ? $(`#a${i}`).value : $(`input[name=a${i}]:checked`)?.value || '']));
async function openPaper() {
  const k = kept(), r = await post('/api/exam/paper', { entry_token: k.token }, O), backup = k.answers || {};
  try { await document.documentElement.requestFullscreen?.({ navigationUI: 'hide' }); } catch { /* phones without fullscreen still have the leave rule */ }
  const old = { ...r.answers, ...backup };
  X = { token: k.token, exam: k.exam, qs: r.questions, leaves: r.leave_count, away: 0, done: false, dirty: false, fs: !!document.fullscreenElement };
  document.body.classList.add('in-exam');
  let sec = ''; const app = $('#app');
  paint(app, h`<div class="stack"><div class="exam-bar"><b>${r.window.title}</b><span class="time" id="xt" role="timer" aria-label="${t('Time left')}"></span><span id="xs" class="small" aria-live="polite">${t('Answers are saved automatically')}</span></div>
   <nav class="palette-q" aria-label="${t('Questions')}">${X.qs.map((q, i) => h`<a href="#q${i}" data-act="exam.q" data-v="${i}" id="p${i}">${num(i + 1)}</a>`)}</nav>
   <form id="xf" class="stack" autocomplete="off">${X.qs.map((q, i) => { const s = q.type === 'written' ? t('Section B: Written') : t('Section A: MCQ'), head = s !== sec; sec = s; return h`${head && h`<h2>${s}</h2>`}<fieldset class="card q" id="q${i}" tabindex="-1"><legend class="sr">${t('Question {n}', { n: num(i + 1) })}</legend><p><b>${num(i + 1)}.</b> ${q.q} <span class="mut">(${t('{n} marks', { n: num(q.marks, 1) })})</span></p>
     ${q.type === 'written' ? h`<textarea id="a${i}" rows="7" autocorrect="off" autocapitalize="off" spellcheck="false" aria-label="${t('Your answer')}">${old[i] || ''}</textarea>` : q.options.map((o) => h`<label class="opt"><input type="radio" name="a${i}" value="${o}" ${old[i] === o ? raw('checked') : ''}><span>${o}</span></label>`)}</fieldset>`; })}
   <div class="row">${btn(t('Submit exam'), 'exam.send', { cls: 'gold' })}</div></form></div>`);
  scrollTo(0, 0); marks();
  $('#xf').addEventListener('input', () => { X.dirty = true; keep({ ...kept(), answers: answers() }); marks(); });
  const stopTimer = countdown(r.seconds_left, (s) => { const e = $('#xt'); if (!e) return; s = Math.max(0, Math.ceil(s)); e.textContent = `${num(Math.floor(s / 60))}:${String(s % 60).padStart(2, '0').replace(/\d/g, (d) => num(d))}`; e.classList.toggle('low', s <= 300); }, () => finish(true, 'timer expired'));
  const saver = setInterval(autosave, 6000);
  X.stop = () => { stopTimer(); clearInterval(saver); clearInterval(X.timer); document.removeEventListener('visibilitychange', vis); removeEventListener('blur', leave); removeEventListener('focus', back); document.removeEventListener('fullscreenchange', fs); removeEventListener('beforeunload', warn); $('#lockoverlay')?.remove(); document.body.classList.remove('in-exam'); if (document.fullscreenElement) document.exitFullscreen().catch(() => {}); };
  onLeave(() => { if (X && !X.done) { leave(); X.stop(); } });
  document.addEventListener('visibilitychange', vis); addEventListener('blur', leave); addEventListener('focus', back); document.addEventListener('fullscreenchange', fs); addEventListener('beforeunload', warn);
}
const marks = () => { const a = answers(); X.qs.forEach((q, i) => $(`#p${i}`).classList.toggle('done', !!String(a[i]).trim())); };
const warn = (e) => { if (X && !X.done) e.preventDefault(); };
async function autosave() {
  if (!X || X.done || !X.dirty) return; X.dirty = false; const s = $('#xs');
  try { await post('/api/exam/save', { entry_token: X.token, answers: answers() }, O); s.textContent = t('Saved at {time}', { time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) }); } catch (e) { if (e.status === 409) return finish(true, 'timer expired'); X.dirty = true; s.textContent = t('Not saved yet. Trying again.'); }
}

// ---------- screen-lock rule ----------
const report = (kind, away = 0) => post('/api/exam/proctor-event', { entry_token: X.token, kind, away_seconds: away, answers: answers() }, { ...O, keepalive: JSON.stringify(answers()).length < 50000 }).catch((e) => (e.status === 409 ? { auto_submitted: true } : {}));
const vis = () => (document.hidden ? leave() : back());
const fs = () => { if (X?.fs && !document.fullscreenElement) leave(true); };
async function leave(fromFs) {
  if (!X || X.done || X.away) return;
  X.away = performance.now(); X.leaves++; const n = X.leaves; lock(fromFs === true);
  const r = await report('leave'); if (r.auto_submitted || n >= 2) return ended(r);
}
function lock(fromFs) {
  const o = document.createElement('div'); o.id = 'lockoverlay'; o.setAttribute('role', 'alertdialog'); o.setAttribute('aria-modal', 'true'); o.setAttribute('aria-label', t('Exam screen locked'));
  paint(o, h`<div><h2>${t('Exam screen locked')}</h2><p>${t('You left the exam screen. Come back now.')}</p><b>${num(5)}</b><p>${t('If you stay away, or leave a second time, the exam ends and your answers are sent.')}</p><button type="button" class="btn gold" data-back>${t('Return to the exam')}</button></div>`);
  document.body.append(o); $('[data-back]', o).onclick = back; $('[data-back]', o).focus();
  X.timer = setInterval(async () => { const s = 5 - (performance.now() - X.away) / 1000; $('b', o).textContent = num(Math.max(0, Math.ceil(s))); if (s <= 0) { clearInterval(X.timer); ended(await report('return', 6)); } }, 200);
}
async function back(e) {
  if (!X || X.done || !X.away || document.hidden) return;
  if (X.fs && !document.fullscreenElement) { if (!e?.isTrusted || e.type !== 'click') return; try { await document.documentElement.requestFullscreen(); } catch { return; } } // needs a tap to go fullscreen again
  const away = (performance.now() - X.away) / 1000; if (away > 5) return; // the timer above ends it
  X.away = 0; clearInterval(X.timer); $('#lockoverlay')?.remove(); const r = await report('return', away); if (r.auto_submitted) ended(r);
}
async function ended(r) { if (!X || X.done) return; if (!r.auto_submitted) return finish(true, 'left the exam screen'); done(true); } // offline: send as soon as possible

async function finish(auto, reason) {
  if (!X || X.done || X.sending) return; X.sending = true; clearInterval(X.timer); $('#lockoverlay')?.remove(); const body = { entry_token: X.token, answers: answers(), tab_switches: X.leaves, auto, auto_reason: reason || null };
  $$('#xf textarea,#xf input,#xf button').forEach((e) => { e.disabled = true; });
  for (let n = 1; ; n++) {
    try { await post(`/api/exams/${X.exam}/submit`, body, O); return done(auto); } catch (e) {
      if (e.status === 409) return done(auto); if (e.status) { X.sending = false; $$('#xf textarea,#xf input,#xf button').forEach((x) => { x.disabled = false; }); throw e; }
      $('#xs').textContent = t('No connection. Your answers are kept on this device. Trying again ({n}).', { n: num(n) }); await new Promise((ok) => setTimeout(ok, 3000));
    }
  }
}
function done(auto) {
  X.done = true; X.stop(); keep(null);
  paint($('#app'), h`<div class="auth-wrap"><div class="card stack"><h1>${t('Your exam is submitted')}</h1>${auto && note(t('It was sent automatically because time ended or you left the exam screen.'), 'warn')}<p>${t('Your answers were received. Marks are confidential. HR will publish your selection status.')}</p><div class="row">${link(t('See my status'), 'checkin', 'btn gold')}${link(t('Home'), 'home')}</div></div></div>`); scrollTo(0, 0);
}
on({
  'exam.q': (b) => { const q = $('#q' + b.dataset.v); q.scrollIntoView({ block: 'center' }); q.focus({ preventScroll: true }); },
  'exam.send': async () => { const left = Object.values(answers()).filter((x) => !String(x).trim()).length; if (await ask(t('Submit your exam?'), left ? t('{n} questions have no answer. You cannot come back after you submit.', { n: num(left) }) : t('You cannot come back after you submit.'), { yes: t('Submit exam') })) await finish(false); },
});
