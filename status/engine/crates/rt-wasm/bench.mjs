// Speed and sanity of the browser module in node:  node bench.mjs <folder written by wasm.sh>
// 1. rays per second on the standard scene of `rt-bake bench`; 2. a small image of furniture through the public API.
import { readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
const dir = resolve(process.argv[2]), root = new URL('../../../', import.meta.url).pathname;
const m = await import(pathToFileURL(join(dir, 'rt_wasm.js')));
const wasm = m.initSync({ module: readFileSync(join(dir, 'rt_wasm_bg.wasm')) });
const cpu = () => { const c = process.cpuUsage(); return (c.user + c.system) / 1e6; }; // CPU time: holds on a busy machine
const time = f => { const t = cpu(); const r = f(); return [cpu() - t, r]; };

const [tb, b] = time(() => new m.Bench());
console.log(`${b.triangles()} triangles, scene, hierarchy and ray sets in ${tb.toFixed(1)} s, ${(wasm.memory.buffer.byteLength / 1e6).toFixed(0)} MB memory`);
const rates = ['primary', 'incoherent closest', 'sun shadow'].map((name, i) => {
  let best = 0, hits = 0;
  for (let k = 0; k < 4; k++) { const [t, h] = time(() => b.run(i)); best = Math.max(best, b.count(i) / t / 1e6); hits = h; }
  return `${name} ${best.toFixed(2)} (${(100 * hits / b.count(i)).toFixed(1)} % hit)`;
});
console.log('one thread, Mrays/s:  ' + rates.join('   '));
b.free();

const t = new m.Tracer(readFileSync(join(root, 'data/materials.json'), 'utf8'));
const glb = f => readFileSync(join(root, 'assets/furniture', f + '.glb'));
const have = new Set(readdirSync(join(root, 'assets/furniture')));
if (have.has('chair_task.glb') && have.has('desk_bench.glb')) {
  t.add_glb(glb('desk_bench'), 'desk', 'LOD0', new Float32Array());
  t.add_glb(glb('chair_task'), 'chair', 'LOD0', new Float32Array([-0.4, -0.85, 0, 20, 1, 0, 0.5, 0.85, 0, 170, 1, 0]));
  const [bt] = time(() => t.build(15.5));
  const [w, h, spp] = [160, 90, 16];
  t.set_camera([2.2, -2.6, 1.7], [0, 0, 0.5], 40, w, h);
  const [rt] = time(() => { for (let y = 0; y < h; y += 30) for (let x = 0; x < w; x += 32) t.render(x, y, x + 32, y + 30, 0, spp, 4); });
  const s = t.sums(); let mean = [0, 0, 0], bad = 0;
  for (let i = 0; i < w * h; i++) for (let c = 0; c < 3; c++) { const v = s[i * 16 + c] / s[i * 16 + 3]; if (!(v >= 0)) bad++; mean[c] += v / (w * h); }
  console.log(`furniture: ${t.stats().join(' / ')} (triangles / with instances / bytes / lamps), built in ${bt.toFixed(2)} s, ${(w * h * spp / rt / 1e6).toFixed(3)} Mpaths/s, mean ${mean.map(v => v.toFixed(4))} knt, ${bad} bad values`);
  console.log('cast down on the desk:', Array.from(t.cast([0.1, 0.1, 3], [0, 0, -1], 100)).map(v => +v.toFixed(3)).join(' '));
  if (process.argv[3]) writeFileSync(process.argv[3], Buffer.concat([Buffer.from(`P6\n${w} ${h}\n255\n`), Buffer.from(t.image(t.exposure(), true)).filter((_, i) => i % 4 < 3)]));
  if (bad) process.exitCode = 1;
}
