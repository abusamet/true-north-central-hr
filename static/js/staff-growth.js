// Goals, feedback, recognition, pulse surveys, skills and internal jobs, policies, checklists.
import { S, h, paint, t, tx, api, post, del, on, refresh, btn, pill, note, empty, kv, formDialog, ask, toast, dialog, table, tabs, num, day, when, isHR, pick, isoDay } from './core.js?v=__ASSET_VERSION__';
import { title } from './staff.js?v=__ASSET_VERSION__';

const G = '/api/staff/growth/', head = () => isHR() || S.me.role === 'Dept Head';
const five = (labels) => [5, 4, 3, 2, 1].map((n) => [n, labels[5 - n]]);
const AGREE = () => five([t('5 – Strongly agree'), t('4 – Agree'), t('3 – Not sure'), t('2 – Disagree'), t('1 – Strongly disagree')]);
const people = async (skip) => (await api(G + 'people')).filter((p) => p.name !== skip).map((p) => [p.id, `${p.name}${p.designation ? ' · ' + p.designation : ''}`]);

// ---------- goals and feedback ----------
let tab = 'goals', goals = [], pulses = [];
const bar = (g) => { const p = Math.min(100, Math.round((g.current / g.target) * 100)); return h`<div class="meter" role="img" aria-label="${num(p)}%"><i style="width:${p}%"></i></div>`; };
export async function vGrowth(el) {
  const top = title(t('Goals and feedback'), t('Set goals, thank a colleague, and answer short surveys.')), tb = tabs('gr.tab', [['goals', t('Goals')], ['kudos', t('Recognition')], ['feedback', t('Feedback')], ['pulse', t('Pulse survey')]], tab); let body;
  if (tab === 'goals') {
    goals = await api(G + 'goals');
    body = h`<div>${btn(t('Add a goal'), 'gr.goal', { cls: 'gold' })}</div>${goals.length ? h`<div class="grid">${goals.map((g) => h`<article class="card stack"><div class="row between"><h2 class="h3">${g.title}</h2>${pill(g.status)}</div><span class="mut">${g.name}${g.due && ` · ${t('Due')} ${day(g.due)}`}</span>${bar(g)}<div class="num">${t('{a} of {b}', { a: num(g.current, 1), b: num(g.target, 1) })} ${g.unit}</div>${g.note && h`<p>${g.note}</p>`}<div class="row">${btn(t('Update progress'), 'gr.up', { id: g.id })}${btn(t('Delete'), 'gr.gdel', { id: g.id })}</div></article>`)}</div>` : empty(t('No goals yet'), t('Add one clear goal with a number you can measure.'), '', 'goal')}`;
  } else if (tab === 'kudos') {
    const k = await api(G + 'kudos');
    body = h`<div>${btn(t('Thank a colleague'), 'gr.kudos', { cls: 'gold' })}</div>${k.length ? h`<section class="card">${k.map((x) => h`<div class="item"><div><b>${t('{a} thanked {b}', { a: x.from_name, b: x.to_name })}</b><p style="margin:4px 0">${x.message}</p><div class="mut">${day(x.created)}</div></div>${x.can_delete && btn(t('Delete'), 'gr.kdel', { id: x.id, cls: 'ghost small' })}</div>`)}</section>` : empty(t('No thank-you notes yet'), t('Everyone in the company can read what you write here.'), '', 'sent')}`;
  } else if (tab === 'feedback') {
    const f = await api(G + 'feedback');
    body = h`${isHR() && h`<div>${btn(t('Ask for feedback'), 'gr.ask', { cls: 'gold' })}</div>`}
     <section class="card"><h2 class="h3">${t('Waiting for you')}</h2>${f.to_give.length ? f.to_give.map((x) => h`<div class="item"><div><b>${x.name}</b>${x.due && h`<div class="mut">${t('Due')} ${day(x.due)}</div>`}</div>${btn(t('Write feedback'), 'gr.give', { id: x.id, v: x.name, cls: 'gold small' })}</div>`) : h`<p class="mut">${t('Nobody has asked for your feedback.')}</p>`}</section>
     <section class="card"><h2 class="h3">${t('Feedback about me')}</h2>${f.mine.length ? f.mine.map((x) => h`<div class="item"><div>${kv([[t('Rating'), t('{a} of {b}', { a: num(x.rating), b: num(5) })], [t('What goes well'), x.strengths], x.improve && [t('What could be better'), x.improve]])}</div></div>`) : h`<p class="mut">${t('You can read it, without names, after {n} colleagues have answered. So far: {a}.', { n: num(f.minimum), a: num(f.mine_count) })}</p>`}</section>
     ${f.all && h`<h2 class="h3">${t('All requests')}</h2>${table([{ h: t('About'), v: (x) => h`<b>${x.name}</b>` }, { h: t('Colleague'), v: (x) => x.reviewer }, { h: t('Status'), v: (x) => pill(x.status) }, { h: t('Rating'), n: 1, v: (x) => num(x.rating) }, { h: t('Answer'), v: (x) => h`${x.strengths || '—'}${x.improve && h`<div class="mut">${x.improve}</div>`}` }], f.all)}`}`;
  } else {
    pulses = await api(G + 'pulse');
    body = h`${isHR() && h`<div>${btn(t('New question'), 'gr.pnew', { cls: 'gold' })}</div>`}${note(t('Answers are stored without your name. Results appear only after the survey is closed and at least {n} people have answered.', { n: num(5) }))}
     ${pulses.length ? pulses.map((s) => h`<section class="card stack"><div class="row between"><h2 class="h3">${s.question}</h2>${pill(s.status)}</div><span class="mut">${t('{n} answers', { n: num(s.answers) })}</span>
       ${s.spread && h`<div><b class="num" style="font-size:26px">${num(s.average, 2)}</b> <span class="mut">${t('average out of 5')}</span></div><div class="stack" style="gap:6px">${AGREE().map(([k, l]) => h`<div class="row between"><span>${l}</span><b class="num">${num(s.spread[k - 1])}</b></div>`)}</div>`}
       ${s.comments?.length > 0 && h`<details><summary>${t('Comments')}</summary>${s.comments.map((x) => h`<div class="item">${x}</div>`)}</details>`}
       ${s.status === 'Closed' && !s.spread && h`<p class="mut">${t('Too few people answered, so the result stays hidden.')}</p>`}
       <div class="row">${s.status === 'Open' && (s.answered ? pill('Answered', 'ok') : btn(t('Answer'), 'gr.vote', { id: s.id, cls: 'gold' }))}${isHR() && s.status === 'Open' && btn(t('Close survey'), 'gr.pclose', { id: s.id })}</div></section>`) : empty(t('No survey is open'), t('Surveys show results only after enough people have answered.'), '', 'policy')}`;
  }
  paint(el, h`${top}${tb}${body}`);
}
const dlg = async (o, msg) => { if (await formDialog(o)) { toast(msg || t('Saved')); refresh(); } };
on({
  'gr.tab': (b) => { tab = b.dataset.v; refresh(); },
  'gr.goal': async () => dlg({ title: t('Add a goal'), list: [{ name: 'title', label: t('Goal'), required: true, wide: true, maxlength: 200 }, head() && { name: 'employee_id', type: 'select', label: t('Employee'), options: [['', t('Myself')], ...pick(await api('/api/staff/employees'))] }, { name: 'target', type: 'number', min: 0.01, step: 'any', label: t('Target number'), value: 100, required: true }, { name: 'unit', label: t('Unit'), value: '%' }, { name: 'due', type: 'date', label: t('Due date'), min: isoDay() }], save: (d) => post(G + 'goals', { ...d, employee_id: +d.employee_id || undefined }) }, t('Goal added')),
  'gr.up': (b) => { const g = goals.find((x) => x.id === +b.dataset.id); return dlg({ title: g.title, list: [{ name: 'current', type: 'number', min: 0, step: 'any', label: t('Progress so far ({u})', { u: g.unit }), value: g.current, required: true }, { name: 'note', type: 'textarea', label: t('Note'), value: g.note || '' }], save: (d) => post(G + 'goals/' + g.id, d) }); },
  'gr.gdel': async (b) => { if (await ask(t('Delete this goal?'), '', { danger: true, yes: t('Delete') })) { await del(G + 'goals/' + b.dataset.id); refresh(); } },
  'gr.kudos': async () => dlg({ title: t('Thank a colleague'), intro: t('Everyone in the company can read what you write here.'), submit: t('Send'), list: [{ name: 'to_id', type: 'select', label: t('Colleague'), options: [['', t('Choose')], ...await people(S.me.name)], required: true }, { name: 'message', type: 'textarea', label: t('Message'), required: true, maxlength: 400 }], save: (d) => post(G + 'kudos', d) }, t('Sent')),
  'gr.kdel': async (b) => { await del(G + 'kudos/' + b.dataset.id); refresh(); },
  'gr.ask': async () => { const p = await people(); return dlg({ title: t('Ask for feedback'), intro: t('Choose at least three colleagues. HR sees who wrote what; the person sees the answers without names.'), list: [{ name: 'employee_id', type: 'select', label: t('About'), options: [['', t('Choose')], ...p], required: true }, { name: 'due', type: 'date', label: t('Due date'), min: isoDay() }, { name: 'reviewer_ids', type: 'checks', label: t('Colleagues'), options: p }], save: (d) => post(G + 'feedback', { ...d, reviewer_ids: d.reviewer_ids.map(Number) }) }, t('Requests sent')); },
  'gr.give': (b) => dlg({ title: t('Feedback about {name}', { name: b.dataset.v }), intro: t('HR can see that you wrote this. The person sees it without your name.'), submit: t('Send'), list: [{ name: 'rating', type: 'select', label: t('Works well with others'), options: AGREE() }, { name: 'strengths', type: 'textarea', label: t('What goes well'), required: true }, { name: 'improve', type: 'textarea', label: t('What could be better') }], save: (d) => post(G + 'feedback/' + b.dataset.id, d) }, t('Sent')),
  'gr.pnew': () => dlg({ title: t('New question'), intro: t('Write one statement that people can agree or disagree with.'), submit: t('Open survey'), list: [{ name: 'question', label: t('Statement'), required: true, wide: true, maxlength: 200 }], save: (d) => post(G + 'pulse', d) }),
  'gr.vote': (b) => { const s = pulses.find((x) => x.id === +b.dataset.id); return dlg({ title: s.question, submit: t('Send'), list: [{ name: 'score', type: 'select', label: t('Your answer'), options: AGREE() }, { name: 'comment', type: 'textarea', label: t('Comment'), hint: t('Do not write names. HR can read comments.') }], save: (d) => post(`${G}pulse/${s.id}`, d) }, t('Thank you')); },
  'gr.pclose': async (b) => { if (await ask(t('Close this survey?'), t('Nobody can answer after this.'))) { await post(`${G}pulse/${b.dataset.id}/close`); refresh(); } },
});

// ---------- skills and internal jobs ----------
let sk = null, stab = 'jobs';
const LV = () => [['', t('Not yet')], [1, t('Basic')], [2, t('Good')], [3, t('Expert')]];
export async function vSkills(el) {
  const [s, j] = await Promise.all([api(G + 'skills'), api(G + 'jobs')]); sk = s;
  const level = (n) => Object.fromEntries(LV())[Math.round(n)], tb = tabs('sk.tab', [['jobs', t('Internal jobs')], ['mine', t('My skills')], ...(isHR() ? [['all', t('Skill list')]] : [])], stab); let body;
  if (stab === 'jobs') body = h`${!s.mine.length && note(h`${t('Add your skills to see how well each job fits.')} ${btn(t('My skills'), 'sk.tab', { v: 'mine', cls: 'ghost small' })}`)}${j.jobs.length ? h`<div class="grid">${j.jobs.map((x) => h`<article class="card stack"><div class="row between"><h2 class="h3">${x.title}</h2>${x.match !== null && pill(t('{n}% match', { n: num(x.match) }), x.match >= 60 ? 'ok' : '')}</div><span class="mut">${x.company} · ${t(x.department || '')} · ${t('Deadline')} ${day(x.deadline)}</span>
     ${x.needs.length ? kv([[t('You have'), x.have.join(', ')], [t('To learn'), x.gaps.join(', ')]]) : h`<p class="mut">${t('This circular names no skill from the skill list.')}</p>`}<div>${x.sent ? pill('Sent to HR', 'ok') : btn(t('I am interested'), 'sk.want', { id: x.id, v: x.title, cls: 'gold' })}</div></article>`)}</div>` : empty(t('No open jobs'), t('Open circulars appear here, with a match to your skills.'), '', 'job')}
     ${j.interest?.length > 0 && h`<h2 class="h3">${t('Interested employees')}</h2>${table([{ h: t('Employee'), v: (x) => h`<b>${x.name}</b><div class="mut">${t(x.department || '')}</div>` }, { h: t('Job'), v: (x) => x.title }, { h: t('Note'), v: (x) => x.note || '—' }, { h: t('Sent'), v: (x) => when(x.created) }], j.interest)}`}`;
  else if (stab === 'mine') body = h`<section class="card stack"><div class="row between"><h2 class="h3">${t('My skills')}</h2>${s.skills.length > 0 && btn(t('Edit'), 'sk.mine', { cls: 'gold small' })}</div>${s.mine.length ? s.mine.map((x) => h`<div class="item"><b>${x.skill}</b><span>${level(x.level)}</span></div>`) : h`<p class="mut">${s.skills.length ? t('No skills added yet.') : t('HR has not set up the skill list yet.')}</p>`}</section>`;
  else body = h`<div class="row">${btn(t('Add a skill'), 'sk.add', { cls: 'gold' })}${btn(t('Add common skills'), 'sk.common')}</div>${s.skills.length ? table([{ h: t('Skill'), v: (x) => h`<b>${x.name}</b>${x.aliases && h`<div class="mut">${x.aliases}</div>`}` }, { h: t('People'), n: 1, v: (x) => num(s.coverage.find((c) => c.skill === x.name)?.people || 0) }, { h: '', v: (x) => btn(t('Delete'), 'sk.del', { id: x.id, cls: 'ghost small' }) }], s.skills) : empty(t('The skill list is empty'), t('Jobs and people are matched on the skills in this list.'))}`;
  paint(el, h`${title(t('Skills and internal jobs'), t('See open jobs that fit you and what to learn next.'))}${tb}${body}`);
}
on({
  'sk.tab': (b) => { stab = b.dataset.v; refresh(); },
  'sk.want': (b) => dlg({ title: b.dataset.v, intro: t('HR will see your name and note. This is not a full application.'), submit: t('Send to HR'), list: [{ name: 'note', type: 'textarea', label: t('Note to HR') }], save: (d) => post(G + 'jobs/' + b.dataset.id, d) }, t('Sent')),
  'sk.mine': () => dlg({ title: t('My skills'), cls: 'wide', list: sk.skills.map((x) => ({ name: 's' + x.id, type: 'select', label: x.name, options: LV(), value: sk.mine.find((m) => m.skill === x.name)?.level || '' })), save: (d) => post(G + 'skills/mine', { levels: Object.fromEntries(sk.skills.map((x) => [x.name, d['s' + x.id]])) }) }),
  'sk.add': () => dlg({ title: t('Add a skill'), list: [{ name: 'name', label: t('Skill'), required: true, maxlength: 60 }, { name: 'aliases', label: t('Other spellings'), hint: t('Separate with commas, for example: Excel, MS Excel') }], save: (d) => post(G + 'skills', d) }),
  'sk.common': async () => { const r = await post(G + 'skills/common'); toast(t('{n} skills added', { n: num(r.added) })); refresh(); },
  'sk.del': async (b) => { if (await ask(t('Delete this skill?'), '', { danger: true, yes: t('Delete') })) { await del(G + 'skills/' + b.dataset.id); refresh(); } },
});

// ---------- policies ----------
let pol = [];
export async function vPolicies(el) {
  const d = await api(G + 'policies'); pol = d.policies;
  paint(el, h`${title(t('Policies'), t('Read each policy, then type your name to confirm.'), isHR() && btn(t('Publish a policy'), 'po.new', { cls: 'gold' }))}
   ${pol.length ? pol.map((p) => h`<section class="card"><div class="row between"><div><h2 class="h3">${p.title}</h2><span class="mut">${day(p.created)}${isHR() && ` · ${t('{a} of {b} confirmed', { a: num(p.acks), b: num(d.staff) })}`}</span></div><div class="row">${p.my_ack ? pill('Confirmed', 'ok') : pill('To read', 'warn')}${btn(t('Open'), 'po.open', { id: p.id })}${isHR() && h`${btn(t('Who confirmed'), 'po.who', { id: p.id })}${btn(t('Withdraw'), 'po.del', { id: p.id })}`}</div></div></section>`) : empty(t('No policies yet'), isHR() ? t('Publish one, then see who has read and confirmed it.') : t('Policies you need to read appear here.'), '', 'policy')}`);
}
on({
  'po.new': () => dlg({ title: t('Publish a policy'), cls: 'wide', submit: t('Publish'), intro: t('The text cannot be edited later. To change it, withdraw it and publish a new one.'), list: [{ name: 'title', label: t('Title'), required: true, wide: true, maxlength: 160 }, { name: 'body', type: 'textarea', label: t('Policy text'), required: true, rows: 12 }], save: (d) => post(G + 'policies', d) }),
  'po.open': async (b) => { const p = pol.find((x) => x.id === +b.dataset.id);
    const go = await dialog({ title: p.title, cls: 'wide', body: h`<div class="d-body stack"><p style="white-space:pre-line">${p.body}</p><p class="mut small" style="overflow-wrap:anywhere">${t('Document code')}: ${p.sha256}</p>${p.my_ack && note(t('You confirmed this on {d}.', { d: when(p.my_ack) }), 'ok')}</div>`, foot: h`<div class="d-foot"><button type="button" class="btn ghost" data-x>${t('Close')}</button>${!p.my_ack && h`<button type="button" class="btn gold" data-close="1">${t('I have read this')}</button>`}</div>` });
    if (go === '1') await dlg({ title: t('Confirm that you have read it'), intro: t('Your name, the time and the document code are recorded. This is a company record, not a certified digital signature.'), submit: t('Confirm'), list: [{ name: 'name', label: t('Type your full name'), required: true, wide: true }], save: (d) => post(G + 'policies/' + p.id, d) }, t('Confirmed')); },
  'po.who': async (b) => { const r = await api(`${G}policies/${b.dataset.id}/acks`); await dialog({ title: t('Who confirmed'), body: h`<div class="d-body">${r.length ? r.map((x) => h`<div class="item"><b>${x.name}</b><span>${when(x.at)}</span></div>`) : h`<p class="mut">${t('Nobody yet.')}</p>`}</div>` }); },
  'po.del': async (b) => { if (await ask(t('Withdraw this policy?'), t('People no longer see it. The confirmations stay on record.'), { danger: true, yes: t('Withdraw') })) { await del(G + 'policies/' + b.dataset.id); refresh(); } },
});

// ---------- joining and leaving checklists ----------
export async function vChecklists(el) {
  const k = await api(G + 'tasks'), groups = new Map(); for (const x of k) { const key = `${x.employee_id}|${x.phase}|${x.created}`; groups.set(key, [...(groups.get(key) || []), x]); }
  const all = [...groups.values()].map((g) => g.sort((a, b) => a.id - b.id));
  paint(el, h`${title(t('Joining and leaving'), t('Accounts, devices, cards and handover for each person.'), isHR() && btn(t('Start a checklist'), 'ck.new', { cls: 'gold' }))}
   ${all.length ? h`<div class="grid">${all.map((g) => h`<section class="card"><div class="row between"><h2 class="h3">${g[0].name}</h2>${pill(g[0].phase)}</div><p class="mut">${t('{a} of {b} done', { a: num(g.filter((x) => x.done_at).length), b: num(g.length) })}</p>${g.map((x) => h`<div class="item"><div><b>${tx(x.title)}</b><div class="mut">${t(x.owner)}${x.done_at && ` · ${when(x.done_at)}`}</div></div>${isHR() ? btn(x.done_at ? t('Undo') : t('Done'), 'ck.tick', { id: x.id, cls: x.done_at ? 'ghost small' : 'gold small' }) : pill(x.done_at ? 'Done' : 'Open')}</div>`)}</section>`)}</div>` : empty(t('No checklists yet'), t('Start one when a person joins or leaves.'), '', 'people')}`);
}
on({
  'ck.new': async () => dlg({ title: t('Start a checklist'), list: [{ name: 'employee_id', type: 'select', label: t('Employee'), options: [['', t('Choose')], ...await people()], required: true }, { name: 'phase', type: 'select', label: t('For'), options: [['Joining', t('Joining')], ['Leaving', t('Leaving')]] }], save: (d) => post(G + 'tasks', d) }),
  'ck.tick': async (b) => { await post(G + 'tasks/' + b.dataset.id); refresh(); },
});
