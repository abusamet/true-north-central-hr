// SVG charts: one series, one axis, a tooltip on hover or focus, and always a table view.
import { h, t, num, table } from './core.js?v=__ASSET_VERSION__';

const nice = (m) => { const p = 10 ** Math.floor(Math.log10(m || 1)); return [1, 2, 2.5, 5, 10].map((x) => x * p).find((x) => x >= m) || 1; };
const short = (v) => (v >= 1e5 ? num(v / 1e5, 1) + ' ' + t('lakh') : num(v, 1));
/** Column chart. data: [{label, value|null}]. A missing month stays empty and is never drawn as zero. */
export function columns(data, { unit = '', title }) {
  if (!data.some((d) => d.value !== null)) return h`<p class="mut">${t('Nothing recorded for this period yet.')}</p>`;
  const W = 460, H = 190, L = 48, B = 26, top = nice(Math.max(...data.map((d) => d.value || 0))), step = (W - L) / data.length, bw = Math.min(28, step * 0.55), y = (v) => 12 + (H - B - 12) * (1 - v / top), show = (v) => (v === null ? t('No data') : num(v, 1) + (unit ? ' ' + t(unit) : ''));
  return h`<div class="chart"><svg viewBox="0 0 ${W} ${H}" role="group" aria-label="${title}">
    ${[0, 0.5, 1].map((g) => h`<line class="grid-l" x1="${L}" x2="${W}" y1="${y(top * g)}" y2="${y(top * g)}"/><text x="${L - 8}" y="${y(top * g) + 4}" text-anchor="end">${short(top * g)}</text>`)}
    ${data.map((d, i) => { const x = L + step * i + (step - bw) / 2, v = d.value || 0, yy = y(v), hh = H - B - yy, r = Math.min(4, hh); return h`<g tabindex="0" data-tip="${d.label}: ${show(d.value)}" role="img" aria-label="${d.label}: ${show(d.value)}">${hh > 0.5 && h`<path class="mark" d="M${x} ${H - B}v${-(hh - r)}q0 ${-r} ${r} ${-r}h${bw - 2 * r}q${r} 0 ${r} ${r}v${hh - r}z"/>`}<rect class="hit" x="${L + step * i}" y="8" width="${step}" height="${H - B - 8}"/>${(data.length <= 6 || i % 2 === (data.length - 1) % 2) && h`<text x="${x + bw / 2}" y="${H - 8}" text-anchor="middle">${d.label.split(' ')[0]}</text>`}</g>`; })}</svg></div>
   <details><summary class="small">${t('Show as table')}</summary>${table([{ h: t('Period'), v: (d) => d.label }, { h: title, n: 1, v: (d) => show(d.value) }], data)}</details>`;
}
/** Labelled bars. rows: [[label, value]]. */
export function bars(rows, fmt = (v) => num(v, 1)) {
  const max = Math.max(1, ...rows.map((r) => r[1])); if (!rows.length) return h`<p class="mut">${t('Nothing recorded for this period yet.')}</p>`;
  return h`<div>${rows.map(([l, v]) => h`<div class="hbar"><span>${l}</span><span>${v > 0 && h`<i style="width:${(100 * v) / max}%"></i>`}</span><b class="num">${fmt(v)}</b></div>`)}</div>`;
}
function tip(e) {
  const g = e.target.closest?.('[data-tip]'), box = g?.closest('.chart'); document.querySelectorAll('.tip').forEach((x) => x.remove()); if (!box) return;
  const d = document.createElement('div'); d.className = 'tip'; d.textContent = g.dataset.tip; const a = (g.querySelector('.mark') || g).getBoundingClientRect(), b = box.getBoundingClientRect(); box.append(d);
  const w = d.offsetWidth / 2; d.style.left = Math.min(b.width - w, Math.max(w, a.left + a.width / 2 - b.left)) + 'px'; d.style.top = Math.max(28, a.top - b.top) + 'px';
}
for (const type of ['pointerover', 'focusin', 'pointerout', 'focusout']) document.addEventListener(type, (e) => { if (type.endsWith('out')) document.querySelectorAll('.tip').forEach((x) => x.remove()); else tip(e); });
