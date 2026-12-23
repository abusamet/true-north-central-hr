// Sign-in, registration, two-step code, Google return and password change.
import { S, HR, PHONE, $, h, paint, t, api, post, go, on, form, fields, link, note, signIn, ask, toast, tabs, dialog, formDialog } from './core.js?v=__ASSET_VERSION__';

const next = () => { const n = sessionStorage.getItem('tnhr_next'); sessionStorage.removeItem('tnhr_next'); return n; };
function enter(r) {
  if (r.kind === 'viva_panelist') { sessionStorage.setItem('tnhr_panel', r.token); return go('viva'); }
  if (r.kind === 'written_examiner') { sessionStorage.setItem('tnhr_examiner', r.token); return go('examiner'); }
  signIn(r); if (r.must_change_password) return go('password');
  const n = next(); go(n && (S.me.role !== 'Candidate' || !n.startsWith('staff')) ? n : S.me.role === 'Candidate' ? 'mine' : 'staff/home');
}
const GERR = { not_configured: 'Google sign-in is not set up on this site. Use your password.', cancelled: 'Google sign-in was cancelled. Try again.', failed: 'Google could not confirm your account. Try again, or use your password.', no_account: 'There is no active staff account for this Google email. Contact HR.', two_step: 'Your account uses two-step sign-in. Sign in with your password and code.' };
export async function vLogin(el, r) {
  let msg = '';
  if (r.sub === 'gticket') { try { return enter(await post('/api/auth/google/finish', { ticket: r.arg }, { token: '' })); } catch (e) { msg = e.message; } }
  if (r.sub === 'gerror') msg = t(GERR[r.arg] || GERR.failed);
  const g = await api('/api/auth/google/config'), tab = ['register', 'staff'].includes(r.sub) ? r.sub : 'in';
  const pw = (name, label) => ({ name, type: 'password', label, required: true, minlength: name === 'password' && tab === 'in' ? undefined : 8, auto: tab === 'in' ? 'current-password' : 'new-password', hint: tab === 'in' ? undefined : t('At least 8 characters') });
  paint(el, h`<div class="auth-wrap"><div class="auth-card"><div class="auth-head"><h1>${tab === 'register' ? t('Create a candidate account') : tab === 'staff' ? t('Request a staff account') : t('Sign in')}</h1><p>${tab === 'staff' ? t('A Super Admin must approve it before you can sign in.') : tab === 'register' ? t('Apply for posts and keep one Master CV.') : t('Staff, candidates, panel members and examiners')}</p></div>
   <div class="auth-body">${tabs('auth.tab', [['in', t('Sign in')], ['register', t('Candidate')], ['staff', t('New staff')]], tab)}${msg && note(msg, 'bad')}
   ${tab === 'in' ? h`<button type="button" class="btn ghost btn-google" data-act="google" ${g.configured ? '' : 'disabled'}>${t('Sign in with Google')}</button>${!g.configured && h`<p class="mut" style="margin:-6px 0 0">${t('Google sign-in is not set up on this site yet. IT must add the Google client ID and secret.')}</p>`}<div class="divider">${t('or use your password')}</div>
     ${form('auth.in', [{ name: 'identifier', label: t('Email, username or user ID'), required: true, auto: 'username' }, pw('password', t('Password'))], t('Sign in'))}<p class="mut">${t('New staff: your first password is your registered mobile number. You will set your own at once.')}</p>`
    : tab === 'register' ? form('auth.reg', [{ name: 'name', label: t('Full name'), required: true, auto: 'name' }, { name: 'email', type: 'email', label: t('Email address'), required: true, auto: 'email' }, { name: 'phone', type: 'tel', label: t('Mobile number'), required: true, pattern: PHONE, placeholder: '01XXXXXXXXX', auto: 'tel' }, pw('password', t('Password'))], t('Create account'))
    : form('auth.staff', [{ name: 'name', label: t('Full name'), required: true, auto: 'name' }, { name: 'email', type: 'email', label: t('Work email'), required: true, auto: 'email' }, { name: 'role', type: 'select', label: t('Role'), options: ['Employee', 'Dept Head', 'Finance', 'HR Admin', 'Super Admin'] }, { name: 'department', label: t('Department') }, pw('password', t('Password'))], t('Send request'))}</div></div>
   <div class="card"><h2 class="h3">${t('No account needed')}</h2><div class="row">${link(t('Guest dashboard'), 'guest')}${link(t('Online exam'), 'examportal')}${link(t('Joining'), 'joining')}</div></div></div>`);
}
on({
  'auth.tab': (b) => go('login' + (b.dataset.v === 'in' ? '' : '/' + b.dataset.v)),
  google: async () => { location.href = (await post('/api/auth/google', {}, { token: '' })).url; },
  'auth.in': async (f, d) => {
    try { enter(await post('/api/auth/unified-login', d, { token: '' })); } catch (e) {
      if (!e.data?.totp_required) throw e;
      await formDialog({ title: t('Two-step sign-in'), intro: t('Enter the 6-digit code from your authenticator app.'), submit: t('Continue'), list: [{ name: 'code', label: t('6-digit code'), required: true, pattern: '[0-9]{6}', inputmode: 'numeric', auto: 'one-time-code' }], save: async (x) => enter(await post('/api/auth/unified-login', { ...d, code: x.code }, { token: '' })) });
    }
  },
  'auth.reg': async (f, d) => { const r = await post('/api/auth/register', { name: d.name, email: d.email, password: d.password, profile: { phone: d.phone } }, { token: '' }); signIn(r); go(next() || 'jobs'); toast(t('Your account is ready')); },
  'auth.staff': async (f, d) => { await post('/api/auth/staff-register', d, { token: '' }); paint(f.parentElement, note(t('Request sent. You can sign in after a Super Admin approves it.'), 'ok')); },
  'auth.pw': async (f, d) => { if (d.new_password !== d.again) throw new Error(t('The two new passwords are not the same')); await post('/api/auth/change-password', { current_password: d.current_password, new_password: d.new_password }); toast(t('Password changed. Other devices were signed out.')); go(S.me.role === 'Candidate' ? 'mine' : 'staff/home'); },
});
export function vChangePassword(el) {
  paint(el, h`<div class="auth-wrap"><div class="card stack"><h2>${t('Set a new password')}</h2><p class="mut">${t('If this is your first sign-in, the current password is the one HR gave you or your registered mobile number.')}</p>${form('auth.pw', [{ name: 'current_password', type: 'password', label: t('Current password'), required: true, auto: 'current-password' }, { name: 'new_password', type: 'password', label: t('New password'), required: true, minlength: 8, auto: 'new-password', hint: t('At least 8 characters') }, { name: 'again', type: 'password', label: t('New password again'), required: true, auto: 'new-password' }], t('Save password'))}</div></div>`);
}
