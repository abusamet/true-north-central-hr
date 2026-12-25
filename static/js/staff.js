// Staff workspace: role-based menu, personal pages (home, my records, leave, approvals, calendar, notices), command palette.
import { S, HR, read, save, $, h, raw, paint, t, tx, api, post, put, del, go, on, refresh, icon, btn, link, pill, note, empty, kv, field, form, formDialog, ask, toast, dialog, openDoc, list, table, num, money, day, when, clock, monthName, isoDay, thisMonth, isHR, isPay, isAdmin, PHONE, pick, uniq, optimistic } from './core.js?v=__ASSET_VERSION__';

const L = {
  people: () => import('./staff-people.js?v=__ASSET_VERSION__'), hiring: () => import('./staff-hiring.js?v=__ASSET_VERSION__'), pay: () => import('./staff-pay.js?v=__ASSET_VERSION__'), system: () => import('./staff-system.js?v=__ASSET_VERSION__'), growth: () => import('./staff-growth.js?v=__ASSET_VERSION__'), brand: () => import('./staff-brand.js?v=__ASSET_VERSION__'),
};
const any = () => true, head = () => isHR() || S.me.role === 'Dept Head', exp = () => head() || S.me.role === 'Finance';
/** [group, key, icon, label, who, module, function] */
const MENU = [
  ['My work', 'home', 'home', 'Home', any, null, vHome], ['My work', 'self', 'user', 'My records', any, null, vSelf], ['My work', 'leave', 'leaf', 'Leave', any, null, vLeave], ['My work', 'requests', 'doc', 'Requests and records', any, 'people', 'vRequests'], ['My work', 'approvals', 'check', 'Approvals', exp, null, vApprovals], ['My work', 'growth', 'chart', 'Goals and feedback', any, 'growth', 'vGrowth'], ['My work', 'skills', 'case', 'Skills and internal jobs', any, 'growth', 'vSkills'], ['My work', 'policies', 'doc', 'Policies', any, 'growth', 'vPolicies'], ['My work', 'calendar', 'cal', 'Calendar', any, null, vCalendar], ['My work', 'notices', 'bell', 'Notices', any, null, vNotices],
  ['People', 'employees', 'users', 'Employees', head, 'people', 'vPeople'], ['People', 'attendance', 'clock', 'Attendance', head, 'people', 'vAttendance'], ['People', 'onboarding', 'doc', 'Onboarding', isHR, 'people', 'vOnboarding'], ['People', 'checklists', 'check', 'Joining and leaving', head, 'growth', 'vChecklists'],
  ['Hiring', 'jobs', 'case', 'Jobs and applicants', isHR, 'hiring', 'vAdmin'], ['Hiring', 'pipeline', 'board', 'Pipeline board', head, 'hiring', 'vPipeline'], ['Hiring', 'merit', 'chart', 'Merit list', isHR, 'hiring', 'vMerit'], ['Hiring', 'exams', 'pen', 'Exams', isHR, 'hiring', 'vExams'], ['Hiring', 'vivas', 'mic', 'Viva and examiners', isHR, 'hiring', 'vVivaAdmin'],
  ['Pay and reports', 'payroll', 'cash', 'Payroll', isPay, 'pay', 'vPayroll'], ['Pay and reports', 'monthpack', 'doc', 'Month-end pack', isPay, 'pay', 'vMonthPack'], ['Pay and reports', 'analytics', 'chart', 'Analytics', isPay, 'pay', 'vAnalytics'], ['Pay and reports', 'reports', 'chart', 'Reports', exp, 'pay', 'vReports'],
  ['System', 'assistant', 'chat', 'Admin assistant', isHR, 'system', 'vAssistant'], ['System', 'automation', 'bolt', 'Automation', isHR, 'system', 'vAutomation'], ['System', 'settings', 'gear', 'Settings and users', isHR, 'system', 'vSettings'], ['System', 'security', 'shield', 'Security', any, 'system', 'vSecurity'], ['System', 'audit', 'search', 'Audit log', isHR, 'system', 'vAudit'], ['System', 'trash', 'trash', 'Trash', isHR, 'system', 'vTrash'], ['System', 'brand', 'board', 'Brand and style guide', isAdmin, 'brand', 'vBrand'],
];
const mine = () => MENU.filter((m) => m[4]()), ALIAS = { viva: 'vivas', hrms: 'requests', onboard: 'onboarding', clock: 'home' };
/** The translated name of a page this person may open, or nothing. */
export const pageName = (key) => { const m = mine().find((x) => x[1] === key); return m && t(m[3]); };
export function menuHtml() { let g = ''; return h`${mine().map((m) => { const top = m[0] !== g ? h`<h4>${t(m[0])}</h4>` : ''; g = m[0]; return h`${top}<a href="#/staff/${m[1]}" ${S.route.view === 'staff' && (S.route.sub || 'home') === m[1] ? raw('aria-current="page"') : ''}>${icon(m[2])}${t(m[3])}</a>`; })}`; }

export async function vStaff(el, r) {
  if (S.me.role === 'Candidate') { location.replace('#/mine'); return; }
  if (r.sub === 'clock' && r.arg) sessionStorage.setItem('tnhr_qr', r.arg);
  const key = ALIAS[r.sub] || r.sub || 'home', m = mine().find((x) => x[1] === key); r.sub = key; // never S.route: a newer page may own it by now
  const box = document.createElement('div'); box.className = 'stack';
  if (!m) paint(box, h`<h1>${t('Your role cannot open this page.')}</h1><p>${link(t('Go to my home page'), 'staff/home')}</p>`);
  else await (m[5] ? (await L[m[5]]())[m[6]] : m[6])(box, r);
  paint(el, h`<div class="staff"><aside role="navigation" aria-label="${t('Staff menu')}">${menuHtml()}</aside></div>`); el.firstElementChild.append(box);
  el.addEventListener('mounted', () => box.dispatchEvent(new Event('mounted')), { once: true });
}
/** Page heading used by every staff page. */
export const title = (a, b, c) => h`<div class="head"><div><h1>${a}</h1>${b && h`<p class="mut">${b}</p>`}</div><div class="row">${c}</div></div>`;

// ---------- home ----------
const STEPS = { two_step: 'Turn on two-step sign-in', office_location: 'Set your office location for attendance', publish_job: 'Publish a circular', bank_details: 'Add bank or wallet details for every employee', email_setup: 'Connect email so queued messages can be sent', demo_removed: 'Deactivate the demo accounts', own_phone: 'Add your mobile number', own_emergency: 'Add an emergency contact', first_clock_in: 'Clock in for the first time' };
async function vHome(el) {
  sendPunches();
  const [d, dash] = await Promise.all([api('/api/staff/home'), head() ? api('/api/staff/dashboard') : null]), a = d.attendance_today, todo = d.checklist.filter((c) => !c.done), qr = sessionStorage.getItem('tnhr_qr'), s = dash?.month_end_summary;
  const state = !d.employee ? '' : a?.check_out ? t('Your day is complete') : a?.check_in ? t('You are clocked in') : d.holiday_today ? t('Today is a holiday: {name}', { name: tx(d.holiday_today) }) : d.weekly_off ? t('Today is your weekly day off') : t('You have not clocked in yet');
  const quick = [['staff/leave', 'leaf', t('Ask for leave')], d.employee && ['staff/self', 'cash', t('My payslips')], exp() && ['staff/approvals', 'check', d.approvals ? t('Approvals ({n})', { n: num(d.approvals) }) : t('Approvals')], ['staff/requests', 'doc', t('Send a request')], head() && ['staff/attendance', 'clock', t('Attendance today')], isHR() && ['staff/jobs', 'case', t('Applicants')], isPay() && ['staff/payroll', 'cash', t('Payroll')]].filter(Boolean);
  paint(el, h`${title(t('Hello, {name}', { name: d.name.split(' ')[0] }), day(d.today, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }))}
   ${d.employee ? h`<section class="clock"><div><div class="big">${state}</div><p class="mut" style="margin:6px 0 0">${t('Shift {a} to {b}', { a: clock(d.shift.start), b: clock(d.shift.end) })}${a?.check_in && ` · ${t('In')} ${clock(a.check_in)}`}${a?.check_out && ` · ${t('Out')} ${clock(a.check_out)}`}${a?.late_min > 0 && ` · ${t('{n} minutes late', { n: num(a.late_min) })}`}</p></div>
     <div class="row">${qr ? btn(t('Finish QR check-in'), 'me.qr', { cls: 'main' }) : !a?.check_out && (d.clock_in_allowed ? btn(a?.check_in ? t('Clock out') : t('Clock in'), 'me.clock', { v: a?.check_in ? 'out' : 'in', cls: 'main' }) : h`<span class="mut">${t('Clock in with the office QR or device.')}</span>`)}</div>${d.clock_in_allowed && !a?.check_out && h`<p class="mut small" style="margin:0">${t('Your location is read once, only when you press the button, to check you are at the office.')}</p>`}</section>` : ''}
   <nav class="quick" aria-label="${t('Quick actions')}">${quick.map(([v, i, l]) => h`<a class="tilt" data-tilt="6" href="#/${v}">${icon(i)}${l}</a>`)}</nav>
   ${s && h`<div class="kpis">${[['users', t('Active employees'), s.headcount], ['clock', t('Present today'), dash.present_today], ['leaf', t('Leave waiting'), dash.pending_leave], ['case', t('Open circulars'), dash.open_circulars], ['pen', t('Exams today'), dash.exams_today], s.payroll_total !== undefined && ['cash', t('Payroll this month'), null, money(s.payroll_total), s.payroll_unpaid > 0 && t('{a} not paid yet', { a: money(s.payroll_unpaid) })]].filter(Boolean).map(([i, k, n, v, p]) => h`<div class="stat tilt" data-tilt="5">${icon(i)}${n === null ? h`<b>${v}</b>` : h`<b data-count="${n}">${num(n)}</b>`}<span>${k}</span>${p && h`<span class="pend">${icon('clock')}${p}</span>`}</div>`)}</div>`}
   <div class="cols">
    ${todo.length > 0 && h`<section class="card"><h2 class="h3">${t('First steps')}</h2>${todo.map((c) => h`<div class="item"><div>${t(STEPS[c.key] || c.key)}</div>${link(t('Open'), 'staff/' + c.view, 'btn ghost small')}</div>`)}<p class="mut" style="margin:8px 0 0">${t('{a} of {b} done', { a: num(d.checklist.length - todo.length), b: num(d.checklist.length) })}</p></section>`}
    ${d.employee && h`<section class="card"><h2 class="h3">${t('My balance')}</h2>${d.leave_balances.map((b) => h`<div class="item"><div>${t(b.kind)}${b.pending > 0 && h`<span class="pend">${icon('clock')}${t('{n} days waiting for approval', { n: num(b.pending, 1) })}</span>`}</div><b class="num">${t('{n} days left', { n: num(b.remaining, 1) })}</b></div>`)}${d.latest_payslip && h`<div class="item"><div>${t('Latest payslip')}: ${monthName(d.latest_payslip.month)}<br><b class="num">${money(d.latest_payslip.net)}</b></div>${btn(t('Open'), 'doc', { v: `/api/staff/payroll/items/${d.latest_payslip.id}/payslip` })}</div>`}</section>`}
    <section class="card"><h2 class="h3">${t('Notices')}</h2>${d.notices.length ? d.notices.map((n) => h`<div class="item"><div><b>${n.title}</b><div class="mut">${day(n.created)}</div></div></div>`) : h`<p class="mut">${t('No notices yet')}</p>`}</section>
    <section class="card"><h2 class="h3">${t('Next holidays')}</h2>${d.next_holidays.length ? d.next_holidays.map((n) => h`<div class="item"><div>${tx(n.title)}</div><span>${day(n.date)}</span></div>`) : h`<p class="mut">${t('No holidays are listed yet.')}</p>`}</section>
    ${dash?.recent_activity?.length && isHR() ? h`<section class="card"><h2 class="h3">${t('Recent activity')}</h2>${dash.recent_activity.slice(0, 6).map((x) => h`<div class="item"><div><b>${x.action}</b><div class="mut">${x.detail}</div></div><span class="mut">${when(x.created)}</span></div>`)}</section>` : ''}
   </div>`);
}
const where = () => new Promise((ok, no) => { if (!navigator.geolocation) return no(new Error(t('This device cannot share its location. Use the office QR or ask HR.'))); navigator.geolocation.getCurrentPosition((p) => ok({ lat: p.coords.latitude, lng: p.coords.longitude }), (e) => no(new Error(e.code === 1 ? t('Location is blocked. Allow location for this site, then try again.') : t('We could not read your location. Go near a window and try again.'))), { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }); });
// Without internet the press is kept on this phone, under this person's id, and sent later for HR to approve.
const PK = () => 'tnhr_punches_' + S.me.id, kept = () => { try { return JSON.parse(read(PK()) || '[]'); } catch { return []; } };
async function keepPunch() {
  if (!(await ask(t('You are offline'), t('We can keep this clock time on your phone and send it when you are online. HR must approve it.'), { yes: t('Keep it') }))) return;
  const at = new Date(), pos = await where().catch(() => ({})), action = $('[data-act="me.clock"]')?.dataset.v || 'in';
  save(PK(), JSON.stringify([...kept(), { id: crypto.randomUUID?.() || [...crypto.getRandomValues(new Uint8Array(16))].map((b) => b.toString(16).padStart(2, '0')).join(''), at: `${isoDay(at)}T${at.toTimeString().slice(0, 8)}`, action, ...pos }]));
  toast(t('Kept on this phone'));
}
export async function sendPunches() {
  if (!S.me || !navigator.onLine) return;
  for (const p of kept()) {
    try { await post('/api/staff/growth/offline-punch', p); toast(t('Your offline clock time was sent to HR')); } catch (e) { if (!e.status || e.status >= 500 || e.status === 401) return; toast(e.message, { bad: true }); }
    save(PK(), JSON.stringify(kept().filter((x) => x.id !== p.id)));
  }
}
addEventListener('online', sendPunches);
on({
  'me.clock': async () => {
    if (!navigator.onLine) return keepPunch();
    const r = await post('/api/staff/me/clock', await where()); toast(r.action === 'in' ? t('Clocked in') : t('Clocked out')); refresh();
  },
  'me.qr': async () => {
    const body = { token: sessionStorage.getItem('tnhr_qr'), ...(await where().catch(() => ({}))) };
    try { await post('/api/staff/attendance/qr-scan', body); } catch (e) {
      if (!e.data?.geofence) { sessionStorage.removeItem('tnhr_qr'); throw e; }
      if (!(await formDialog({ title: t('You are outside the office area'), intro: t('Tell HR why, so they can approve this check-in.'), list: [{ name: 'override_reason', label: t('Reason'), required: true, wide: true }], save: (d) => post('/api/staff/attendance/qr-scan', { ...body, ...d }) }))) return;
    }
    sessionStorage.removeItem('tnhr_qr'); toast(t('Attendance recorded')); refresh();
  },
});

// ---------- my records ----------
async function vSelf(el) {
  const d = await api('/api/staff/me'), e = d.employee;
  if (!e) return paint(el, h`${title(t('My records'))}${empty(t('No employee record is linked to this account'), t('Attendance, leave and payslips appear here after HR links your sign-in email to an employee record.'), link(t('My profile'), 'profile'), 'people')}`);
  paint(el, h`${title(t('My records'), [e.designation, e.department, e.company].filter(Boolean).join(' · '), h`${btn(t('Edit my contacts'), 'me.edit')}${btn(t('My ID card'), 'doc', { v: `/api/staff/employees/${e.id}/id-card` })}`)}
   <section class="card">${kv([[t('Employee ID'), 'TN-EMP-' + String(e.id).padStart(4, '0')], [t('Joined'), day(e.joined)], [t('Mobile number'), e.phone], [t('Emergency contact'), e.emergency], [t('Bank or wallet'), e.bank_account ? `${e.bank_name || ''} ••${String(e.bank_account).slice(-4)}` : e.wallet_number ? `${e.wallet_provider} ••${String(e.wallet_number).slice(-4)}` : ''], [t('Weekly day off'), t(e.weekly_off || 'Friday')]])}<p class="mut" style="margin:12px 0 0">${t('To change bank details, send a profile update request. HR checks it first.')}</p></section>
   <h2 class="h3">${t('Payslips')}</h2>${d.payslips.length ? table([{ h: t('Month'), v: (p) => monthName(p.month) }, { h: t('Net pay'), n: 1, v: (p) => money(p.net) }, { h: t('Status'), v: (p) => pill(p.status) }, { h: '', v: (p) => btn(t('Open'), 'doc', { v: `/api/staff/payroll/items/${p.id}/payslip` }) }], d.payslips) : empty(t('No payslips yet'), t('Your payslip appears after Finance runs payroll.'))}
   <div class="head"><h2 class="h3">${t('Attendance')}</h2>${btn(t('Ask for a correction'), 'me.fix')}</div>${d.attendance.length ? table([{ h: t('Date'), v: (x) => day(x.day) }, { h: t('In'), v: (x) => clock(x.check_in) }, { h: t('Out'), v: (x) => clock(x.check_out) }, { h: t('Late'), n: 1, v: (x) => (x.late_min ? t('{n} min', { n: num(x.late_min) }) : '—') }, { h: t('Status'), v: (x) => pill(x.status || (x.check_in ? 'Present' : '')) }], d.attendance.slice(0, 40)) : empty(t('No attendance yet'), t('Clock in from your home page.'), link(t('Go to my home page'), 'staff/home'))}
   ${d.corrections.length > 0 && h`<h2 class="h3">${t('Correction requests')}</h2>${table([{ h: t('Date'), v: (x) => day(x.day) }, { h: t('In'), v: (x) => clock(x.requested_in) }, { h: t('Out'), v: (x) => clock(x.requested_out) }, { h: t('Reason'), v: (x) => x.reason }, { h: t('Status'), v: (x) => pill(x.status) }], d.corrections)}`}`);
  el._e = e; me = e;
}
let me = null;
on({
  'me.edit': async () => { if (await formDialog({ title: t('Edit my contacts'), list: [{ name: 'phone', type: 'tel', label: t('Mobile number'), value: me.phone, pattern: PHONE }, { name: 'emergency', label: t('Emergency contact (name and mobile)'), value: me.emergency }], save: (d) => put('/api/staff/me/profile', d) })) { toast(t('Saved')); refresh(); } },
  'me.fix': async () => { if (await formDialog({ title: t('Ask for a correction'), intro: t('Your manager or HR checks this before attendance changes.'), list: [{ name: 'day', type: 'date', label: t('Date'), required: true, max: isoDay() }, { name: 'requested_in', type: 'time', label: t('Correct in time') }, { name: 'requested_out', type: 'time', label: t('Correct out time') }, { name: 'reason', type: 'textarea', label: t('Reason'), required: true }], submit: t('Send request'), save: (d) => post('/api/staff/attendance/corrections', d) })) { toast(t('Request sent')); refresh(); } },
});

// ---------- leave ----------
async function vLeave(el) {
  const [d, emps] = await Promise.all([api('/api/staff/leaves'), head() ? api('/api/staff/employees') : []]); staffList = emps; canSelf = !!d.my_employee_id;
  paint(el, h`${title(t('Leave'), d.can_decide ? t('Ask for leave, and decide requests from your team.') : t('Ask for leave and see your balance.'), (canSelf || isHR()) && btn(t('Ask for leave'), 'lv.new', { cls: 'main' }))}
   ${d.balances.length > 0 && h`<div class="stats">${d.balances.map((b) => h`<div class="stat"><b>${num(b.remaining, 1)}</b>${t(b.kind)}<br>${t('used {a} of {b}', { a: num(b.used, 1), b: num(b.entitlement, 1) })}${b.pending > 0 && h`<span class="pend">${icon('clock')}${t('{n} days waiting for approval', { n: num(b.pending, 1) })}</span>`}</div>`)}</div>`}
   ${list({ key: 'leaves', rows: d.leaves, name: (l) => l.name, text: (l) => `${l.name} ${l.kind} ${l.reason}`, filters: [{ name: 'st', label: t('All statuses'), options: ['Pending', 'Approved', 'Rejected'], get: (l) => l.status }, { name: 'k', label: t('All types'), options: ['Casual', 'Sick', 'Annual', 'Maternity', 'Unpaid'], get: (l) => l.kind }],
    cols: [{ h: t('Employee'), v: (l) => h`<b>${l.name}</b><div class="mut">${l.department}</div>` }, { h: t('Type'), v: (l) => t(l.kind) }, { h: t('Dates'), v: (l) => `${day(l.start)} – ${day(l.end)}` }, { h: t('Days'), n: 1, v: (l) => num(l.days, 1) }, { h: t('Reason'), v: (l) => l.reason || '—' }, { h: t('Status'), v: (l) => pill(l.status) }, { h: '', v: (l) => l.status === 'Pending' && d.can_decide && (l.employee_id !== d.my_employee_id || isAdmin()) && h`<div class="row">${btn(t('Approve'), 'lv.do', { id: l.id, v: 'approve', cls: 'main small' })}${btn(t('Reject'), 'lv.do', { id: l.id, v: 'reject', cls: 'ghost small' })}</div>` }],
    none: empty(t('No leave requests'), t('Requests appear here after someone asks for leave.'), '', 'leave') })}`);
}
let staffList = [], canSelf = false;
on({
  'lv.new': async () => { const r = await formDialog({ title: t('Ask for leave'), intro: t('Weekly days off and holidays are not counted.'), submit: t('Send request'), list: [isHR() && { name: 'employee_id', type: 'select', label: t('Employee'), options: [...(canSelf ? [['', t('Myself')]] : []), ...pick(staffList)] }, { name: 'kind', type: 'select', label: t('Type'), options: ['Casual', 'Sick', 'Annual', 'Maternity', 'Unpaid'] }, { name: 'start', type: 'date', label: t('First day'), required: true }, { name: 'end', type: 'date', label: t('Last day'), required: true }, { name: 'reason', type: 'textarea', label: t('Reason') }], save: (d) => post('/api/staff/leaves', { ...d, employee_id: +d.employee_id || undefined }) }); if (r) { toast(t('Request sent')); refresh(); } },
  'lv.do': async (b) => { const no = b.dataset.v === 'reject'; if (no && !(await ask(t('Reject this leave?'), t('The employee sees your decision at once.'), { yes: t('Reject'), danger: true }))) return; await optimistic(b, () => post(`/api/staff/leaves/${b.dataset.id}/${b.dataset.v}`)); toast(no ? t('Leave rejected') : t('Leave approved')); refresh(); },
});

// ---------- approvals ----------
const AP = { leave: ['leaves', 'Leave'], attendance_correction: ['attendance/corrections', 'Attendance correction'] };
export const KIND = { appraisal: 'Appraisal', training: 'Training', asset: 'Asset', document: 'Document', expense: 'Expense', loan: 'Loan', ticket: 'Support ticket', disciplinary: 'Disciplinary', promotion: 'Promotion', resignation: 'Resignation', holiday: 'Holiday', letter: 'Letter', profile_update: 'Profile update', certificate: 'Certificate', staff_activation: 'New staff account' };
async function vApprovals(el) {
  const d = await api('/api/staff/approvals');
  paint(el, h`${title(t('Approvals'), t('Everything waiting for your decision.'))}${list({ key: 'approvals', rows: d.pending.map((p) => ({ ...p, key: p.type + p.id })), text: (p) => `${p.title} ${p.who} ${p.detail}`, filters: [{ name: 'ty', label: t('All types'), options: uniq(d.pending, (p) => t(AP[p.type]?.[1] || KIND[p.type] || p.type)), get: (p) => t(AP[p.type]?.[1] || KIND[p.type] || p.type) }],
   cols: [{ h: t('Request'), v: (p) => h`<b>${tx(p.title)}</b><div class="mut">${tx(p.detail)}</div>` }, { h: t('From'), v: (p) => p.who || '—' }, { h: t('Type'), v: (p) => t(AP[p.type]?.[1] || KIND[p.type] || p.type) }, { h: t('Sent'), v: (p) => when(p.created) }, { h: '', v: (p) => h`<div class="row">${btn(t('Approve'), 'ap.do', { id: p.id, v: p.type + ':approve', cls: 'main small' })}${btn(t('Reject'), 'ap.do', { id: p.id, v: p.type + ':reject', cls: 'ghost small' })}</div>` }],
   none: empty(t('Nothing is waiting for you'), t('New requests show here and in the bell.'), '', 'clear') })}`);
}
on({ 'ap.do': async (b) => { const [type, act] = b.dataset.v.split(':'), base = type === 'staff_activation' ? `/api/admin/staff/${b.dataset.id}` : `/api/staff/${AP[type]?.[0] || 'hrms'}/${b.dataset.id}`; if (act === 'reject' && !(await ask(t('Reject this request?'), t('The person who asked sees your decision.'), { yes: t('Reject'), danger: true }))) return; await optimistic(b, () => post(`${base}/${act}`)); toast(act === 'approve' ? t('Approved') : t('Rejected')); refresh(); } });

// ---------- calendar ----------
const EVI = { holiday: 'home', leave: 'leaf', interview: 'chat', exam: 'pen', deadline: 'clock' };
let month = thisMonth();
async function vCalendar(el) {
  const d = await api('/api/staff/calendar?month=' + month), first = new Date(month + '-01T00:00'), pad = first.getDay(), days = new Date(first.getFullYear(), first.getMonth() + 1, 0).getDate(), off = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'].indexOf(d.weekly_off), key = (i) => `${month}-${String(i).padStart(2, '0')}`, names = { holiday: t('Holiday'), leave: t('Leave'), interview: t('Interview'), exam: t('Exam'), deadline: t('Deadline') };
  paint(el, h`${title(t('Calendar'), t('Holidays, leave, interviews, exams and deadlines you may see.'), h`${btn('‹', 'cal.go', { v: -1, aria: t('Previous month') })}<b>${day(month + '-01', { month: 'long', year: 'numeric' })}</b>${btn('›', 'cal.go', { v: 1, aria: t('Next month') })}`)}
   <div class="cal">${[0, 1, 2, 3, 4, 5, 6].map((i) => h`<div class="dow">${new Date(2023, 0, 1 + i).toLocaleDateString(S.lang === 'bn' ? 'bn-BD' : 'en-GB', { weekday: 'short' })}</div>`)}${Array.from({ length: pad }, () => raw('<div class="off"></div>'))}${Array.from({ length: days }, (_, i) => { const k = key(i + 1), ev = d.events.filter((e) => e.date <= k && e.end >= k); return h`<div class="${(pad + i) % 7 === off ? 'off' : ''} ${k === isoDay() ? 'today' : ''}"><span class="d">${num(i + 1)}</span>${ev.slice(0, 3).map((e) => h`<span class="ev ${e.type}" title="${names[e.type]}: ${tx(e.title)}">${icon(EVI[e.type])}${tx(e.title)}</span>`)}${ev.length > 3 && h`<span class="mut">+${num(ev.length - 3)}</span>`}</div>`; })}</div>
   <section class="card"><h2 class="h3">${t('This month')}</h2>${d.events.length ? d.events.sort((a, b) => a.date.localeCompare(b.date)).map((e) => h`<div class="item"><div><b>${tx(e.title)}</b><div class="mut evk">${icon(EVI[e.type])}${names[e.type]}</div></div><span>${day(e.date, { day: 'numeric', month: 'short' })}${e.end !== e.date && ` – ${day(e.end, { day: 'numeric', month: 'short' })}`}</span></div>`) : h`<p class="mut">${t('Nothing is planned this month.')}</p>`}</section>`);
}
on({ 'cal.go': (b) => { const d = new Date(month + '-15T00:00'); d.setMonth(d.getMonth() + +b.dataset.v); month = isoDay(d).slice(0, 7); refresh(); } });

// ---------- notices ----------
async function vNotices(el) {
  const n = await api('/api/staff/notices'), can = head();
  paint(el, h`${title(t('Notices'), can ? t('Announcements for staff and candidates.') : '', can && btn(t('Write a notice'), 'nt.new', { cls: 'main' }))}${n.length ? n.map((x) => h`<article class="card"><div class="row between"><h2 class="h3">${x.title}</h2><div class="row"><span class="mut">${day(x.created)}</span>${pill(x.audience)}${x.target_department && pill(x.target_department)}${isHR() && btn(t('Delete'), 'nt.del', { id: x.id, cls: 'ghost small' })}</div></div><p style="white-space:pre-line;margin:8px 0 0">${x.body}</p></article>`) : empty(t('No notices yet'), t('New announcements will appear here.'), '', 'notice')}`);
}
on({
  'nt.new': async () => { if (await formDialog({ title: t('Write a notice'), submit: t('Publish'), list: [{ name: 'title', label: t('Title'), required: true, wide: true }, { name: 'body', type: 'textarea', label: t('Message'), required: true, rows: 6 }, { name: 'audience', type: 'select', label: t('Who can see it'), options: isHR() ? [['All', t('Everyone')], ['Staff', t('Staff only')], ['Candidates', t('Candidates only')]] : [['Staff', t('Staff only')]] }], save: (d) => post('/api/staff/notices', d) })) { toast(t('Notice published')); refresh(); } },
  'nt.del': async (b) => { await del('/api/staff/crud/notices', { id: +b.dataset.id }); refresh(); toast(t('Moved to trash'), { undo: () => post(`/api/staff/crud/notices/${b.dataset.id}/restore`) }); },
});
export const noticeItems = (items) => (items.length ? h`${items.map((n) => h`<div class="item"><div>${n.unread && h`${pill(t('New'), 'warn')} `}<b>${tx(n.title)}</b><div class="mut">${tx(n.detail)}</div><div class="mut">${when(n.at)}</div></div>${link(t('Open'), 'staff/' + n.view, 'btn ghost small')}</div>`)}` : empty(t('Nothing new'), t('Approvals, notices and decisions about your requests appear here.'), '', 'notice'));

// ---------- command palette ----------
const CMD = [['Ask for leave', 'staff/leave'], ['Send a request', 'staff/requests'], ['Set a new password', 'password'], ['Careers', 'jobs'], ['Organization', 'org']];
export function palette() {
  const base = [...mine().map((m) => [t(m[3]), 'staff/' + m[1], t(m[0])]), ...CMD.map(([l, v]) => [t(l), v, t('Go to')])]; let hits = base, at = 0, tm = 0;
  const show = (d) => paint($('ul', d), h`${hits.slice(0, 40).map(([l, v, g], i) => h`<li role="presentation"><a href="#/${v}" role="option" id="pal${i}" aria-selected="${String(i === at)}"><span>${l}</span><span class="mut">${g}</span></a></li>`)}${!hits.length && h`<li class="mut" style="padding:12px">${t('No matches')}</li>`}`);
  const p = dialog({ title: t('Search and commands'), body: h`<div class="d-body" style="overflow:visible"><input type="search" role="combobox" aria-expanded="true" aria-controls="palist" aria-label="${t('Search and commands')}" placeholder="${t('Go to a page, or find a person or job')}"></div><ul id="palist" role="listbox"></ul>`, ready: (d) => {
    d.id = 'palette'; const i = $('input', d); show(d); i.focus();
    i.oninput = () => { const q = i.value.trim().toLowerCase(); at = 0; hits = base.filter((x) => x[0].toLowerCase().includes(q)); show(d); clearTimeout(tm); if (q.length > 1) tm = setTimeout(async () => { try { const r = await api('/api/staff/search?q=' + encodeURIComponent(q)); if (i.value.trim().toLowerCase() !== q) return; hits = [...hits, ...r.employees.map((e) => [e.name, 'staff/employees/' + e.id, e.designation || t('Employee')]), ...r.candidates.map((c) => [`${c.name} · ${c.app_id || ''}`, 'staff/pipeline', t('Candidate')]), ...r.jobs.map((j) => [j.title, 'staff/jobs/' + j.id, t('Job')])]; show(d); } catch { /* menu results still work */ } }, 220); };
    d.addEventListener('keydown', (e) => { if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); at = Math.max(0, Math.min(hits.length - 1, at + (e.key === 'ArrowDown' ? 1 : -1))); show(d); $('#pal' + at, d)?.scrollIntoView({ block: 'nearest' }); i.setAttribute('aria-activedescendant', 'pal' + at); } if (e.key === 'Enter' && hits[at]) { e.preventDefault(); d.close(); go(hits[at][1]); } });
    d.addEventListener('click', (e) => { if (e.target.closest('a')) d.close(); });
  } });
  return p;
}
