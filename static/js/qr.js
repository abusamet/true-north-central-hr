// Small QR encoder (byte mode, error level M, versions 1-10). Draws an SVG path; nothing is sent anywhere.
const EC = [10, 16, 26, 18, 24, 16, 18, 22, 22, 26], BLOCKS = [[1, 16], [1, 28], [1, 44], [2, 32], [2, 43], [4, 27], [4, 31], [2, 38, 2, 39], [3, 36, 2, 37], [4, 43, 1, 44]];
const ALIGN = [[], [6, 18], [6, 22], [6, 26], [6, 30], [6, 34], [6, 22, 38], [6, 24, 42], [6, 26, 46], [6, 28, 50]];
const EXP = [], LOG = []; for (let i = 0, x = 1; i < 255; i++) { EXP[i] = x; LOG[x] = i; x = x & 128 ? (x << 1) ^ 285 : x << 1; }
const mul = (a, b) => (a && b ? EXP[(LOG[a] + LOG[b]) % 255] : 0);
function remainder(data, n) {
  let g = [1]; for (let i = 0; i < n; i++) { const m = [...g, 0]; g.forEach((c, j) => { m[j + 1] ^= mul(c, EXP[i]); }); g = m; }
  const r = [...data, ...Array(n).fill(0)]; for (let i = 0; i < data.length; i++) { const f = r[i]; if (f) for (let j = 0; j <= n; j++) r[i + j] ^= mul(g[j], f); }
  return r.slice(data.length);
}
const bch = (v, poly, n) => { let d = v << n; const top = poly.toString(2).length; while (d.toString(2).length >= top && d) d ^= poly << (d.toString(2).length - top); return (v << n) | d; };
const MASK = [(r, c) => (r + c) % 2, (r) => r % 2, (r, c) => c % 3, (r, c) => (r + c) % 3, (r, c) => (Math.floor(r / 2) + Math.floor(c / 3)) % 2, (r, c) => ((r * c) % 2) + ((r * c) % 3), (r, c) => (((r * c) % 2) + ((r * c) % 3)) % 2, (r, c) => (((r + c) % 2) + ((r * c) % 3)) % 2];

export function qrMatrix(text) {
  const bytes = [...new TextEncoder().encode(text)];
  const v = BLOCKS.findIndex((b, i) => b.reduce((a, x, j) => (j % 2 ? a + b[j - 1] * x : a), 0) >= bytes.length + (i > 8 ? 3 : 2)) + 1;
  if (!v) throw new Error('Text is too long for a QR code');
  const spec = BLOCKS[v - 1], total = spec.reduce((a, x, j) => (j % 2 ? a + spec[j - 1] * x : a), 0);
  let bits = '0100' + bytes.length.toString(2).padStart(v > 9 ? 16 : 8, '0') + bytes.map((b) => b.toString(2).padStart(8, '0')).join('') + '0000';
  bits = bits.slice(0, total * 8); bits = bits.padEnd(Math.ceil(bits.length / 8) * 8, '0');
  const words = bits.match(/.{8}/g).map((b) => parseInt(b, 2)); for (let i = 0; words.length < total; i++) words.push(i % 2 ? 17 : 236);
  const blocks = []; let at = 0; for (let k = 0; k < spec.length; k += 2) for (let i = 0; i < spec[k]; i++) { const d = words.slice(at, (at += spec[k + 1])); blocks.push([d, remainder(d, EC[v - 1])]); }
  const out = []; for (const part of [0, 1]) for (let i = 0; i < Math.max(...blocks.map((b) => b[part].length)); i++) blocks.forEach((b) => { if (i < b[part].length) out.push(b[part][i]); });
  const stream = out.map((b) => b.toString(2).padStart(8, '0')).join('') + '0000000';
  const n = v * 4 + 17, m = Array.from({ length: n }, () => Array(n).fill(null)), put = (r, c, x) => { if (r >= 0 && c >= 0 && r < n && c < n) m[r][c] = x ? 1 : 0; };
  for (const [r0, c0] of [[0, 0], [0, n - 7], [n - 7, 0]]) for (let r = -1; r < 8; r++) for (let c = -1; c < 8; c++) put(r0 + r, c0 + c, r >= 0 && r < 7 && c >= 0 && c < 7 && (r % 6 === 0 || c % 6 === 0 || (r > 1 && r < 5 && c > 1 && c < 5)));
  for (const r0 of ALIGN[v - 1]) for (const c0 of ALIGN[v - 1]) if (m[r0][c0] === null) for (let r = -2; r < 3; r++) for (let c = -2; c < 3; c++) put(r0 + r, c0 + c, Math.max(Math.abs(r), Math.abs(c)) !== 1);
  for (let i = 8; i < n - 8; i++) { m[6][i] ??= i % 2 ? 0 : 1; m[i][6] ??= i % 2 ? 0 : 1; }
  const format = (g, mask) => { const f = bch(mask, 0b10100110111, 10) ^ 0b101010000010010; for (let i = 0; i < 15; i++) { const b = (f >> i) & 1; g[i < 6 ? i : i < 8 ? i + 1 : n - 15 + i][8] = b; g[8][i < 8 ? n - 1 - i : i < 9 ? 7 : 14 - i] = b; } g[n - 8][8] = 1; };
  format(m, 0); if (v > 6) { const w = bch(v, 0b1111100100101, 12); for (let i = 0; i < 18; i++) { const b = (w >> i) & 1; m[Math.floor(i / 3)][(i % 3) + n - 11] = b; m[(i % 3) + n - 11][Math.floor(i / 3)] = b; } }
  const free = m.map((r) => r.map((x) => x === null)); let k = 0;
  for (let c = n - 1, up = true; c > 0; c -= 2, up = !up) { if (c === 6) c--; for (let i = 0; i < n; i++) { const r = up ? n - 1 - i : i; for (const d of [c, c - 1]) if (free[r][d]) m[r][d] = +(stream[k++] || 0); } }
  let best = null, low = Infinity;
  MASK.forEach((f, id) => { const g = m.map((r, y) => r.map((x, z) => (free[y][z] && f(y, z) === 0 ? x ^ 1 : x))); format(g, id); const s = penalty(g); if (s < low) { low = s; best = g; } });
  return best;
}
function penalty(g) {
  const n = g.length; let s = 0, dark = 0;
  for (const flip of [0, 1]) for (let r = 0; r < n; r++) { let run = 1, line = ''; for (let c = 0; c < n; c++) { const x = flip ? g[c][r] : g[r][c]; line += x; if (c && x === +line[c - 1]) run++; else run = 1; if (run === 5) s += 3; else if (run > 5) s++; } s += (line.match(/(?=10111010000|00001011101)/g) || []).length * 40; }
  for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) { dark += g[r][c]; if (r && c && g[r][c] === g[r - 1][c] && g[r][c] === g[r][c - 1] && g[r][c] === g[r - 1][c - 1]) s += 3; }
  return s + Math.floor(Math.abs((dark * 20) / (n * n) - 10)) * 10;
}
export function qrSvg(text) {
  const m = qrMatrix(text), n = m.length + 8; let d = '';
  m.forEach((r, y) => r.forEach((x, c) => { if (x) d += `M${c + 4} ${y + 4}h1v1h-1z`; }));
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${n} ${n}" role="img" aria-label="QR code" shape-rendering="crispEdges"><path style="fill:var(--tn-paper)" d="M0 0h${n}v${n}H0z"/><path style="fill:var(--tn-ink)" d="${d}"/></svg>`;
}
