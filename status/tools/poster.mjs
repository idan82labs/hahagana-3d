// The pictures behind the loading line: the opening view of index.html, drawn wider than any window shows it, so that the page can lay them exactly over the picture that comes (how: index.html). Upright from the fast version with rays, as
// phones have it on their best rung, lying from the full version of computers.
// usage: node tools/poster.mjs [--root DIR] [--only landscape|portrait] [--frames 24] [--fast] [--kb 180] [--keep DIR]      in software about a quarter of an hour each and up to 6 GB of memory; --fast: the lying one from the fast version, too
//        node tools/poster.mjs --from DIR [--kb 180]      compresses the pictures of --keep again
// Run it again when the house, its surroundings or the light of the opening view look different. release.mjs only notices when the camera or the hour is another one: check().
import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath } from 'node:url';
import { OWN, PAGE, ROOT as HERE, read } from './root.mjs'; import { serve } from './serve.mjs'; import { launch, args, watch } from './browser.mjs'; import { fromShot, unfitFov } from '../src/nav/rig.js';
const DIR = path.join(HERE, 'assets/poster'), NOTE = path.join(DIR, 'view.txt') /* not part of a release */, text = f => fs.readFileSync(path.join(HERE, f), 'utf8');

/** size in pixels; half: half the height that the picture shows, down: how far its middle lies below the middle of the opening view, both measured in half heights of that view in a window of 3:2 to 2:1. index.html has the same numbers.
 *  Wide enough for windows from 1:1 to 2.4:1 and from 1:1 to 9:21, with the bars that the interface puts on their edges */
export const PICTURES = { landscape: { size: [2112, 960], half: 1.1, down: .115 }, portrait: { size: [1232, 2096] /* a phone draws 2.6 million pixels at most */, half: 2.02, down: .17, fast: true } };
/** the view that the page opens with: { name, shot } */
export function opening() { const S = JSON.parse(text('data/shots.json')), name = read('data/building.json', {}).start || /shots\[Q\.get\('shot'\)\] \|\| shots\.(\w+)/.exec(text('src/main.js'))?.[1] || Object.keys(S).find(k => !k.startsWith('_')), s = S[name]; return { name, shot: s && Object.fromEntries(['eye', 'look', 'fov', 'pp', 'size', 'roll', 'time'].filter(k => s[k] !== undefined).map(k => [k, s[k]])) }; }
/** places whose position in the picture is noted for the tests: a corner of the roof and one inside */
const places = () => { if (OWN) return [[7.8, -.8, 40], [30, 10, 20]]; const { box: [a, b, c, d], top } = read('data/building.json', {}).extent || { box: [0, 0, 30, 20], top: 15 }; return [[a, b, top], [(a + c) / 2, (b + d) / 2, top / 2]]; };
/** what is wrong with the pictures that are there, a line each */
export function check() {
  const l = [], html = text('index.html'), now = opening(); let was = null; try { was = JSON.parse(fs.readFileSync(NOTE, 'utf8')); } catch { l.push('assets/poster/view.txt is missing'); }
  for (const [k, p] of Object.entries(PICTURES)) { if (!fs.existsSync(path.join(DIR, `${k}.webp`))) l.push(`assets/poster/${k}.webp is missing`); if (!html.includes(`${k}: [${p.size.join(' / ')}, ${p.half}, ${p.down}]`)) l.push(`index.html lays ${k}.webp differently from how it was drawn`); }
  if (was && JSON.stringify([was.name, was.shot]) !== JSON.stringify([now.name, now.shot])) l.push(`the opening view has changed since the pictures of ${was.made} were drawn: node tools/poster.mjs`); return l;
}

/** PNG → WebP of at most kb, as good as that allows */
const small = (p, png, kb) => p.evaluate(async ([src, max]) => {
  const i = new Image(); i.src = src; await i.decode(); const c = document.createElement('canvas'); c.width = i.naturalWidth; c.height = i.naturalHeight; c.getContext('2d').drawImage(i, 0, 0);
  const make = q => new Promise(ok => c.toBlob(ok, 'image/webp', q)); let lo = .3, hi = .95, best = null; for (let k = 0; k < 7; k++) { const q = (lo + hi) / 2, b = await make(q); if (b.size <= max) { best = [q, b]; lo = q; } else hi = q; } if (!best) throw new Error('too large');
  const r = new FileReader(); return new Promise(ok => { r.onload = () => ok([best[0], r.result.split(',')[1]]); r.readAsDataURL(best[1]); });
}, [`data:image/png;base64,${png.toString('base64')}`, kb * 1024]);

/** in the page: is everything there that belongs into the picture? Files, shaders (render/gate.js leaves out what has none yet: without this question there was no house in the picture), the light of the rooms, the rays */
const WHOLE = () => { const c = window.__STATUS; return !c.assets.pending && !(c.pipeline.waiting > 0) && c.materials?.lit !== false && (!c.wg || !!c.wg.rays?.passes.ready); };
const LACK = () => { const c = window.__STATUS; return JSON.stringify({ files: c.assets.pending, waiting: c.pipeline.waiting, missing: c.pipeline.gate?.missing?.slice(0, 8), light: c.materials?.lit, rays: c.wg ? !!c.wg.rays?.passes.ready : undefined, canvas: [c.canvas.width, c.canvas.height], rung: c.ladder?.rung?.id, level: c.wg?.rays?.level }); };

/** one picture → { png, points }. The full version stands still by itself (?frames=). The fast one runs in a small window with its best rung until everything is there, then in the real size, because only the ladder knows what belongs to that
 *  rung, and only its loop changes it; after that the loop is stopped */
async function draw({ port, name, shot, size: [w, h], half, down, fast, frames, say, plain = false /* the fast version with WebGL and without rays */ }) {
  const WG = ['--enable-unsafe-webgpu', '--use-webgpu-adapter=swiftshader', '--use-gl=angle', '--use-vulkan=swiftshader', '--enable-features=Vulkan,DefaultANGLEVulkan,VulkanFromANGLE', '--disable-vulkan-surface'], b = await launch(fast ? WG : []);
  try {
    const wide = 2 * Math.atan(half * Math.tan(fromShot(shot).view.fov * Math.PI / 360)) * 180 / Math.PI, p = await b.newPage({ viewport: fast ? { width: w / 4, height: h / 4 } : { width: w, height: h } }); watch(p);
    await p.goto(`http://127.0.0.1:${port}${PAGE}?${new URLSearchParams({ shot: name, ui: 0, ...(fast ? { lean: 1, wg: plain ? 0 : 2, rung: 99, fov: unfitFov(wide, w / h).toFixed(4) } : { lean: 0, q: 'ultra', frames: 1, fov: wide.toFixed(4) }) })}`, { waitUntil: 'load', timeout: 60000 });
    if (fast && !plain) { await p.waitForFunction(() => window.__STATUS?.wg?.rays || window.__FATAL, null, { timeout: 9e5, polling: 100 }); await p.evaluate(() => { const r = window.__STATUS?.wg?.rays; if (r) Object.defineProperty(r, 'budget', { get: () => 1e9, set() { /* the ladder sets it with every level */ } }); }); } // a slow card would take rays away
    await p.waitForFunction(() => window.__READY === true || window.__FATAL, null, { timeout: 36e5, polling: 250 }); const bad = await p.evaluate(() => window.__FATAL || window.__PROBLEMS.join(' | ')); if (bad) throw new Error(bad.slice(0, 600));
    const until = (f, arg, what) => p.waitForFunction(f, arg, { timeout: 9e5, polling: 500 }).catch(async () => { throw new Error(`${what}: ${await p.evaluate(LACK)}`); });
    if (fast) { await until(WHOLE, null, 'never complete in the small window'); say('loaded, small window'); await p.setViewportSize({ width: w, height: h }); await until(([w, h]) => { const c = window.__STATUS; return c.canvas.width === w && c.canvas.height === h && !c.ladder.waiting && (!c.wg || c.wg.rays.level === c.ladder.rung.extra.rays); }, [w, h], 'the canvas does not follow the window'); }
    await p.evaluate(() => { const c = window.__STATUS, G = c.G; let n = Math.max(100, G.uFrame.value + 1); c.renderer.setAnimationLoop(null); const cars = c.site?.traffic; if (cars) { cars.reset(); cars.hold = true; } G.uTime.value = Math.min(G.uTime.value, 1); /* the opening moment, however long the loading took */
      window.__draw = async (count, dt, read) => { for (let i = 0; i < count; i++) { G.uTime.value += dt; G.uDt.value = dt; G.uFrame.value = n++; c.renderer.info.reset(); c.renderScale = 1; for (const [q, m] of Object.entries(c.modules)) if (q !== 'pipeline') m.update?.(dt, c); c.camera.updateMatrixWorld(); G.uCamPos.value.copy(c.camera.position); c.pipeline.render(dt, c);
        c.wg?.submit(); if (read && i === count - 1) return c.canvas.toDataURL('image/png').split(',')[1]; if (c.wg) await c.wg.queue.onSubmittedWorkDone(); await new Promise(r => setTimeout(r)); } return ''; }; });
    say('loaded'); await p.evaluate(lower => window.__STATUS.nav.setInsets({ bottom: innerHeight * lower }, true), down / half);
    for (let k = 0, i = 0; k < 4; i++) { if (i > 200) throw new Error(`never complete: ${await p.evaluate(LACK)}`); await p.evaluate(() => window.__draw(1, 0)); await p.waitForTimeout(200); k = await p.evaluate(WHOLE) ? k + 1 : 0; } // no time passes until everything is there
    await p.evaluate(() => { const c = window.__STATUS; c.sky?.settle?.(); c.instancer.invalidate?.(); c.pipeline.history.reset(); }); say('complete');
    for (let i = 0; i < frames - 1; i++) { await p.evaluate(() => window.__draw(1, 1 / 60)); if (i % 6 === 5) say(`${i + 1} of ${frames}`); }
    return await p.evaluate(async P => { const c = window.__STATUS, png = await window.__draw(1, 1 / 60, true), what = { quality: c.quality.name, rung: c.ladder.rung?.id, rays: c.wg?.rays.level, less: c.wg?.rays.shed, share: c.wg?.rays.weight, waiting: c.pipeline.waiting, triangles: c.renderer.info.render.triangles, size: [c.canvas.width, c.canvas.height], problems: window.__PROBLEMS };
      return { png, what, points: P.map(q => { const s = c.nav.project(q); return [q, [+(s.x / innerWidth).toFixed(5), +(s.y / innerHeight).toFixed(5)]]; }) }; }, [shot.look, ...places()]);
  } finally { await b.close(); }
}

async function main() {
  const a = args(), only = a.only ? [a.only] : Object.keys(PICTURES), kb = +(a.kb || 180), now = opening(), { server, port } = await serve(0), t0 = Date.now(), T = () => `${((Date.now() - t0) / 1000).toFixed(0)} s`; let code = 0, b = null;
  let note = {}; try { note = JSON.parse(fs.readFileSync(NOTE, 'utf8')); } catch { /* the first time */ } if (JSON.stringify([note.name, note.shot]) !== JSON.stringify([now.name, now.shot])) note = { ...now };
  try {
    for (const k of only) {
      const { size, half, down, fast = !!a.fast } = PICTURES[k]; let png;
      if (a.from) png = fs.readFileSync(path.join(a.from, `${k}.png`)); else {
        const o = { port, ...now, size, half, down, fast, frames: +(a.frames || 24), say: s => console.log(T(), k, s) }, r = await draw(o).catch(e => { if (!fast) throw e; console.log(T(), k, `once more with WebGL, because of: ${String(e?.message || e).slice(0, 300)}`); return draw({ ...o, plain: true }); }); console.log(T(), k, JSON.stringify(r.what)); png = Buffer.from(r.png, 'base64'); if (a.keep) { fs.mkdirSync(a.keep, { recursive: true }); fs.writeFileSync(path.join(a.keep, `${k}.png`), png); }
        if (r.what.size.join() !== size.join()) throw new Error('another size than asked for'); note[k] = { size, half, down, from: fast ? 'fast version' : 'full version', points: r.points /* places in the building's frame and where they lie in the picture, 0 to 1: for the tests */ }; note.made = new Date().toISOString().slice(0, 10);
      }
      b = await launch(); const p = await b.newPage(), [q, data] = await small(p, png, kb); await b.close(); b = null; fs.mkdirSync(DIR, { recursive: true }); fs.writeFileSync(path.join(DIR, `${k}.webp`), Buffer.from(data, 'base64')); fs.writeFileSync(NOTE, JSON.stringify(note, null, 1) + '\n');
      console.log(T(), `${k}.webp, ${(data.length * .75 / 1024).toFixed(0)} KB, quality ${q.toFixed(2)}`);
    }
  } catch (e) { console.error(T(), String(e?.stack || e).slice(0, 900)); code = 1; } finally { await b?.close(); server.close(); } process.exit(code);
}
if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) await main();
