// Rebuild the PNG app icons and the share picture. Needs Node with Playwright: node scripts/build_images.js
// The icon is a plain "TN" lettermark until the owner's logo file is supplied. Nothing here draws a logo.
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), at = (p) => path.join(root, 'static', p), font = (f) => 'data:font/woff2;base64,' + fs.readFileSync(at('fonts/' + f)).toString('base64');
(async () => {
  const b = await chromium.launch(), svg = fs.readFileSync(at('icons/icon.svg'), 'utf8'), css = fs.readFileSync(at('css/tokens.css'), 'utf8');
  for (const n of [180, 192, 512]) {
    const p = await b.newPage({ viewport: { width: n, height: n } });
    // square corners: phones cut their own shape out of the icon
    await p.setContent(`<style>*{margin:0}svg{display:block;width:${n}px;height:${n}px}</style>${svg.replace(/rx="\d+"/, '')}`);
    await p.screenshot({ path: at(`icons/icon-${n}.png`) }); await p.close();
  }
  const p = await b.newPage({ viewport: { width: 1200, height: 630 } });
  await p.setContent(`<html data-theme="light"><style>${css}@font-face{font-family:Sora;src:url(${font('sora.woff2')});font-weight:100 800}@font-face{font-family:Inter;src:url(${font('inter.woff2')});font-weight:100 900}@font-face{font-family:Bn;src:url(${font('noto-sans-bengali.woff2')});font-weight:400 700}
   *{margin:0;box-sizing:border-box}body{width:1200px;height:630px;padding:88px 92px;display:flex;flex-direction:column;justify-content:space-between;color:var(--tn-text-on-chrome-strong);background:radial-gradient(50% 80% at 92% 8%,var(--tn-glow-accent),transparent 70%),radial-gradient(40% 60% at 60% 110%,var(--tn-glow-highlight),transparent 70%),var(--tn-bg-chrome)}
   .n{font:800 30px Sora;letter-spacing:.04em}.n span{color:var(--tn-accent-on-chrome)}h1{font:700 74px/1.12 Sora;letter-spacing:-.03em;max-width:980px}p{font:500 32px/1.6 Inter,Bn;color:var(--tn-text-on-chrome-muted)}</style>
   <body><div class="n">TRUE NORTH <span>CENTRAL HR</span></div><h1>Every hire, every workday, every payslip.</h1><p>নিয়োগ থেকে বেতন, সব কিছুর হিসাব এক জায়গায়।</p></body></html>`);
  await p.evaluate(() => document.fonts.ready); await p.screenshot({ path: at('icons/og.png') }); await b.close();
})();
