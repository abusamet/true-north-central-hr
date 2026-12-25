// Live style guide for administrators: every token, component and state, in both themes and both scripts.
import { h, paint, t, icon, pill, note, empty, pipe, table, field, skeleton, on, dialog } from './core.js?v=__ASSET_VERSION__';
import { title } from './staff.js?v=__ASSET_VERSION__';
import { columns } from './charts.js?v=__ASSET_VERSION__';

/** Read the token names from the style sheet itself, so this page can never list a token that does not exist. */
function tokens() {
  const names = new Set(), walk = (rules) => { for (const r of rules) { if (r.style) for (const p of r.style) if (p.startsWith('--tn-')) names.add(p); if (r.cssRules) walk(r.cssRules); } };
  for (const s of document.styleSheets) if (s.href?.includes('/tokens.css')) walk(s.cssRules);
  return [...names];
}
const isColour = (n) => /-(bg|text|border|accent|action|chrome|focus|danger|success|warning|info|chart|selected|overlay|paper|ink|glass|glow|highlight|navy|mint|gold|neutral)(-|$)/.test(n) && !/-(font|text-(xs|sm|base|lg|xl|2xl|3xl)$)/.test(n);
const swatch = (n) => h`<div class="sw"><i style="background:var(${n})"></i><code>${n.replace('--tn-', '')}</code></div>`;
const states = (label, cls) => h`<div class="row">${['', 'is-hover', 'is-focus', 'is-active'].map((s) => h`<button type="button" class="btn ${cls} ${s}">${label}</button>`)}<button type="button" class="btn ${cls}" disabled>${label}</button><button type="button" class="btn ${cls}" aria-busy="true">${label}</button></div>`;

const TXT = {
  en: { b: 'Save changes', f: 'Full name', v: 'Ayesha Rahman', e: 'Enter your full name', p: 'Pay for December', job: 'Role summary', long: 'Prepare monthly attendance and payroll, and answer employee questions within one working day.', st: ['Approved', 'Pending', 'Rejected', 'Applied'], name: 'Employee', amt: 'Net pay', tab: ['Overview', 'History'], tile: 'Not paid yet', delta: '4.2% from last month', nt: ['Saved.', 'Two people have no bank account.', 'The date is not valid.'] },
  bn: { b: 'পরিবর্তন সংরক্ষণ', f: 'পূর্ণ নাম', v: 'আয়েশা রহমান', e: 'আপনার পূর্ণ নাম লিখুন', p: 'ডিসেম্বরের বেতন', job: 'কাজের বিবরণ', long: 'প্রতি মাসে হাজিরা ও বেতন প্রস্তুত করা, এবং এক কর্মদিবসের মধ্যে কর্মীদের প্রশ্নের উত্তর দেওয়া। ক্ষমতা, সঞ্চয়, স্ত্রী, রক্ত, শুদ্ধ।', st: ['অনুমোদিত', 'অপেক্ষমাণ', 'প্রত্যাখ্যাত', 'আবেদিত'], name: 'কর্মী', amt: 'নিট বেতন', tab: ['সারাংশ', 'ইতিহাস'], tile: 'এখনও পরিশোধ হয়নি', delta: 'গত মাস থেকে ৪.২%', nt: ['সংরক্ষিত হয়েছে।', 'দুজনের ব্যাংক হিসাব নেই।', 'তারিখটি সঠিক নয়।'] },
};
const PAY = [['Ayesha Rahman', 'আয়েশা রহমান', 48000], ['Tanvir Hossain', 'তানভীর হোসেন', 111111.5], ['Nusrat Jahan', 'নুসরাত জাহান', 7090]];
const cash = (n, l) => '৳\u00a0' + n.toLocaleString(l === 'bn' ? 'bn-BD' : 'en-US', { minimumFractionDigits: 2 });

function sample(theme, l) {
  const x = TXT[l], tones = ['ok', 'warn', 'bad', ''];
  return h`<section class="guide" data-theme="${theme}" lang="${l}"><h2 class="h3">${theme === 'dark' ? t('Dark') : t('Light')} · ${l === 'bn' ? 'বাংলা' : 'English'}</h2>
   ${states(x.b, '')}${states(x.b, 'main')}${states(x.b, 'ghost')}${states(x.b, 'danger')}
   <div class="fields">${field({ name: 'a' + theme + l, label: x.f, value: x.v })}<label class="f"><span>${x.f}</span><input class="is-focus" value="${x.v}"></label><label class="f"><span>${x.f}</span><input aria-invalid="true"><span class="err">${x.e}</span></label><label class="f"><span>${x.f}</span><input disabled value="${x.v}"></label></div>
   <div class="row">${x.st.map((s, i) => pill(s, tones[i]))}</div>
   ${note(x.nt[0], 'ok')}${note(x.nt[1], 'warn')}${note(x.nt[2], 'bad')}
   <div class="tabs" role="tablist"><button type="button" role="tab" aria-selected="true">${x.tab[0]}</button><button type="button" role="tab" aria-selected="false">${x.tab[1]}</button></div>
   <div class="stats"><div class="stat"><b>${cash(179000, l)}</b>${x.tile}<br>▲ ${x.delta}</div><div class="stat"><b>${(14).toLocaleString(l === 'bn' ? 'bn-BD' : 'en-US')}</b>${x.st[1]}</div></div>
   <div class="card"><h2 class="h3">${x.job}</h2><p style="margin:8px 0 0">${x.long}</p></div>
   <div data-money>${table([{ h: x.name, v: (r) => r[l === 'bn' ? 1 : 0] }, { h: x.amt, n: 1, v: (r) => cash(r[2], l) }], PAY)}</div>
   <div class="toast"><span class="row">${icon('ok')}${x.nt[0]}</span></div><div class="toast bad"><span class="row">${icon('bad')}${x.nt[2]}</span></div></section>`;
}

on({ 'brand.dialog': () => dialog({ title: t('Open a dialog'), body: h`<div class="d-body"><p>${t('Every part of the interface in every state. Names and amounts here are made up.')}</p></div>`, foot: h`<div class="d-foot"><button type="button" class="btn" data-x>${t('Close')}</button></div>` }) });

export async function vBrand(el) {
  const all = tokens(), months = ['Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'].map((label, i) => ({ label, value: i === 2 ? null : 100 + i * 12 }));
  paint(el, h`${title(t('Brand and style guide'), t('Every part of the interface in every state. Names and amounts here are made up.'))}
   ${note(h`<b>${t('Logo not added yet.')}</b> ${t('The original star-needle logo file is needed. Until it is added, the product shows its name as text and draws no substitute.')}`, 'warn')}
   <div class="guides">${['light', 'dark'].flatMap((th) => ['en', 'bn'].map((l) => sample(th, l)))}</div>
   <section class="card stack"><h2 class="h3">${t('More components')}</h2>${pipe('Exam')}${columns(months, { title: t('Sample chart') })}${skeleton()}${empty(t('Nothing here yet'), t('An empty list says what will appear and what to do next.'))}
    <div class="row"><button type="button" class="btn" data-act="brand.dialog">${t('Open a dialog')}</button><button type="button" class="btn ghost" data-act="palette">${t('Open the command palette')}</button></div></section>
   <section class="card"><h2 class="h3">${t('Colour tokens')}</h2><p class="mut">${t('Components may use only the names that describe a job, such as text-primary. The navy, mint, gold and neutral steps are for tokens.css.')}</p><div class="sws">${all.filter(isColour).map(swatch)}</div></section>
   <section class="card"><h2 class="h3">${t('Type')}</h2>${['3xl', '2xl', 'xl', 'lg', 'base', 'sm', 'xs'].map((s) => h`<p style="font-size:var(--tn-text-${s});margin:6px 0;line-height:1.65">${s} · True North Central HR · <span lang="bn">ক্ষ ঞ্জ স্ত্র ক্ত দ্ধ ১২৩</span></p>`)}<p class="code">TN-2026-0O1l</p></section>
   <section class="card"><h2 class="h3">${t('Other tokens')}</h2><div class="sws">${all.filter((n) => !isColour(n)).map((n) => h`<div class="sw"><code>${n.replace('--tn-', '')}: ${getComputedStyle(document.documentElement).getPropertyValue(n).trim().slice(0, 48)}</code></div>`)}</div></section>
   <section class="card"><h2 class="h3">${t('Rules')}</h2><ul><li>${t('Mint and gold are text only on navy. On light surfaces they are a fill, with navy text on it.')}</li><li>${t('A status always has its own icon shape and a word. Colour alone is never enough.')}</li><li>${t('Bangla text keeps a line height of 1.65 or more and gets no letter spacing.')}</li><li>${t('A balance or total always shows the part that is still pending.')}</li><li>${t('No invented reviews, client logos, figures or AI claims.')}</li></ul></section>`);
}
