// Public and candidate pages: home, careers, applications, guest dashboard, notices, organization.
import { code, S, STAGES, PHONE, $, h, raw, paint, t, tx, api, post, put, go, on, refresh, icon, btn, link, pill, pipe, note, empty, kv, field, fields, form, formDialog, ask, toast, dialog, openDoc, num, money, day, when, tabs, uniq, saveFile, call } from './core.js?v=__ASSET_VERSION__';
import { art } from './art.js?v=__ASSET_VERSION__';

// ---------- home ----------
export async function vHome(el) {
  const [p, jobs] = await Promise.all([api('/api/portals'), api('/api/jobs')]);
  const cards = [['login', 'shield', t('Staff & Management Hub'), t('Attendance, leave, payroll and approvals for True North staff.'), t('Sign in')], ['jobs', 'case', t('Careers & Digital Apply'), t('Read open circulars and apply online. You get an Application Code at once.'), t('See open roles')],
    ['examportal', 'pen', t('Online Exam Portal'), t('Enter with your roll and Hall PIN. One attempt, one timer.'), t('Enter exam hall')], ['viva', 'mic', t('Viva Voce Guest Portal'), t('Invited panel members see their candidates and submit locked scores.'), t('Panel sign-in')]];
  const caps = [[t('One record for every person'), t('Each employee has one record. A transfer to another company keeps attendance, leave and payroll history.')], [t('Exams that stay fair'), t('Hall PIN, waiting room, single attempt, screen-lock rule and blind marking protect every written test.')],
    [t('Viva boards with locked scores'), t('Panel members score from their own sign-in. A submitted score cannot be changed.')], [t('Pay you can read line by line'), t('Basic, allowances, overtime, loans and tax are separate lines. Paid items are locked.')],
    [t('Attendance that fits the workplace'), t('Office QR, phone location, attendance devices or file import. Holidays and shifts are respected.')], [t('An assistant in English, Bangla and Banglish'), t('Ask about people, leave or payroll. It acts only after you confirm.')]];
  paint(el, h`<section class="hero2"><div class="band"><div>
     <h1>${t('One Central Command for Every True North Company.')}</h1>
     <p class="sub">${t('Hiring, exams, attendance, leave and payroll for True North, in one place and in two languages.')}</p>
     <div class="row"><a class="btn main" href="#/jobs">${t('Apply for Open Positions')}</a><a class="btn line" href="#/login">${t('Staff sign in')}</a></div>
     <div class="nums"><div><b data-count="${p.companies.length}">${num(p.companies.length)}</b>${t('Companies')}</div><div><b data-count="${jobs.length}">${num(jobs.length)}</b>${t('Open circulars')}</div><div><b data-count="${jobs.reduce((a, j) => a + (j.vacancy || 0), 0)}">${num(jobs.reduce((a, j) => a + (j.vacancy || 0), 0))}</b>${t('Vacancies')}</div></div></div>
    <div class="scene" aria-hidden="true"><div class="stage">
      <div class="layer" style="--w:62%;--x:0%;--y:-3%;--z:-50px"><div class="glass"><div class="t">${t('Attendance')}<span class="tag">${t('This week')}</span></div><div class="cols7">${[0.8, 0.94, 0.88, 1, 0.9, 0.14, 0.82].map((v, i) => h`<i class="${i === 5 ? 'off' : ''}" style="--h:${v}"></i>`)}</div></div></div>
      <div class="layer" style="--w:64%;--x:36%;--y:21%;--z:20px;--d:.12s"><div class="glass"><div class="t">${t('Payslip')}<span class="tag">${t('Locked')}</span></div>${[[t('Basic'), 40000], [t('Allowances'), 8000]].map(([k, v]) => h`<div class="ln"><span>${k}</span><span>${money(v)}</span></div>`)}<div class="ln sum"><span>${t('Net pay')}</span><span>${money(48000)}</span></div></div></div>
      <div class="layer" style="--w:62%;--x:0%;--y:64%;--z:90px;--d:.24s"><div class="glass"><div class="t">${t('Written exam')}<span class="tag">${t('Blind marking')}</span></div><div class="big">${S.lang === 'bn' && S.digits !== 'en' ? '৪২:১৮' : '42:18'}</div><div class="ln" style="margin-top:8px"><span>${t('Roll')}</span><span class="code">TN-EXAM-0007</span></div></div></div></div><span class="cap">${t('Sample data')}</span></div></div></section>
   <section class="band" id="sec-portals"><div class="sec-head"><h2>${t('Choose Your Entry Point')}</h2><div class="row">${link(t('External examiner'), 'examiner')}${link(t('Appointment letter and joining'), 'joining')}</div></div>
    <div class="portal-grid">${cards.map(([v, i, a, b, c]) => h`<a class="portal-card tilt reveal" data-tilt="8" href="#/${v}"><span class="ic">${icon(i)}</span><h3>${a}</h3><p>${b}</p><span class="go">${c}</span></a>`)}</div></section>
   <section class="tint" id="sec-capabilities"><div class="band"><div class="sec-head"><h2>${t('What the portal does')}</h2></div><div class="cap-list">${caps.map(([a, b]) => h`<div class="reveal"><h3>${a}</h3><p>${b}</p></div>`)}</div></div></section>
   <section class="band" id="sec-governance"><div class="sec-head"><h2>${t('Clear reporting lines')}</h2>${link(t('See the organization'), 'org')}</div>
    <p>${t('Every True North company connects to Central Admin & HR. People are hired and evaluated centrally and can move between companies with their full record.')}</p>
    <div class="grid" style="margin-top:20px">${p.companies.map((c) => h`<div class="card"><h2 class="h3">${c.name}</h2><span class="mut">${t(c.category || '')}</span></div>`)}</div></section>`);
}

// ---------- careers ----------
let mineByJob = {};
const salary = (j) => (j.salary_min ? `${money(j.salary_min)} – ${money(j.salary_max || j.salary_min)}` : t('Negotiable'));
const lines = (s) => String(s || '').split(/\n|;/).map((x) => x.trim()).filter(Boolean);
export async function vJobs(el, r) {
  const [jobs, mine] = await Promise.all([api('/api/jobs'), S.me ? api('/api/my/applications').catch(() => []) : []]);
  mineByJob = Object.fromEntries(mine.map((a) => [a.job_id, a]));
  if (r.arg === 'apply') return applyForm(el, jobs.find((j) => j.id === +r.sub));
  const cur = jobs.find((j) => j.id === +r.sub), first = cur || jobs[0], sel = (n, l, o) => h`<select data-change="jobs.filter" name="${n}" aria-label="${l}"><option value="">${l}</option>${o.map((x) => h`<option value="${x}">${t(x)}</option>`)}</select>`;
  el._jobs = jobs;
  paint(el, h`<div class="stack"><div class="head"><div><h1>${t('Open circulars')}</h1><p class="mut">${t('Apply once, then follow every step with your Application Code.')}</p></div><div class="row">${link(t('My status'), S.me?.role === 'Candidate' ? 'mine' : 'guest')}${link(t('Exam hall'), 'examportal')}</div></div>
   ${r.sub && !cur ? note(t('This circular is closed or no longer available.'), 'warn') : ''}
   <div class="toolbar"><input type="search" name="q" data-input="jobs.filter" placeholder="${t('Search post, company or department')}" aria-label="${t('Search post, company or department')}">${sel('department', t('All departments'), uniq(jobs, (j) => j.department))}${sel('location', t('All locations'), uniq(jobs, (j) => j.location))}${sel('type', t('All types'), uniq(jobs, (j) => j.type))}</div>
   <div class="jobs-lay"><div class="job-list" data-jobs>${jobList(jobs, first?.id)}</div><div data-detail>${first ? jobDetail(first) : ''}</div></div></div>`);
  if (cur) el.addEventListener('mounted', () => { if (innerWidth < 860) $('[data-detail]', el).scrollIntoView(); });
}
const jobList = (jobs, id) => (jobs.length ? h`${jobs.map((j) => h`<button type="button" class="job-card tilt" data-tilt="5" data-act="jobs.open" data-id="${j.id}" aria-current="${String(j.id === id)}"><span class="mut">${j.company}</span><h2 class="h3">${j.title}</h2><span class="mut">${[t(j.department), t(j.location), t(j.type)].filter(Boolean).join(' · ')}</span>
   ${mineByJob[j.id] ? h`<div style="margin-top:6px">${pill(t('Applied') + ' · ' + mineByJob[j.id].app_id, 'ok')}</div>` : ''}</button>`)}` : empty(t('No open roles match'), t('Try another word or clear the filters. New circulars appear here first.'), '', 'job'));
function jobDetail(j) {
  const a = mineByJob[j.id], duties = lines(j.description), reqs = lines(j.requirements);
  return h`<article class="card job-detail"><span class="mut">${j.company}</span><h2 style="margin:4px 0">${j.title}</h2>
   <dl>${[[t('Pay per month'), salary(j)], [t('Department'), t(j.department)], [t('Location'), t(j.location)], [t('Type'), t(j.type)], [t('Vacancies'), num(j.vacancy)], [t('Apply by'), j.deadline ? day(j.deadline) : t('Open')]].map(([k, v]) => h`<div><dt>${k}</dt><dd>${v}</dd></div>`)}</dl>
   ${duties.length > 0 && h`<h3 class="h4">${t('Role summary and duties')}</h3>${duties.length > 1 ? h`<ul>${duties.map((x) => h`<li>${x}</li>`)}</ul>` : h`<p>${duties[0]}</p>`}`}${reqs.length > 0 && h`<h3 class="h4" style="margin-top:14px">${t('Requirements')}</h3><ul>${reqs.map((x) => h`<li>${x}</li>`)}</ul>`}
   <div style="margin-top:18px">${a ? h`<div class="locked"><b>${t('You applied for this post')}</b><p>${code(a.app_id)} · ${t(a.status)}. ${t('The CV sent with it is locked, to keep the selection fair.')}</p></div><div class="row" style="margin-top:12px">${link(t('See my status'), 'mine')}</div>`
    : h`<div class="row"><a class="btn main" href="#/jobs/${j.id}/apply">${t('Apply now')}</a>${btn(t('Copy link'), 'jobs.share', { id: j.id })}</div>`}</div></article>`;
}
on({
  'jobs.open': (b) => { const box = b.closest('.jobs-lay'), j = box.closest('#app>div')._jobs.find((x) => x.id === +b.dataset.id); box.querySelectorAll('.job-card').forEach((x) => x.setAttribute('aria-current', x === b)); const d = paint($('[data-detail]', box), jobDetail(j)); history.replaceState(null, '', '#/jobs/' + j.id); if (innerWidth < 860) d.scrollIntoView(); },
  'jobs.filter': (b) => { const app = b.closest('#app>div'), f = Object.fromEntries([...b.closest('.toolbar').querySelectorAll('[name]')].map((x) => [x.name, x.value.toLowerCase()])); const hit = app._jobs.filter((j) => `${j.title} ${j.company} ${j.department}`.toLowerCase().includes(f.q) && ['department', 'location', 'type'].every((k) => !f[k] || String(j[k]).toLowerCase() === f[k])); paint($('[data-jobs]', app), jobList(hit, hit[0]?.id)); paint($('[data-detail]', app), hit[0] ? jobDetail(hit[0]) : ''); },
  'jobs.share': async (b) => { const url = `${location.origin}/job/${b.dataset.id}`; try { if (navigator.share && matchMedia('(pointer:coarse)').matches) await navigator.share({ url }); else { await navigator.clipboard.writeText(url); toast(t('Link copied')); } } catch (e) { if (e.name !== 'AbortError') toast(url); } },
});

// ---------- CV form (apply + Master CV) ----------
const cvLabel = (k) => ({ name: t('Full name'), phone: t('Mobile number'), email: t('Email address'), address: t('Present address'), father_name: t('Father’s name'), mother_name: t('Mother’s name'), photo: t('Passport photo'), education: t('Highest degree and institution'), cgpa: t('Result or CGPA'), passing_year: t('Passing year'), experience: t('Work experience'), current_company: t('Current or last employer'), designation: t('Designation'), training: t('Training and certificates'), skills: t('Key skills'), linkedin: t('LinkedIn link'), portfolio: t('Portfolio or profile link'), expected_salary: t('Expected salary (BDT a month)'), joining: t('When can you join?'), career_objective: t('Career objective'), signature: t('Type your full name as signature') }[k] || k);
const cvField = (k, v, req) => (k === 'photo' ? h`<div class="f wide"><span class="lab">${t('Passport photo')}</span><div class="row"><span data-photo>${v ? h`<img class="avatar" src="${v}" alt="">` : h`<span class="avatar">${icon('user')}</span>`}</span><input type="hidden" name="photo" value="${v || ''}"><input type="file" accept="image/png,image/jpeg,image/webp" data-change="cv.photo" aria-label="${t('Passport photo')}"></div><small>${t('JPG or PNG. It is resized on your device before sending.')}</small></div>`
  : field({ name: k, label: cvLabel(k), value: v, required: req, type: ['experience', 'training', 'career_objective'].includes(k) ? 'textarea' : k === 'email' ? 'email' : k === 'phone' ? 'tel' : ['expected_salary', 'passing_year'].includes(k) ? 'number' : 'text', min: k === 'expected_salary' ? 0 : k === 'passing_year' ? 1950 : undefined, max: k === 'passing_year' ? 2100 : undefined, pattern: k === 'phone' ? PHONE : undefined, auto: { name: 'name', phone: 'tel', email: 'email', address: 'street-address' }[k], placeholder: k === 'phone' ? '01XXXXXXXXX' : undefined }));
/** Resize on the phone so the upload is small and carries no location data. */
on({ 'cv.photo': async (i) => { const f = i.files[0]; if (!f) return; try { const b = await createImageBitmap(f), k = Math.min(1, 420 / Math.max(b.width, b.height)), c = document.createElement('canvas'); c.width = b.width * k; c.height = b.height * k; c.getContext('2d').drawImage(b, 0, 0, c.width, c.height); const url = c.toDataURL('image/jpeg', 0.86), box = i.closest('.f'); $('input[type=hidden]', box).value = url; paint($('[data-photo]', box), h`<img class="avatar" src="${url}" alt="">`); } catch { toast(t('This file is not a picture we can read. Use JPG or PNG.'), { bad: true }); } } });

async function applyForm(el, j) {
  if (!j) return paint(el, h`${note(t('This circular is closed or no longer available.'), 'warn')}<p style="margin-top:14px">${link(t('See open roles'), 'jobs')}</p>`);
  if (!S.me) { sessionStorage.setItem('tnhr_next', `jobs/${j.id}/apply`); return paint(el, h`<div class="auth-wrap"><div class="card stack"><h1>${t('Apply for {job}', { job: j.title })}</h1><p>${t('Create a free candidate account first, or sign in. Your CV is saved for the next post too.')}</p><div class="row">${link(t('Create account'), 'login/register', 'btn main')}${link(t('Sign in'), 'login')}</div></div></div>`); }
  if (mineByJob[j.id]) return paint(el, h`<div class="stack">${jobDetail(j)}</div>`);
  const { master_cv: cv, sections } = await api('/api/my/master-cv'), v = { name: S.me.name, email: S.me.email, phone: S.me.profile.phone, ...cv }, must = ['name', 'phone', 'education', 'signature'];
  paint(el, h`<div class="stack"><div class="head"><div><h1>${t('Apply for {job}', { job: j.title })}</h1><p class="mut">${j.company}. ${t('Fields with * are needed. The rest makes your profile stronger.')}</p></div>${link(t('Back to the circular'), 'jobs/' + j.id)}</div>
   <form data-form="apply" data-id="${j.id}" data-title="${j.title}" novalidate class="stack"><div class="form-msg"></div>${sections.map((s) => h`<section class="card"><h2 class="h3">${t(s.title)}</h2><div class="fields">${s.fields.map((k) => cvField(k, v[k], must.includes(k)))}</div></section>`)}
   ${field({ name: 'keep', type: 'checkbox', value: true, label: t('Save this as my Master CV for future posts') })}<div class="row"><button class="btn main">${t('Submit application')}</button></div><p class="mut">${t('After you submit, the CV for this post is locked and cannot be edited.')}</p></form></div>`);
}
on({
  apply: async (f, d) => {
    const { keep, ...cv } = d, body = { job_id: +f.dataset.id, cv }; let r;
    try { r = await post('/api/apply', body); } catch (e) { if (!e.data?.duplicate || !(await ask(t('Possible duplicate'), t('An application with the same mobile or email already exists for this post. Send yours anyway? HR will see both.')))) throw e; r = await post('/api/apply', { ...body, confirm_duplicate: true }); }
    if (keep) await put('/api/my/master-cv', { master_cv: cv }).catch(() => {});
    paint($('#app>div'), h`<div class="auth-wrap"><div class="card stack">${raw(art('sent'))}<h1>${t('Application received')}</h1><p>${t('Keep this Application Code. You need it with your mobile number to check your status without a password.')}</p><div class="secret">${r.app_id}</div>${strength(r.profile_strength)}<div class="row">${link(t('See my status'), 'mine', 'btn main')}${link(t('More circulars'), 'jobs')}</div></div></div>`); scrollTo(0, 0);
  },
});
const strength = (s) => s && h`<section><div class="row between"><b>${t('Profile Strength')}</b><b class="num">${num(s.score)}/${num(100)}</b></div><div class="meter" role="img" aria-label="${s.score}/100"><i style="width:${s.score}%"></i></div>
  <details><summary>${t('How is this counted?')}</summary>${Object.entries(s.categories).map(([k, v]) => h`<div class="item"><div>${t(k)}</div><span class="num">${num(v.score, 1)}/${num(v.max)}</span></div>`)}</details>
  ${s.boosts.length > 0 && h`<p class="mut">${t('To improve')}: ${s.boosts.slice(0, 3).map((b) => `${tx(b.prompt)} (+${num(b.points, 1)})`).join(' · ')}</p>`}<p class="mut">${t('This is guidance only. It never blocks an application.')}</p></section>`;

// ---------- applications: shared by signed-in candidates and guests ----------
const admits = (cards, act, id) => h`<div class="grid">${cards.map((c) => h`<div class="admit"><div class="row between"><b>${t(c.stage + ' admit card')}</b>${pill(c.unlocked ? t('Ready') : t('Locked'), c.unlocked ? 'ok' : '')}</div><p class="mut">${c.unlocked ? h`${code(c.card_id)}<br>${c.exam_at ? when(c.exam_at) : t('Date will be announced')} · ${tx(c.venue)}` : c.stage === 'MCQ' ? t('Opens when you reach the Exam stage') : t('Opens after you submit the MCQ paper')}</p>${c.unlocked && btn(t('Open and print'), act, { id, v: c.stage.toLowerCase(), cls: 'main' })}</div>`)}</div>`;
const appCard = (a, extra) => h`<article class="card"><div class="row between"><div><h2 class="h3">${a.job_title}</h2><span class="mut">${a.company} · ${code(a.app_id)} · ${t('Applied on')} ${day(a.created)}${a.roll && h` · ${t('Roll')} ${code(a.roll)}`}</span></div>${pill(a.status)}</div>${a.status === 'Rejected' ? h`<p style="margin-top:10px">${t('This application was not selected. You can still apply for other posts.')}</p>` : pipe(a.status)}${extra}</article>`;
export async function vMine(el) {
  const [apps, cards, s] = await Promise.all([api('/api/my/applications'), api('/api/my/admit-cards'), api('/api/my/master-cv')]), by = Object.fromEntries(cards.map((c) => [c.app_id, c.admit_cards]));
  paint(el, h`<div class="stack"><div class="head"><h1>${t('My applications')}</h1><div class="row">${link(t('Edit Master CV'), 'profile')}${link(t('Exam hall'), 'examportal')}</div></div>
   ${apps.length ? apps.map((a) => appCard(a, h`${a.status !== 'Rejected' && admits(by[a.app_id] || [], 'mine.admit', a.app_id)}${['Offer', 'Hired'].includes(a.status) && h`<p style="margin:14px 0 0">${link(t('Open offer and joining'), 'joining', 'btn main')}</p>`}`)) : empty(t('No applications yet'), t('Choose a circular and send your first application.'), link(t('See open roles'), 'jobs', 'btn main'), 'sent')}
   <div class="card">${strength(s.profile_strength)}</div></div>`);
}
on({ 'mine.admit': (b) => openDoc(`/api/my/admit-cards/${b.dataset.id}/${b.dataset.v}`) });

const masterForm = (cv, sections, act) => h`<form data-form="${act}" novalidate class="stack"><div class="form-msg"></div>${sections.map((s, i) => h`<details class="card" ${i < 2 ? raw('open') : ''}><summary>${t(s.title)} ${pill(t('{n} points', { n: num(s.points) }))}</summary><div class="fields">${s.fields.map((k) => cvField(k, cv[k]))}</div></details>`)}<div class="row"><button class="btn main">${t('Save Master CV')}</button></div><p class="mut">${t('Changes apply to future posts. CVs you already submitted stay locked.')}</p></form>`;
export async function vProfile(el) {
  const m = await api('/api/my/master-cv');
  paint(el, h`<div class="stack"><h1>${t('My profile')}</h1><div class="card">${form('prof.save', [{ name: 'name', label: t('Full name'), value: S.me.name, required: true }, { name: 'phone', type: 'tel', label: t('Mobile number'), value: S.me.profile.phone, pattern: PHONE }], t('Save'), { more: link(t('Change password'), 'password') })}<p class="mut" style="margin-top:10px">${t('Sign-in email')}: ${S.me.email}</p></div>
   ${S.me.role === 'Candidate' ? h`<h2>${t('Master CV')}</h2><div class="card">${strength(m.profile_strength)}</div>${masterForm({ name: S.me.name, email: S.me.email, ...m.master_cv }, m.sections, 'prof.cv')}` : h`<p>${link(t('Attendance, leave and payslips'), 'staff/self')} ${link(t('Security and sign-in'), 'staff/security')}</p>`}</div>`);
}
on({
  'prof.save': async (f, d) => { await put('/api/auth/profile', { name: d.name, profile: { phone: d.phone } }); S.me = await api('/api/auth/me'); toast(t('Saved')); refresh(); },
  'prof.cv': async (f, d) => { await put('/api/my/master-cv', { master_cv: d }); toast(t('Master CV saved')); refresh(); },
});

// ---------- guest dashboard: Application Code + mobile, kept only for this tab ----------
let guest = null, gtab = 'apps';
const gTok = () => sessionStorage.getItem('tnhr_guest') || '';
export const codeFields = () => [{ name: 'code', label: t('Application Code'), required: true, placeholder: 'TN-2026-0001' }, { name: 'mobile', type: 'tel', label: t('Mobile number'), required: true, pattern: PHONE, placeholder: '01XXXXXXXXX', hint: t('The number you gave in your application') }];
export async function vGuest(el, r) {
  if (r.sub) gtab = r.sub; guest = null;
  if (gTok()) { try { guest = await api('/api/guest/dashboard', { token: gTok() }); } catch (e) { if (!e.status) throw e; sessionStorage.removeItem('tnhr_guest'); } }
  if (!guest) return paint(el, h`<div class="auth-wrap"><div class="card stack"><h1>${t('Guest dashboard')}</h1><p class="mut">${t('Follow your application without a password.')}</p>${form('guest.in', codeFields(), t('Open dashboard'))}</div><p class="mut" style="text-align:center">${t('Have an account?')} <a href="#/login">${t('Sign in')}</a></p></div>`);
  const d = guest, p = d.profile_header, T = d.tabs;
  paint(el, h`<div class="stack"><div class="card row between"><div class="row">${p.photo ? h`<img class="avatar" src="${p.photo}" alt="">` : h`<span class="avatar">${p.name.split(' ').map((x) => x[0]).slice(0, 2).join('')}</span>`}<div><h1>${p.name}</h1><span class="mut">${d.app_id} · ${p.login_email}</span></div></div><div class="row">${btn(t('Refresh Status'), 'guest.re', { cls: 'main' })}${btn(t('Sign out'), 'guest.out')}</div></div>
   ${tabs('guest.tab', [['apps', `${t('My applications')} (${num(T.applications.count)})`], ['jobs', `${t('Open circulars')} (${num(T.circulars.count)})`], ['cv', t('Master CV')], ['notices', t('Notices')]], gtab)}
   ${gtab === 'apps' ? h`${T.applications.items.map((a) => appCard(a, a.app_id === d.app_id && a.status !== 'Rejected' && admits(d.admit_cards, 'guest.admit')))}<div class="card">${strength(d.profile_strength)}</div>`
    : gtab === 'jobs' ? h`<div class="grid">${T.circulars.items.map((j) => h`<div class="card stack"><div><h2 class="h3">${j.title}</h2><span class="mut">${j.company} · ${t(j.location)}</span></div><span>${t('Apply by')} ${j.deadline ? day(j.deadline) : t('Open')}</span>${link(t('Read and apply'), 'jobs/' + j.id)}</div>`)}</div>`
    : gtab === 'cv' ? masterForm(T.master_cv.cv, T.master_cv.sections, 'guest.cv') : noticeList(d.notices)}</div>`);
}
on({
  'guest.in': async (f, d) => { const r = await post('/api/guest/login', d, { token: '' }); sessionStorage.setItem('tnhr_guest', r.token); gtab = 'apps'; refresh(); },
  'guest.re': async () => { await refresh(); toast(t('Status is up to date')); }, 'guest.out': async () => { await post('/api/auth/logout', {}, { token: gTok() }).catch(() => {}); sessionStorage.removeItem('tnhr_guest'); refresh(); },
  'guest.tab': (b) => { gtab = b.dataset.v; history.replaceState(null, '', '#/guest'); S.route.sub = ''; refresh(); },
  'guest.admit': (b) => openDoc('/api/guest/admit-card-print', { method: 'POST', body: { code: guest.app_id, stage: b.dataset.v }, token: gTok() }),
  'guest.cv': async (f, d) => { await post('/api/guest/master-cv/save', { code: guest.app_id, master_cv: d }, { token: gTok() }); toast(t('Master CV saved')); refresh(); },
});

// ---------- check-in, written test and selection status ----------
export function vCheckin(el) {
  paint(el, h`<div class="auth-wrap"><div class="card stack"><h1>${t('Written test and status')}</h1><p class="mut">${t('Check in for a written test, or see where your selection stands.')}</p>${form('chk.see', codeFields(), t('Show my status'), { more: h`<button class="btn ghost" name="do" value="checkin">${t('Check in for the test')}</button>` })}</div><div data-out></div></div>`);
}
on({
  'chk.see': async (f, d, ev) => {
    const out = $('[data-out]', f.closest('.auth-wrap')), o = { token: '' };
    if (ev.submitter?.value === 'checkin') {
      if (!(await ask(t('Check in now?'), t('Check-in is final and cannot be undone.'), { yes: t('Check in') }))) return;
      const r = await post('/api/exam/checkin', d, o);
      return paint(out, h`<div class="card stack">${note(r.already_checked_in ? t('You were already checked in at {time}', { time: when(r.checked_at) }) : t('Checked in at {time}', { time: when(r.checked_at) }), 'ok')}${link(t('Go to the exam hall'), 'examportal', 'btn main')}</div>`);
    }
    const [w, p] = [await post('/api/guest/written-status', d, o), await post('/api/guest/written-portal', d, o)], s = p.selection;
    paint(out, h`<div class="card stack"><div class="row between"><h2 class="h3">${t('Selection')}</h2>${pill(s.result)}</div>${s.next_stage && h`<p>${t('Next stage')}: <b>${t(s.next_stage)}</b></p>`}<p>${t('Written test')}: <b>${p.written_portal_unlocked ? t('Open: you qualified in the MCQ part') : t('Opens for candidates who qualify in the MCQ part')}</b></p>
     ${w.results.map((x) => h`<div class="item"><div><b>${x.exam}</b><div class="mut">${tx(x.status)}${x.selection_only ? '' : ` · MCQ ${num(x.mcq_score, 1)}/${num(x.mcq_total, 1)} · ${t('Written')} ${num(x.written_marks, 1)}`}</div></div></div>`)}
     ${!w.results.length && h`<p class="mut">${t('No exam attempt is recorded yet.')}</p>`}${s.selection_only && h`<p class="mut">${t('Marks are confidential. Only the selection status is shown.')}</p>`}</div>`);
  },
});

// ---------- notices and organization ----------
export const noticeList = (n) => (n.length ? h`<div class="stack">${n.map((x) => h`<article class="card"><div class="row between"><h2 class="h3">${x.title}</h2><span class="mut">${day(x.created)}</span></div><p style="white-space:pre-line;margin:6px 0 0">${x.body}</p></article>`)}</div>` : empty(t('No notices yet'), t('New announcements will appear here.'), '', 'notice'));
export async function vNotices(el) { paint(el, h`<div class="stack"><h1>${t('Notices')}</h1>${noticeList(await api('/api/notices'))}</div>`); }

let zoom = 1, flat = false;
export async function vOrg(el) {
  const o = await api('/api/org-structure'), node = (n, d, l) => h`<div class="node"><b>${n}</b>${d && h`<div class="mut">${d}</div>`}<div style="margin-top:8px">${l.map((x) => pill(x))}</div></div>`;
  paint(el, h`<div class="stack"><div class="head"><div><h1>${t('Organization')}</h1><p class="mut">${t('Chairman units report strategy to the Chairman. Attendance, hiring and evaluation run through Central Admin & HR.')}</p></div><div class="row">${btn('−', 'org.zoom', { v: -0.15, aria: t('Zoom out') })}${btn('+', 'org.zoom', { v: 0.15, aria: t('Zoom in') })}${btn(t('Flat or 3D'), 'org.flat')}</div></div>
   <div class="card orgtree"><div class="plane" style="--zoom:${zoom};--tilt:${flat ? 0 : 14}deg"><div class="root">${t(o.root)}</div><div class="lvl">${o.groups.map((g) => node(t(g.name), '', g.units.map((u) => t(u))))}</div><h2 class="h3">${t('Companies')}</h2><div class="lvl">${o.companies.map((c) => node(c.name, t(c.category || ''), c.departments.map((x) => t(x))))}</div></div></div></div>`);
}
on({ 'org.zoom': (b) => { zoom = Math.min(1.6, Math.max(0.5, zoom + +b.dataset.v)); $('.plane').style.setProperty('--zoom', zoom); }, 'org.flat': () => { flat = !flat; $('.plane').style.setProperty('--tilt', flat ? '0deg' : '14deg'); } });

/** An address that leads nowhere says so, instead of quietly showing the home page. */
export async function vMissing(el) {
  paint(el, h`<div class="empty lost">${raw(art('sign'))}<h1>${t('Page not found')}</h1><p>${t('The link may be old or mistyped. Nothing was lost.')}</p><div class="row" style="justify-content:center">${link(t('Go to the home page'), 'home', 'btn main')}${link(t('See open circulars'), 'jobs')}</div></div>`);
}
