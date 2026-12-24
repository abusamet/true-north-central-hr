// Original spot illustrations for empty and finished screens. One style: rounded navy line, soft shape
// behind, one gold part. Colours come from the brand tokens through the classes l, s, p and g in app.css.

const sheet = (x, y, w, ht) => `<path class="p" d="M${x} ${y + 5}a5 5 0 0 1 5-5h${w - 21}l16 16v${ht - 21}a5 5 0 0 1-5 5H${x + 5}a5 5 0 0 1-5-5z"/><path class="l" d="M${x + w - 16} ${y}v11a5 5 0 0 0 5 5h11"/>`;
const lines = (x, y, ...w) => `<path class="l t" d="${w.map((n, i) => `M${x} ${y + i * 11}h${n}`).join('')}"/>`;
const ART = {
  job: sheet(42, 18, 62, 80) + lines(54, 48, 34, 38, 22) + '<circle class="g" cx="104" cy="74" r="17"/><path class="l" d="M116.500 86.500L130 100"/><path class="l t" d="M96 72a9 9 0 0 1 8-7"/>',
  sent: '<path class="p" d="M38 50l42-28 42 28v44a5 5 0 0 1-5 5H43a5 5 0 0 1-5-5z"/><path class="g" d="M52 26h56v38L80 82 52 64z"/><path class="l t" d="M63 40h34M63 51h22"/><path class="p" d="M38 50l42 29 42-29v44a5 5 0 0 1-5 5H43a5 5 0 0 1-5-5z"/><path class="l" d="M40 97l28-26M120 97L92 71"/>',
  exam: sheet(40, 16, 64, 84) + '<path class="l t" d="M52 46l4 4 7-8M52 64l4 4 7-8M71 47h20M71 65h20M53 83h24"/><path class="g" d="M126 34l9 9-38 40-13 4 4-13z"/><path class="l t" d="M119 41l9 9"/>',
  clear: '<path class="p" d="M34 66h26l7 12h26l7-12h26v28a6 6 0 0 1-6 6H40a6 6 0 0 1-6-6z"/><path class="l" d="M34 66l13-24h12M126 66l-13-24h-12"/><circle class="g" cx="80" cy="42" r="21"/><path class="l" d="M71 42l7 7 12-14"/>',
  leave: '<rect class="p" x="36" y="26" width="76" height="72" rx="6"/><path class="l" d="M36 46h76M55 18v15M93 18v15"/><path class="l t" d="M50 60h8M70 60h8M90 60h8M50 76h8"/><path class="g" d="M78 98c-4-24 16-40 48-38 1 30-18 48-41 42z"/><path class="l t" d="M74 108c10-18 22-28 38-36"/>',
  pay: sheet(36, 18, 62, 80) + lines(48, 46, 30, 36) + '<path class="l" d="M48 78h38"/><ellipse class="g" cx="110" cy="94" rx="21" ry="8"/><path class="g" d="M89 82v12c0 4.400 9.400 8 21 8s21-3.600 21-8V82"/><ellipse class="g" cx="110" cy="82" rx="21" ry="8"/><path class="g" d="M89 70v12c0 4.400 9.400 8 21 8s21-3.600 21-8V70"/><ellipse class="g" cx="110" cy="70" rx="21" ry="8"/>',
  people: '<circle class="p" cx="104" cy="44" r="13"/><path class="p" d="M80 98c0-22 8-33 24-33s24 11 24 33z"/><circle class="g" cx="66" cy="40" r="16"/><path class="g" d="M36 100c0-26 10-38 30-38s30 12 30 38z"/><path class="l t" d="M57 74l9 9 9-9"/>',
  sign: '<path class="l" d="M80 14v90M62 104h36"/><path class="g" d="M54 24h54l13 11-13 11H54z"/><path class="p" d="M106 56H52L39 67l13 11h54z"/><path class="l t" d="M64 35h30M62 67h30"/>',
  goal: '<path class="p" d="M22 102l34-42 18 20 16-16 48 38z"/><path class="l" d="M90 64V18"/><path class="g" d="M90 18c14-7 22 7 36 0v24c-14 7-22-7-36 0z"/><path class="l t" d="M47 71l9 6 8-6"/>',
  notice: '<path class="g" d="M52 80c8-6 6-18 7-29 1-13 10-21 21-21s20 8 21 21c1 11-1 23 7 29z"/><path class="l" d="M80 30v-9M42 80h76"/><path class="p" d="M70 80a10 10 0 0 0 20 0z"/><path class="l t" d="M36 44c1-9 5-16 11-21M124 44c-1-9-5-16-11-21"/>',
  policy: sheet(44, 16, 72, 86) + lines(58, 46, 40, 44, 30) + '<path class="l t" d="M58 88c5-8 8-8 8-1s5 5 9-2"/><path class="g" d="M96 90l-4 18 11-6 11 6-4-18z"/><circle class="g" cx="103" cy="82" r="12"/>',
  box: '<path class="p" d="M40 52l40 14 40-14v38l-40 15-40-15z"/><path class="l" d="M80 66v39"/><path class="p" d="M40 52l40 14-12 15-40-14zM120 52L80 66l12 15 40-14z"/><path class="g" d="M66 42a14 14 0 0 1 28 0c0 6-6 9-14 9s-14-3-14-9z"/>',
};
/** Decorative only: the words beside it carry the meaning, so screen readers skip it. */
export const art = (name) => `<svg class="art" viewBox="0 0 160 120" width="160" height="120" aria-hidden="true" focusable="false"><ellipse class="s" cx="80" cy="66" rx="70" ry="46"/>${ART[name] || ART.box}</svg>`;
