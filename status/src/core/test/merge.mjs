// node src/core/test/merge.mjs [options of glbs.mjs]: mergeParts() of render/mat_geometry.js in Rust against JavaScript for every model of the site, byte for byte, with the time of both
import { SRC, core, models, raw, same, report } from './glbs.mjs';
const { mergeParts, mergeWith } = await import(SRC + 'render/mat_geometry.js'), sums = {};
for await (const { dir, name, parts: all } of models()) {
  if (all.length > 1) all[1].matrix.makeScale(-1, 1, 1.3).setPosition(1, 2, 3); // one that is mirrored
  const S = sums[dir] ??= { files: 0, parts: 0, vertices: 0, JavaScript: 0, Rust: 0 }, opts = { color: true, wind: dir === 'plants' }; S.files++;
  for (let i = 0; i < all.length; i += 40) {
    const parts = all.slice(i, i + 40), run = kern => { mergeWith(kern); let best = 1e9, g; for (let i = 0; i < 3; i++) { const t = performance.now(); g = mergeParts(parts, opts); best = Math.min(best, performance.now() - t); } return [raw(g), best]; }, [a, ta] = run(null), [b, tb] = run(core);
    S.JavaScript += ta; S.Rust += tb; S.parts += parts.length; S.vertices += a.position.length / 3; same(name, a, b);
  }
}
report('merged geometries', sums);
