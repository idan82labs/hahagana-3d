// node src/core/test/coarse.mjs [options of glbs.mjs]: the coarse models of world/lib/coarse.js in Rust against JavaScript for the building, byte for byte, with the time of both
import { SRC, ctx, helper, models, raw, same, report } from './glbs.mjs';
const { mergeParts } = await import(SRC + 'render/mat_geometry.js'), { coarse, coarser, sourceOf } = await import(SRC + 'world/lib/coarse.js'), sums = {}; await helper(ctx); let k = 0;
for await (const { dir, name, parts } of models(process.argv.includes('--dirs') ? undefined : 'geo')) {
  const g = mergeParts(parts, { color: true }), n = g.index.count, t = [.025, .02, .016, .015][k++ % 4], from = k % 3 ? 0 : Math.floor(n / 9) * 3; if (n < 4500 * 3) continue;
  const src = sourceOf(g, from, new Set([1, 5, 9])), S = sums[dir] ??= { files: 0, triangles: 0, left: 0, JavaScript: 0, Rust: 0 }, runs = [[from, n], [0, Math.floor(n / 6) * 3]], best = async f => { let t = 1e9, r; for (let i = 0; i < 3; i++) { const t0 = performance.now(); r = await f(); t = Math.min(t, performance.now() - t0); } return [r, t]; }, all = it => { for (;;) { const r = it.next(); if (r.done) return r.value; } };
  const [a, ta] = await best(() => runs.map(([p, q]) => all(coarse({ ...src, index: src.index.subarray(0, q), from: p }, t)))), [b, tb] = await best(() => coarser(ctx, src, runs, t)); if (!b) throw new Error('no answer');
  a.forEach((g, i) => same(`${name} run ${i}`, raw(g), raw(b[i]))); S.files++; S.triangles += n / 3; S.left += a[0].index.count / 3; S.JavaScript += ta; S.Rust += tb;
}
report('coarse models', sums);
