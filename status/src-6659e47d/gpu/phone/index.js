// ctx.gpu on phones that draw with WebGPU (ctx.wg): when the view rests, the picture is traced path by path on the same graphics card, comes in softly over the drawn one and goes on refining until it is finished; then nothing more is done
// and the card cools. Any movement: back to the drawn picture at once, which takes over from the traced one within a few frames. Interface as in ../index.js (computers). Who gets it, and where: ../gate.js, which loads this file when the time has come.
// Exposure, white balance, glare and display transform stay those of the pipeline.
// How: light is traced and smoothed with half the pixels of the screen in each direction, in sweeps with more and more paths. After each one the picture on the screen changes softly to the new one, in which the drawn picture stands wherever the
// traced one is not certain yet, and the fine detail (stage.js). The pictures of the materials are those of the renderer (borrow.js).
// Order of a visit: kernels (one after the other, only while the view rests: Safari compiles them on the thread that draws) and at the same time the scene (builder.js in a thread that ends afterwards) -> tracing in short slices, at most two under way.
// Nothing here ever waits for the graphics card. Memory: about 130 MB on the card while a scene is there; it goes after a minute in motion, when the page is hidden, when the ladder goes down or a pause has another reason.
import { G } from '../../render/globals.js';
import * as guard from '../../core/guard.js';
import { collect, plainSource, dimmers, tints } from './photo_scene.js';
import { skyOnCard } from './sky.js';
import { createBorrow, sharedOf } from './borrow.js';
import { compile } from './tracer.js';
import { compileFilm } from './film.js';
import { createEngine } from './engine.js';
import { createScene } from './scene.js';
import { ledger } from './device.js';
import { thread } from './threads.js';
import { createStageLite, noiseOf } from './stage.js';
import { terms } from '../gate.js';

const MB = 1048576, KEEP = 6e4, WASM = 'assets/rt-a1c738ce/phone/rt_gpu_bg.wasm', BUILDER = new URL('./builder.js', import.meta.url), SHAPE = ['level', 'office', 'layouts', 'palettes', 'cutaway', 'explode', 'weather', 'quality'];
/** triangles, lamps, edge: of the scene; part: share of the screen's width; counts: paths per pixel of the sweeps, first: number of sweeps before it is shown; slice: ms per submission; far: pictures of the far view that are averaged */
const LIKE = { triangles: 8e5, lamps: 32768, edge: 3, sky: 2048, lamp: 64, cells: 1 << 18, slots: 32768, rows: 512, part: .5, counts: [2, 4, 8, 16, 32], first: 2, slice: 12, far: 12 }; // first >= 2: the sweep before says how much is chance
const halton = (i, b) => { let f = 1, r = 0; while (i > 0) { f /= b; r += f * (i % b); i = Math.floor(i / b); } return r; }, now = () => performance.now(), wait = ms => new Promise(r => setTimeout(r, ms));

/** T: terms(ctx) of ../gate.js */
export async function create(ctx, T = terms(ctx)) {
  const { renderer, camera, store, pipeline: P, params, wg } = ctx, { device } = wg, canvas = renderer.domElement, { forced } = T, rush = params?.get('gpurush') === '1' /* tests on machines with a frame every few seconds: nothing waits for the next one */, num = (k, d) => +(params?.get(k) ?? d), like = { ...LIKE, part: num('gpupart', LIKE.part), slice: num('gpuslice', LIKE.slice), first: num('gpufirst', LIKE.first), slots: num('gpuslots', LIKE.slots), triangles: num('gputri', LIKE.triangles), counts: params?.get('gpucounts')?.split(',').map(Number) || LIKE.counts };
  const self = { state: 'waiting', reason: '', info: { description: 'WebGPU', shared: true }, progress: { spp: 0, target: 0 }, stats: {}, enabled: true, rest: 1500, /** ms: the first picture, those after it */ fade: 900, change: 500, limit: .25, meter: params?.get('exposure') ? 0 : .35, detail: 1 };
  if (T.never) { self.state = 'none'; self.reason = T.never; return self; }
  const mem = ledger(device), draw = P.render, stage = createStageLite(ctx); let borrow = null, shade = null, engine = null, world = null, loading = null, crew = null, job = null, locked = null, last = null, rested = now(), frames = 0, used = 0, calmly = false, turns = [], keys = 0, looked = 0, seen = '', textures = -1;
  // crew: thread that builds, world: { scene, … } on the card, loading: the same while it is being made, job: the picture in the making or on the screen, turns: who waits for the next frame, calmly: the view rests
  P.render = (dt, c) => { const h = P.hold; if (job && dt === 0) P.hold = false; try { draw.call(P, dt, c); } finally { P.hold = h; } }; // while paths are traced the canvas keeps its picture (P.hold). dt = 0: somebody wants one now, to save it

  // ---------------------------------------------------------------- not now, not here
  const pause = v => (self.enabled ? T.pause(eyeOf(v)) : 'switched off'), storey = v => T.storey(eyeOf(v));
  /** core/guard.js notes what a visit was doing when it broke off */ let told = false; const tell = on => { if (on === told) return; told = on; guard.step(`${store.get('level') || 'outside'}${on ? ' / paths' : ''}`); };

  // ---------------------------------------------------------------- what is there, and has it changed?
  const viewNow = () => { camera.updateMatrixWorld(); return { world: Array.from(camera.matrixWorld.elements), proj: Array.from(camera.projectionMatrix.elements) }; }, eyeOf = v => v.world.slice(12, 15), away = (v, w) => Math.hypot(...eyeOf(v).map((x, i) => x - w.eye[i]));
  /** limits: 4 mm, 1/50 degree */ const moved = (a, b) => Math.hypot(a.world[12] - b.world[12], a.world[13] - b.world[13], a.world[14] - b.world[14]) > .004 || [0, 1, 2, 4, 5, 6, 8, 9, 10].some(i => Math.abs(a.world[i] - b.world[i]) > 3.5e-4) || [0, 5, 8, 9].some(i => Math.abs(a.proj[i] - b.proj[i]) > 1e-3);
  const things = () => { let n = 0; for (const a of ctx.instancer?.assets?.values() || []) if (a.state === 'ready') n++; return [n, ctx.site?.parts?.size || 0, ctx.far ? 1 : 0]; }, shape = () => JSON.stringify([...SHAPE.map(k => store.get(k)), things()]);
  const lampsOf = () => { const d = G.uOfficeTex.value.image.data, t = ctx.materials?.uniforms?.uOffData?.value?.image; return { lamps: [...G.uLampA.value.toArray(), ...G.uLampB.value.toArray()], dim: dimmers(d), tint: t ? tints({ data: t.data, wide: t.width * 4 }, d.length / 4) : [] }; };
  const light = () => [...G.uSunDir.value.toArray(), ...G.uSunE.value.toArray(), ...G.uLampA.value.toArray(), ...G.uLampB.value.toArray()].map(x => x.toPrecision(3)).join() + G.uOfficeTex.value.image.data.filter((_, i) => (i & 3) === 1).join('');
  /** nothing begins before house, rooms, people and surroundings are there; after a minute without them it begins all the same */
  let there = 0; const arrived = () => { if (!there) { there = 1; Promise.race([Promise.all([ctx.building?.complete, ctx.interiors?.complete, ctx.site?.ready, ctx.people?.ready, ctx.far?.ready].map(p => Promise.resolve(p).catch(() => {}))), wait(6e4)]).then(() => { there = 2; }); } return there > 1; };
  let ev = 0, since = 0; /** has the exposure arrived? Nobody waits longer than eight seconds for it */ const settled = t => { const e = Math.log2(G.uExposure.value); if (Math.abs(e - ev) > .01) { ev = e; since = t; } return t - since > 400 || t - rested > 8000; };
  const fits = v => world && world.shape === shape() && world.light === light() && world.storey === storey(v) && away(v, world) < world.reach;

  // ---------------------------------------------------------------- scene
  /** the next frame at which the view rests; check: does anybody still want this? */ const quiet = async check => { if (rush) { await wait(0); check?.(); return; } do { await new Promise(r => turns.push(r)); check?.(); } while (!calmly); };
  /** all kernels, one after the other, with some frames in between */
  function shaders() {
    return (shade ||= (async () => { const each = {}, t = now(), pause = async (k, ms) => { each[k] = Math.round(ms); for (let i = 0; i < 3; i++) await quiet(); }; await quiet(); const { shared } = borrow, kernels = await compile(device, { shared, pause }), pipes = await compileFilm(device, { shared, pause }); await quiet(); const t1 = now(); await wg.layer.prepare({ lanes: 1, calm: () => true, rank: p => (/^sky:(pt:|photo$)/.test(p.name) ? 0 : -1) }); each.passes = Math.round(now() - t1); self.stats.shaders = { all: Math.round(now() - t), ...each }; return { kernels, pipes }; })().catch(e => { shade = null; throw e; })); }
  let module = null; const binary = () => (module ||= ctx.assets.bin(WASM).then(b => WebAssembly.compile(b)).catch(e => { module = null; throw e; }));
  async function load(v) {
    const w = loading = { shape: shape(), light: light(), eye: eyeOf(v), storey: storey(v), reach: 3 }, t0 = now(), times = {}, mark = k => { times[k] = Math.round(now() - t0); }, gone = { away: true }, same = () => { if (loading !== w || w.shape !== shape() || pause(viewNow()) || away(viewNow(), w) > w.reach || document.hidden) { w.over = true /* the thread makes another error of it on the way back */; throw gone; } }; if (w.storey < 0) w.reach = Math.max(4, .12 * Math.hypot(...w.eye));
    drop(); self.state = 'loading'; tell(true); let S = null, B = null, scene = null, sky = null; const rest = () => quiet(same);
    try {
      borrow ||= createBorrow(ctx, sharedOf(wg.limits)); while (!borrow.ready) await rest(); const ready = shaders(); ready.catch(() => {}); const code = binary(); code.catch(() => {});
      const y = Math.min(1, Math.max(0, ((G.uSkySun?.value.y ?? 1) - .0523) / .2897)), about = { pane: y * y * (3 - 2 * y), sunDir: G.uSunDir.value.toArray(), sunE: G.uSunE.value.toArray() }; sky = await skyOnCard(ctx, { w: like.sky, lamp: like.lamp, pause: rest }); mark('sky');
      const { kernels, pipes } = await ready; same(); mark('kernels'); scene = createScene({ device, mem, layouts: kernels.layouts, breathe: rest }, { sky, triangles: like.triangles * 1.3, borrow }); S = collect(ctx); mark('collect');
      const ask = { mesh: async q => { if (!calmly) await rest(); return S.mesh(q.i, q.start, q.count); }, range: async q => { if (!calmly) await rest(); return S.range(q); }, piece: async q => { same(); await scene.put(q.i, q.at, q.bytes); }, sets: q => borrow.places(q.sets, q.materials) };
      B = crew = await thread(BUILDER, 'build', m => { if (m.op === 'broken') console.warn('path tracer:', m.reason); }, ask); await B.call('init', { module: await code }); same(); mark('thread');
      const h = Math.round(canvas.height * like.part), { head, stats } = await B.call('make', { source: plainSource(S), view: { ...v, height: h }, options: { triangles: like.triangles, around: true, moving: true, app: true }, limits: { lamps: like.lamps, edge: like.edge }, ahead: 6 }); mark('build'); same();
      scene.know(head); await scene.trim(); same(); const only = sky.only, r = await B.call('light', { ...lampsOf(), sky: { w: sky.w, h: sky.h, lamp: sky.lamp, scale: sky.scale, only } }, [only.buffer]); same(); await scene.light({ sky: { ...sky, ...about }, data: r.data, layout: r.layout, lamps: r.lamps, mirrors: stats.mirrors }); mark('light'); same();
      engine ||= createEngine({ device, mem, kernels, pipes, cells: like.cells, slots: like.slots, rows: like.rows, up: true }); engine.use(scene); w.scene = scene; for (const _ of engine.warm(Math.round(canvas.width * like.part), h)) await rest(); mark('first use'); world = w; scene = null; used = now(); Object.assign(self.stats, { scene: { ...head.stats, ...stats }, memory: mem.bytes, pictures: stage.bytes, parts: Object.fromEntries(mem.parts.map(([k, b]) => [k, +(b / MB).toFixed(1)])), times, read: S.reader?.stats });
    } catch (e) { const wanted = e !== gone && !w.over; if (wanted && loading === w) throw e; if (wanted) console.info('path tracer: scene given up,', String(e?.message || e).slice(0, 200)); } finally { B?.dispose(); if (crew === B) crew = null; S?.dispose(); sky?.drop(); if (scene) { engine?.dispose(); engine = null; scene.dispose(); } if (loading === w) loading = null; if (self.state === 'loading') self.state = 'ready'; if (!loading) tell(false); }
  }
  /** gives the memory back; the kernels stay */
  function drop() { leave(); engine?.dispose(); engine = null; world?.scene.dispose(); world = null; stage.release(); self.stats.memory = mem.bytes; }
  function fail(e) { console.warn('path tracer:', String(e?.stack || e).slice(0, 600)); loading = null; crew?.dispose(); crew = null; try { drop(); } catch { /* the card is gone */ } self.state = 'failed'; self.reason = String(e?.message || e).split('\n')[0].slice(0, 200); tell(false); }

  // ---------------------------------------------------------------- the picture
  function lock(on) { const S = P.exposure?.settings; if (!S) return; if (on && !locked) { const e = Math.log2(G.uExposure.value) - (+store.get('ev') || 0); locked = { min: S.min, max: S.max }; S.min = S.max = e; } else if (!on && locked) { S.min = locked.min; S.max = locked.max; locked = null; } }
  /** seen from a room the view outside is held back (render/exposure.js): done here where the paths know what is outside */
  const pull = () => (G.uPull?.value < 1 ? { pull: G.uPull.value, hull: G.uHull.value.flatMap(v => [v.x, v.y, v.z, 0]), notch: G.uNotch.value.flatMap(v => v.toArray()) } : { pull: 1 });
  function begin(v) {
    const O = P.targets.output, W = O.width, H = O.height, w = Math.round(W * like.part), h = Math.round(H * like.part), e = G.uExposure.value; lock(true); stage.size(W, H, w, h); stage.capture(O.texture);
    const j = job = { key: ++keys, view: { ...v, w, h, aperture: 0, focus: 10 }, t: now(), exposure: e, dark: .02 / e, gain: 1, shots: 0, /** sweeps that are composed */ sweep: 0, steps: null, judged: null, asked: false, /** start of the change to the newest picture, how far it is */ from: 0, f: 1, shown: 0, done: false }; P.hold = true; self.state = 'tracing'; self.progress = { spp: 0, target: like.counts.reduce((a, b) => a + b, 0) };
    tell(true); j.run = engine.start(j.view, { counts: like.counts, exposure: e, pull: pull(), split: true }); pump(j).catch(fail);
  }
  /** sends slices as long as this picture is wanted; the promise of a slice returns when there is room for the next */
  async function pump(j) { while (job === j) { if (wg.textures !== textures) { textures = wg.textures; world.scene.renew(); } if (!await engine.slice(j.f < 1 ? like.slice / 2 : like.slice)) break; await null; } }
  /** one more picture of the far view; what stands there is as bright as it is, the pane is worked out by the paths */
  function afar(j) { const q = G.uPane.value, was = q.clone(), x = halton(j.shots + 1, 2) - .5, y = halton(j.shots + 1, 3) - .5; q.set(1, 1, 1, 1); let t = null; try { t = P.far(x, y); } finally { q.copy(was); } if (t) stage.far(t, x, y); j.shots++; }
  const compose = (j, again = false) => { const c = like.counts; j.steps = stage.compose(j.run.texture, { gain: j.gain, dark: j.dark, paths: j.run.sweeps.sums[j.sweep - 1], change: noiseOf(c, j.sweep - 1), again, only: j.sweep < Math.min(like.first, c.length) }); };
  /** one more step of the change to the newest picture */
  function show(j, t) {
    const T = P.targets, x = Math.min(1, Math.max(.02, (t - j.from) / (j.shown ? self.change : self.fade))), f = x * x * (3 - 2 * x); if (!j.source) { stage.hand(T.output.texture, T.history, 6); j.source = { width: T.history.width, height: T.history.height }; } j.source.texture = T.history.texture;
    stage.show(T.output.texture, T.history, { a: x >= 1 ? 1 : (f - j.f) / (1 - j.f), dark: j.dark, detail: self.detail }); j.f = x >= 1 ? 1 : f; P.source = j.source; P.sourceHeld = true; P.render(0, ctx);
  }
  async function judge(j) { const r = await stage.meter(j.exposure, self.meter || .01); if (job === j) j.judged = r; }
  /** once per frame while there is a picture in the making or on the screen: pictures of the far view, then for every sweep that is finished its picture, a few passes per frame, and the change to it */
  function work(j, t) {
    if (j.shots < like.far) { afar(j); return; } const r = j.run, first = Math.min(like.first, like.counts.length);
    if (j.steps) { // its picture is being made
      for (let i = 0; i < 2 && j.steps; i++) if (j.steps.next().done) j.steps = null; if (j.steps || j.sweep < first) return; if (!j.asked) { j.asked = true; judge(j).catch(fail); return; } j.from = t; j.f = 0;
    } else if (j.asked && !j.from) { // how far is it from the drawn one?
      const m = j.judged; if (!m) return; self.stats.change = { mean: +(100 * m.mean).toFixed(1), tiles: +(100 * m.tiles).toFixed(1), worst: +(100 * m.worst).toFixed(1), stops: +m.stops.toFixed(2), plain: +(100 * m.plain).toFixed(1), tint: m.tint.map(x => +(100 * x).toFixed(1)) };
      if (m.broken > .02 || m.tiles > self.limit) throw Object.assign(new Error(`the traced picture differs too much: ${JSON.stringify(self.stats.change)}`), { view: true }); if (self.meter) { j.gain = m.gain; compose(j, true); return; } /* once more, as bright as the drawn one */ j.from = t; j.f = 0;
    }
    if (j.f < 1) { if (self.state !== 'shown') { self.state = 'shown'; self.stats.first = Math.round(t - j.t); refused = 0; } show(j, t); if (j.f < 1) return; j.shown = j.sweep; self.progress.spp = r.sweeps.sums[j.sweep - 1]; }
    if (r.ready > j.sweep) { j.sweep = r.ready; compose(j); return; } self.progress.share = r.sweeps.share;
    if (r.done && !engine.busy && !j.done) { j.done = true; Object.assign(self.stats, { ms: Math.round(t - j.t), paths: r.paths, rounds: r.rounds, slices: r.slices, 'ms per round': +r.ms.toFixed(2), 'longest slice': +r.longest.toFixed(1), slow: r.slow, speed: Math.round(r.paths / Math.max(r.gpu, 1) * 1000) }); }
  }
  function leave() {
    if (!job) return; const j = job, T = P.targets; job = null; P.hold = false; engine?.stop(); if (j.source && T.output && T.history && P.source === j.source) stage.hand(T.history.texture, T.output, 6); if (P.source && P.source === j.source) P.source = null; P.sourceHeld = false; lock(false); used = now(); tell(false); if (/tracing|shown/.test(self.state)) self.state = 'ready'; self.progress = { spp: 0, target: 0 };
  }

  /** a view whose traced picture was far from the drawn one: it stays as it is until the camera moves or something is changed */ let barred = null, refused = 0;
  function step() {
    const v = viewNow(), t = now(), idle = self.reason = pause(v), go = !last || moved(last, v); frames++; if (go) { last = v; rested = t; frames = 0; } calmly = !idle && !go && t - rested > 300 && frames > 3; if (turns.length) for (const f of turns.splice(0)) f();
    if (idle || go) { leave(); if (world && (idle || t - used > KEEP)) drop(); return; } if (barred) { if (!moved(barred, v)) { self.reason = barred.why; return; } barred = null; }
    if (job && t - looked > 500) { looked = t; const k = shape() + light(); if (k !== world.shape + world.light && k === seen) { leave(); rested = t; frames = 0; return; } seen = k; } // lamps that have come up, models that have arrived: once they are settled the picture begins anew
    if (job) { work(job, t); return; } const even = settled(t); if (loading || t - rested < self.rest || !(P.stats.still >= 32 || t - rested > 4000) || !T.ready() || !arrived()) return;
    if (!fits(v)) load(v).catch(fail); else if (even) begin(v);
  }

  Object.assign(self, {
    /** every frame, before the pipeline draws */
    update() { if (self.state !== 'failed') try { step(); } catch (e) { if (e.view && ++refused < 3) { const v = viewNow(); leave(); barred = { ...v, why: self.reason = e.message }; } else fail(e); } },
    /** waits for the picture of this view -> how long it took and how fast the paths are; for the performance test */
    async benchmark({ wait: most = 6e4 } = {}) { const end = now() + most, why = self.state === 'failed' ? self.reason : pause(viewNow()); if (why && why !== 'performance test') return { state: self.state, reason: why, info: self.info }; while (!(job?.done) && now() < end && self.state !== 'failed') await wait(100); return { state: self.state, reason: self.reason, info: self.info, ...self.stats }; },
    resize() { leave(); rested = now(); frames = 0; }, /** gives everything back at once */ free: drop, mem,
    dispose() { leave(); loading = null; crew?.dispose(); crew = null; drop(); P.render = draw; stage.dispose(); borrow?.dispose(); }, stage,
  });
  Object.defineProperties(self, { /** what is being worked on, for tests and the performance test */ run: { get: () => job?.run }, job: { get: () => job }, world: { get: () => world } });
  document.addEventListener('visibilitychange', () => { if (document.hidden) { loading = null; crew?.dispose(); crew = null; drop(); } rested = now(); });
  store.on('*', k => { leave(); barred = null; rested = now(); frames = 0; if (k === 'paths' && self.state === 'failed') { self.state = 'waiting'; self.reason = ''; } }); // off and on again: another try
  device.lost?.then(() => { if (self.state !== 'none') { self.state = 'none'; self.reason = 'the graphics card is lost'; } });
  return self;
}
