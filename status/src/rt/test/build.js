// Build times in the browser, with the real modules: ways to run the builder (worker, worker from text, main thread), static world, room of every floor that exists, top level with many moving things.
//   ?part=modes | static,top | rooms &q=high&radius=230&levels=L02,L05     Nothing is drawn (plain=1, no shadows).
import * as THREE from 'three';
import { createBuilder } from '../builder.js';
import { boot, aim } from './scene.js';
import { addWorld } from './world.js';

const sphere = n => { const g = new THREE.SphereGeometry(1, n * 2, n); return { position: g.attributes.position.array, index: new Uint32Array(g.index.array), uv: g.attributes.uv.array, material: 0 }; }, sleep = ms => new Promise(r => setTimeout(r, ms));
export async function run(Q) {
  Q.set('plain', '1'); Q.set('shadows', '0'); Q.set('ao', '0'); const log = {}, part = k => (Q.get('part') || 'modes,static,top,rooms').includes(k);
  if (part('modes')) { // the same hierarchy whatever way it was built
    const module = await WebAssembly.compileStreaming(fetch(new URL('../../../assets/rt/rt_wasm_bg.wasm', import.meta.url))); let first = null; log.modes = {};
    for (const only of ['worker', 'blob', 'main']) { const t = performance.now(), b = await createBuilder(module, { only }), start = performance.now() - t; await b.call('tables', { flags: new Uint8Array(512) }); const n = (await b.call('keep', { things: [['ball', [sphere(60)]]] })).out, { out, ms } = await b.call('build', { list: [{ key: 'ball' }] }); first ??= out; log.modes[only] = `${b.mode === only ? 'ok' : 'FELL BACK to ' + b.mode}, start ${start.toFixed(0)} ms, ${n} triangles in ${ms.toFixed(1)} ms, ${out.length === first.length && out.every((v, i) => v === first[i]) ? 'same cells' : 'DIFFERENT CELLS'}`; b.dispose(); }
  }
  if (!part('static') && !part('top') && !part('rooms')) return log;
  const { ctx, frame, idle, problems } = await boot(Q, ['pipeline', 'materials', 'sky', 'instancer', 'rt', 'building', ...(part('rooms') ? ['interiors'] : [])]), rt = ctx.rt, frames = [];
  if (part('static')) await addWorld(ctx, { radius: +(Q.get('radius') || 230), real: true });
  const settle = async () => { for (let i = 0; i < 6; i++) { const t = performance.now(); rt.update(); frames.push(performance.now() - t); await idle(); } }; aim(ctx, Q, 'air'); frame(); await idle(); await settle();
  log.static = { triangles: rt.stats.triangles, ms: rt.stats.ms.static, rows: rt.stats.rows, megabytes: +(rt.stats.textureBytes / 1048576).toFixed(1), copies: rt.stats.copies }; log.rooms = {};
  for (const id of part('rooms') ? (Q.get('levels') || 'L01,L02,L03,L05').split(',') : []) {
    const l = ctx.levels.levels.findIndex(q => q.id === id); ctx.store.set({ level: id }); ctx.building?.focus?.(id); ctx.camera.position.set(36, ctx.materials.uniforms.uLevelY.value[l] + 1.6, -12); ctx.camera.updateMatrixWorld(); await idle(); for (let i = 0; i < 40 && !(rt.stats.room === l && ctx.assets.pending === 0 && i > 4); i++) { rt.update(); await sleep(50); } await settle();
    log.rooms[id] = rt.stats.room === l ? `${rt.stats.triangles.room} triangles in ${rt.stats.ms.room} ms` : 'no room';
  }
  // --- top level with n moving things
  log.top = {}; const things = []; for (const n of part('top') ? [25, 50, 100] : []) {
    while (things.length < n) things.push(rt.addProxy({ boxes: [[0, .7, 0, 4.4, 1.2, 1.8, 'car_paint_white'], [0, 1.4, 0, 2.2, .5, 1.6, 'glass_car']] }, { at: [things.length * 3 - 120, 0, 30], moving: true })); await settle();
    const T = []; for (let k = 0; k < 120; k++) { things.forEach((h, i) => h.set(i * 3 - 120 + k * .1, 0, 30 + Math.sin(k + i), k, 1)); const t = performance.now(); rt.update(); T.push(performance.now() - t); } T.sort((a, b) => a - b); log.top[n] = `median ${T[60].toFixed(2)} ms, 95 % ${T[114].toFixed(2)} ms (${rt.stats.items} instances)`;
  }
  things.forEach(h => h.remove()); frames.sort((a, b) => a - b); log.stats = JSON.stringify(rt.stats); log.problems = problems.map(s => s.slice(0, 300)); return log;
}
