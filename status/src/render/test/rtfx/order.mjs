// Which pixel of a ray cell comes when (order() in rtfx_density.js): do all pixels of a cell see the same sub-pixel places, so that edges in mirrors have no teeth? node src/render/test/rtfx/order.mjs [v]
const { order } = await import(process.env.DENSITY || '../../rtfx_density.js'), verbose = process.argv[2] === 'v'; let bad = 0; const check = (ok, ...what) => { if (!ok) bad++; if (!ok || verbose) console.log(ok ? 'ok  ' : 'BAD ', ...what); };
/** the shift of the picture within a pixel, as in taa.js and pipeline.js: a resting view repeats after 64 pictures, a moving one after `phases` */
const halton = (i, b) => { let f = 1, r = 0; while (i) { f /= b; r += f * (i % b); i = Math.floor(i / b); } return r; }, place = i => [halton(i + 1, 2) - .5, halton(i + 1, 3) - .5];
/** pictures first … first + count - 1 of a cell: largest and mean difference between its pixels in the share they see of an edge, over 8 directions and all places of the edge */
function teeth(bits, seen) {
  const m = 1 << bits, own = Array.from({ length: m }, () => []); seen.forEach(([who, i]) => own[who].push(place(i))); if (own.some(o => !o.length)) return { mean: 1, worst: 1 }; let sum = 0, n = 0, worst = 0;
  for (let d = 0; d < 8; d++) { const c = Math.cos(d * Math.PI / 8), s = Math.sin(d * Math.PI / 8), P = own.map(o => o.map(([x, y]) => x * c + y * s));
    for (let e = -.65; e < .66; e += .05) { const f = P.map(o => o.filter(v => v < e).length / o.length), a = f.reduce((x, y) => x + y) / m; for (const v of f) { sum += (v - a) ** 2; n++; } worst = Math.max(worst, Math.max(...f) - Math.min(...f)); } }
  return { mean: Math.sqrt(sum / n), worst };
}
for (const [bits, limits] of [[1, { 24: .055, 48: .035, 64: .025, 128: 1e-9 }], [2, { 24: .09, 48: .06, 64: .045, 128: .03, 256: 1e-9 }], [3, { 48: .1, 64: .075, 128: .045, 512: 1e-9 }]]) {
  const m = 1 << bits; let late = 0; for (let k = 0; k < 64; k++) { const s = new Set(), r = new Set(); for (let t = Math.max(1, k * m); t < (k + 1) * m; t++) { const [at, round] = order(bits, 500 + t, t); s.add(at); r.add(round); } if (s.size !== m - (k ? 0 : 1) || r.size !== 1) late++; } check(!late, `cells of ${m}: every block of ${m} pictures holds every pixel once`, late);
  for (const [n, limit] of Object.entries(limits)) { const t = teeth(bits, Array.from({ length: +n }, (_, i) => [order(bits, 77 + i, 1 + i)[0], (1 + i) % 64])); check(t.mean <= limit, `cells of ${m} at rest, ${n} pictures: difference ${t.mean.toFixed(4)}, largest ${t.worst.toFixed(3)}`); }
  for (const phases of [8, 16, 32]) { let w = 0; for (let first = 0; first < 256; first += 13) w = Math.max(w, teeth(bits, Array.from({ length: 48 }, (_, i) => [order(bits, first + i, 0)[0], (first + i) % phases])).mean); check(w < .17, `cells of ${m} while the view moves (${phases} places), 48 pictures: difference up to ${w.toFixed(4)}`); }
  let gap = 0; const last = []; for (let n = 0; n < 4096; n++) { const p = order(bits, n, 0)[0]; if (last[p] !== undefined) gap = Math.max(gap, n - last[p]); last[p] = n; } check(gap <= m + (bits === 3 ? 3 : 1), `cells of ${m} while the view moves: a pixel waits at most ${gap} pictures`);
}
check([0, 4].every(b => { const s = new Set(); for (let n = 32; n < 32 + (1 << b); n++) s.add(order(b, n, n)[0]); return s.size === 1 << b; }), 'cells of 1 and 16 go round');
console.log(bad ? `${bad} FAILED` : 'order: ok'); process.exit(bad ? 1 : 0);
