// ctx.gpu: when the camera rests, the graphics card traces the picture path by path (WebGPU, in threads of its own) and it fades in over the real-time picture; then it goes on refining.
// Any movement: back to real time at once. Exposure, white balance, glare and display transform stay those of the pipeline (pipeline.source).
// Who gets it: the visitor's switch store 'paths' = 'auto' | 'off' (off as long as nothing else is said; ?gpu=1 for tests), a computer (no phone) with WebGPU, a real graphics card with buffers of 256 MB, quality high or ultra.
// When: the view has been at rest for `rest` ms, nothing is loading, no photo is taken and no performance test runs (pause()). Outside the street goes on: the real-time picture is drawn all the time, and what moves in it (cars, their shade and
// lamps, signals) stands in the traced picture (stage.street, pipeline.over); moving things are not part of the traced scene, and the wind in the trees drops as long as the view rests. By default only from inside (OUTSIDE; ?gpu=1 traces there too).
// Shown as soon as a picture is as quiet as a drawn one: it differs from the one before it, made of half as many paths, by less than `clean` % of white (root of the mean square). Then a soft change of `fade` ms.
// A picture that is far from the drawn one (`limit`) is not shown, that view stays as it is.
// Over for this visit: any error, the third such picture in a row, a card that is lost or too slow (worker.js: `brake` ms for one pass, 25 s for a clean picture). The last two are remembered for a week, or until the visitor turns the switch on again.
//   state     none (not possible here) | waiting (starts when the camera rests) | loading | ready | tracing | shown | failed        reason: why not, for the statistics panel        info: graphics card
//   progress  { spp, target, share: part of the picture in the making }        stats: { scene, memory, times, noise, change, first: ms from rest to the first picture }        enabled = false switches it off
//   meter     the traced picture is exposed so that it is as bright as the drawn one, at most this many stops off (0 with a fixed exposure); stats.change: what then still differs, stops = by how much
//   limit     largest mean difference from the real-time picture (tiles of 1/16, 0..1): beyond that something is wrong. The same for every error, a lost card and a thread that is silent for two minutes
//   benchmark()  -> Promise<object>: rays per second, time per pass, time to the first pictures at this view; for the test button
// Order: the scene is packed in small slices while the camera rests (rt/photo_scene.js) -> builder.js makes hierarchies and tables -> worker.js uploads and traces -> stage.js puts the tiles into an HDR picture.
import { G } from '../render/globals.js';
import { helper } from '../core/native.js';
import { lean } from '../core/quality.js';
import { key } from '../core/version.js';
import { macroNoise, gritNoise, waveNoise } from '../render/mat_textures.js';
import { collect, pack, dimmers, tints, storeyOf } from '../rt/photo_scene.js';
import { skyBands, readTextures, warm } from '../rt/photo_images.js';
import { thread } from './threads.js';
import { createStage } from './stage.js';

const MB = 1048576, SLICE = 10, WEEK = 7 * 864e5, NOTE = key('paths.fault'), WASM = new URL('../../assets/rt-a1c738ce/rt_gpu_bg.wasm', import.meta.url), OUTSIDE = false, SHAPE = ['level', 'office', 'layouts', 'palettes', 'cutaway', 'explode', 'weather', 'quality'];
/** paths per pixel, memory on the graphics card, different triangles, bytes of pictures, width of the sky, patches of the memory of light, brake: slowest pass in ms */
const TIER = { medium: { spp: 256, bytes: 350 * MB, triangles: 7e5, textures: 4e7, sky: 2048, cells: 1 << 19, brake: 12 }, high: { spp: 1024, bytes: 700 * MB, triangles: 1.2e6, textures: 8e7, sky: 4096, cells: 1 << 20, brake: 30 } };

export async function create(ctx) {
  const { renderer, camera, store, pipeline: P, params } = ctx, canvas = renderer.domElement, forced = params?.get('gpu') === '1', self = { state: 'none', reason: '', info: null, progress: { spp: 0, target: 0 }, stats: {}, enabled: true, limit: .25, rest: 1500, fade: 900, clean: +params?.get('gpuclean') || 1.2, meter: params?.get('exposure') ? 0 : .35 };
  const no = params?.get('gpu') === '0' ? 'switched off' : !navigator.gpu ? 'this browser has no WebGPU' : !P || !G.uExposure ? 'no pipeline' : ctx.deterministic ? 'pictures with a fixed number of frames' : lean && !forced ? 'not on phones and tablets' : ''; if (no) { self.reason = no; return self; } self.state = 'waiting';
  const tier = () => (/^(high|ultra)$/.test(ctx.quality.name) ? TIER.high : forced ? TIER.medium : null), goal = () => +params?.get('gpuspp') || tier().spp, draw = P.render, stage = createStage(ctx, (dt, c) => draw.call(P, dt, c)), wait = ms => new Promise(r => setTimeout(r, ms));
  let A = null, B = null, budget = 0, world = null, loading = null, job = null, hold = false, locked = null, veil = null, last = null, rested = 0, frames = 0, keys = 0, booting = false, busy = false, looked = 0, seen = '', word = 0, asked = false, street = 0; // A: worker.js, B: builder.js, world: the scene over there, job: the picture in the making or on the screen, veil: the last real-time picture, laid over the view, word: last sign of life of A, asked: benchmark() runs, street: how far the traced picture has come in under the living street, 0..1
  P.render = (dt, c) => { if (!hold || dt === 0) draw.call(P, dt, c); }; // from the first samples on the view is only drawn when there is something new, so that the graphics card is free for the paths. dt = 0: somebody wants a picture now

  // ---------------------------------------------------------------- not now, not here
  const wanted = () => forced || store.get('paths') === 'auto', note = v => { try { if (v === undefined) return JSON.parse(localStorage.getItem(NOTE)); if (v) localStorage.setItem(NOTE, JSON.stringify(v)); else localStorage.removeItem(NOTE); } catch {} return null; };
  /** do we stand in a room? */ const indoors = v => { const l = ctx.materials?.light?.outlines, y = ctx.materials?.uniforms?.uLevelY?.value; return !l || !y || storeyOf(v.world.slice(12, 15), y, l, ctx.house?.air) >= 0; };
  const pause = v => (!self.enabled || !wanted() ? 'switched off' : store.get('rays') === 'off' ? 'rays are switched off' : !tier() ? `not with quality "${ctx.quality.name}"` : ctx.ui?.bench?.running && !asked ? 'performance test' : ctx.photo?.busy || ctx.photo?.shown ? 'photo' : renderer.getContext().isContextLost() ? 'WebGL is lost' : !forced && !indoors(v) && !(OUTSIDE && 'over' in P) ? 'only inside for now' : '');
  /** does the street live on under the traced picture? */ const alive = v => 'over' in P && !!P.addPass && !indoors(v), unhook = P.addPass?.('afterTAA', ({ targets, gfx }) => { P.over = street > 0 && job?.live ? stage.street(targets, street, gfx.draw) : null; });
  /** leaves swing in real time and stand still in the traced picture: the wind drops before it comes, and rises again afterwards */ const wind = ctx.materials?.uniforms?.uWind?.value; let breeze = wind?.z || 0, blow = 1; const lull = (dt, on) => { if (!wind) return; if (blow === 1) breeze = wind.z; const to = on ? 0 : 1; if (blow === to) return; blow = on ? Math.max(0, blow - dt / 1.2) : Math.min(1, blow + dt / 2.5); wind.z = breeze * blow * blow * (3 - 2 * blow); };
  { const old = forced ? null : note(); if (old && Date.now() - old.t < WEEK) { self.state = 'failed'; self.reason = `${old.why} (${new Date(old.t).toISOString().slice(0, 10)})`; } }

  // ---------------------------------------------------------------- what is there, and has it changed?
  const viewNow = () => { camera.updateMatrixWorld(); return { world: Array.from(camera.matrixWorld.elements), proj: Array.from(camera.projectionMatrix.elements) }; }, eyeOf = v => v.world.slice(12, 15);
  /** limits: 4 mm, 1/50 degree */
  const moved = (a, b) => Math.hypot(a.world[12] - b.world[12], a.world[13] - b.world[13], a.world[14] - b.world[14]) > .004 || [0, 1, 2, 4, 5, 6, 8, 9, 10].some(i => Math.abs(a.world[i] - b.world[i]) > 3.5e-4) || [0, 5, 8, 9].some(i => Math.abs(a.proj[i] - b.proj[i]) > 1e-3);
  /** what stands there: models, parts of the surroundings, the far view */ const things = () => { let n = 0; for (const a of ctx.instancer?.assets?.values() || []) if (a.state === 'ready') n++; return [n, ctx.site?.parts?.size || 0, ctx.far ? 1 : 0]; }, shape = () => JSON.stringify([...SHAPE.map(k => store.get(k)), things()]);
  const lampsOf = () => { const d = G.uOfficeTex.value.image.data, t = ctx.materials?.uniforms?.uOffData?.value?.image; return { lamps: [...G.uLampA.value.toArray(), ...G.uLampB.value.toArray()], dim: dimmers(d), tint: t ? tints({ data: t.data, wide: t.width * 4 }, d.length / 4) : [] }; };
  const light = () => [...G.uSunDir.value.toArray(), ...G.uSunE.value.toArray(), ...G.uLampA.value.toArray(), ...G.uLampB.value.toArray()].map(x => x.toPrecision(3)).join() + G.uOfficeTex.value.image.data.filter((_, i) => (i & 3) === 1).join('');
  const calm = () => performance.now() - rested > self.rest && frames > 3;
  /** Nothing begins before house, rooms, people and surroundings are there: what is missing outside is missing in every room as light. After a minute without them it begins all the same */
  let there = 0; const arrived = () => { if (!there) { there = 1; Promise.race([Promise.all([ctx.building?.complete, ctx.interiors?.complete, ctx.site?.ready, ctx.people?.ready, ctx.far?.ready].map(p => Promise.resolve(p).catch(() => {}))), wait(6e4)]).then(() => { there = 2; }); } return there > 1; };
  /** has the exposure arrived? It is locked while the picture is made. Nobody waits longer than eight seconds for it */ let ev = 0, since = 0; const settled = now => { const e = Math.log2(G.uExposure.value); if (Math.abs(e - ev) > .01) { ev = e; since = now; } return now - since > 400 || now - rested > 8000; };
  /** the scene is made for one place: its detail follows the distance */
  const fits = v => world && world.live === alive(v) && world.shape === shape() && Math.hypot(...eyeOf(v).map((x, i) => x - world.eye[i])) < world.reach;

  // ---------------------------------------------------------------- scene
  async function boot() {
    booting = true; self.state = 'loading'; const t = tier(), t0 = performance.now(); budget = t.bytes; const a = await thread('gpu', heard), i = await a.call('open', { budget, cells: t.cells, min: forced ? 0 : undefined, soft: forced }); if (!i) { a.dispose(); throw new Error('no suitable graphics card for WebGPU'); }
    self.info = i.info; if (i.info.soft && !forced) { a.dispose(); throw new Error('WebGPU runs in software here'); }
    const b = await thread('build'); await b.call('init', { module: await WebAssembly.compile(await (await fetch(WASM)).arrayBuffer()) }); await warm(renderer, stage.passes).catch(() => {}); A = a; B = b; self.stats.open = Math.round(performance.now() - t0); self.state = 'ready';
  }
  /** the noise pictures of the material system: large stains, grain, waves (render/mat_maps.js) */
  let maps = null; async function noise() { if (!maps) { const w = 768, h = 512, k = await helper(ctx).catch(() => null), o = k && await k.call('noise', { w, h, n: 256 }).then(r => r.out, () => null); maps = { w, h, maps: o ? o.slice(0, 3) : [macroNoise(w, h), gritNoise(w, h), waveNoise(w, h)] }; } return maps; }
  function* sky(t) { const s = yield* skyBands(renderer, t.sky, 16, 128); const y = Math.min(1, Math.max(0, ((G.uSkySun?.value.y ?? 1) - .0523) / .2897)); return { w: s.w, h: s.h, lamp: s.lamp, scale: s.scale, pane: y * y * (3 - 2 * y), blob: new Blob([s.px]), sunDir: G.uSunDir.value.toArray(), sunE: G.uSunE.value.toArray() }; }
  /** runs a generator in small slices; check: does anybody still want this? */
  async function sliced(g, check) { let s = performance.now(); for (;;) { const q = g.next(); if (q.done) return q.value; if (performance.now() - s > (calm() ? SLICE : 3)) { await (calm() ? wait(0) : new Promise(requestAnimationFrame)); check?.(); s = performance.now(); } } }
  async function load(v) {
    const w = loading = { shape: shape(), eye: eyeOf(v), light: '', live: alive(v) }, t = tier(), t0 = performance.now(), times = {}, mark = k => { times[k] = Math.round(performance.now() - t0); }, same = () => { if (loading !== w || w.shape !== shape() || pause(viewNow())) throw w; }, drain = g => sliced(g, same);
    self.state = 'loading'; try {
      const { head, parts } = await drain(pack(collect(ctx), { ...v, height: canvas.height }, { triangles: +params?.get('gputri') || t.triangles, around: true, moving: !w.live, app: params?.get('gpulook') !== '0' })); mark('pack'); const pics = await drain(readTextures(ctx, head.sets, +params?.get('gputex') || t.textures)); mark('pictures'); w.light = light(); let at = 0;
      const q = { head, blob: new Blob(parts), textures: { list: pics.map(({ px, ...e }) => { const o = { ...e, at }; at += px.length; return o; }), blob: new Blob(pics.map(e => e.px)) }, sky: await drain(sky(t)), noise: await noise() }; await wait(0); same();
      const { layout, stats, buffers } = await B.call('build', q); mark('build'); same(); const r = await A.call('scene', { head, textures: q.textures, sky: q.sky, noise: q.noise, layout, stats, buffers }, buffers); mark('upload'); same();
      const span = G.uCamPos.value.length(); w.reach = head.stats.here >= 0 ? 2.5 : Math.max(3, .12 * span); w.pixels = Math.max(2e5, (budget - r.bytes - r.fixed) / 92); world = w; Object.assign(self.stats, { scene: { ...head.stats, ...stats }, memory: r.bytes, times });
    } catch (e) { if (e !== w) throw e; } finally { if (loading === w) loading = null; if (self.state === 'loading') self.state = 'ready'; }
  }
  async function relight() {
    const w = loading = world, t = tier(), key = light();
    try { const q = { ...lampsOf(), sky: await sliced(sky(t)) }, { at, data } = await B.call('light', q); await A.call('light', { at, data, sky: q.sky, lamps: q.lamps }, [data]); w.light = key; } finally { loading = null; }
  }
  /** anything wrong: the real-time picture stays, and the reason can be read. keep: the next visits do not try again for a while */
  function fail(e, keep = false) { leave(); A?.dispose(); B?.dispose(); A = B = world = loading = null; try { stage.release(); } catch {} self.state = 'failed'; self.reason = String(e?.message || e).split('\n')[0].slice(0, 200); if (keep && !forced) note({ t: Date.now(), why: self.reason }); console.info('path tracer:', self.reason); }

  // ---------------------------------------------------------------- the picture
  function lock(on) { const S = P.exposure?.settings; if (!S) return; if (on && !locked) { const ev = Math.log2(G.uExposure.value) - (+store.get('ev') || 0); locked = { min: S.min, max: S.max }; S.min = S.max = ev; } else if (!on && locked) { S.min = locked.min; S.max = locked.max; locked = null; } }
  function cover() { // the real-time picture as it is now, over the view
    draw.call(P, 0, ctx); const c = document.createElement('canvas'); c.width = canvas.width; c.height = canvas.height; c.getContext('2d').drawImage(canvas, 0, 0); const r = canvas.getBoundingClientRect(); c.setAttribute('aria-hidden', 'true');
    c.style.cssText = `position:fixed;left:${r.left}px;top:${r.top}px;width:${r.width}px;height:${r.height}px;pointer-events:none;z-index:auto;opacity:1`; canvas.after(c); return c;
  }
  const small = Object.assign(document.createElement('canvas'), { width: 16, height: 16 }).getContext('2d', { willReadFrequently: true }), tiles = c => { small.imageSmoothingQuality = 'high'; small.drawImage(c, 0, 0, 16, 16); return small.getImageData(0, 0, 16, 16).data; };
  const px = new Uint8Array(48 * 1024), PW = 16; /** 48 patches of the picture as it is on the screen now, one after the other */
  function patches() { const gl = renderer.getContext(), W = canvas.width, H = canvas.height, out = new Uint8Array(px.length); renderer.setRenderTarget(null); for (let i = 0; i < 48; i++) { const u = (i * .7548777 + .5) % 1, v = (i * .5698403 + .5) % 1; gl.readPixels(Math.round(u * Math.max(W - PW, 0)), Math.round(v * Math.max(H - PW, 0)), PW, PW, gl.RGBA, gl.UNSIGNED_BYTE, px.subarray(0, 1024)); out.set(px.subarray(0, 1024), i * 1024); } return out; }
  /** is the picture as quiet as a drawn one? What differs from the one before, made of half as many paths, is about what is still missing. Drawn under the veil */
  function quiet() {
    P.source = stage.source; try { draw.call(P, 0, ctx); } finally { P.source = null; } /* outside the picture of this frame is drawn over it straight away */ const now = patches(), was = job.seen; job.seen = now; if (!was) return job.done; let s = 0; for (let i = 0; i < now.length; i++) if ((i & 3) !== 3) { const d = now[i] - was[i]; s += d * d; }
    self.stats.noise = +(100 * Math.sqrt(s / (now.length * .75)) / 255).toFixed(2); return self.stats.noise <= self.clean || job.done;
  }
  /** seen from a room the view outside is held back (render/exposure.js): done here where the paths know what is outside, so that the edges are as clean as in real time. The pipeline must know that (P.sourceHeld) */
  const view = () => { const on = 'sourceHeld' in P; if (on) P.sourceHeld = true; return on && G.uPull?.value < 1 ? { pull: G.uPull.value, hull: G.uHull.value.flatMap(v => [v.x, v.y, v.z, 0]), notch: G.uNotch.value.flatMap(v => v.toArray()) } : { pull: 1 }; };
  function begin(v) {
    const lens = P.lens || {}, aperture = lens.aperture || 0, split = !(aperture > 0), k = Math.min(1, Math.sqrt(world.pixels / (canvas.width * canvas.height))), w = Math.round(canvas.width * k), h = Math.round(canvas.height * k);
    job = { key: ++keys, live: world.live, view: { ...v, w, h, aperture, focus: lens.focus ?? P.focus ?? 10 }, split, spp: 0, fresh: false, mix: 1, gain: 1, heal: 0, far: !split, t: performance.now() }; if (!job.live) { veil = cover(); hold = true; } lock(true); stage.size(w, h); stage.forget(); word = performance.now(); self.state = 'tracing'; self.progress = { spp: 0, target: goal() };
    A.post('start', { key: job.key, view: job.view, options: { spp: goal(), first: +params?.get('gpufirst') || 0, exposure: G.uExposure.value, pull: view(), split, slice: job.live ? 5 : 0, brake: self.info?.soft ? 0 : tier().brake, most: self.info?.soft ? 1e9 : 0 } });
  }
  function show() {
    const live = job.live, old = live ? (draw.call(P, 0, ctx), tiles(canvas)) : veil && tiles(veil); if (live) street = 1; else P.source = stage.source; self.state = 'shown'; if (!old) return;
    const L = (a, i) => a[i] + a[i + 1] + a[i + 2], look = () => { // against the drawn picture
      draw.call(P, 0, ctx); const now = tiles(canvas); let a = 0, b = 0, off = 0, worst = 0; for (let i = 0; i < 1024; i += 4) { a += L(old, i); b += L(now, i); const d = Math.max(...[0, 1, 2].map(c => Math.abs(old[i + c] - now[i + c]))) / 255; off += d / 256; worst = Math.max(worst, d); }
      const d = b / Math.max(a, 1); self.stats.change = { mean: +(100 * (d - 1)).toFixed(1), tiles: +(100 * off).toFixed(1), worst: +(100 * worst).toFixed(1), stops: +Math.log2(job.gain).toFixed(2) }; return { d, off, dark: a < 6000 };
    };
    let r = look(); self.stats.first = Math.round(performance.now() - job.t); if (r.d < .15 || r.off > self.limit) throw Object.assign(new Error(`the traced picture differs too much: ${JSON.stringify(self.stats.change)}`), { view: true }); refused = 0; // never a black view
    if (live) { street = 1e-3; job.shown = performance.now(); return; }
    // the camera meters what it sees, and a room whose light is worked out in full is a little brighter than the drawn one: exposed the same, not lit the same
    for (let i = 0; i < 3 && self.meter && !r.dark && Math.abs(r.d - 1) > .008; i++) { const g = Math.min(2 ** self.meter, Math.max(2 ** -self.meter, job.gain * r.d ** -2.2)); if (g === job.gain) break; job.gain = g; stage.compose(job.view, job.split, 1, g); r = look(); }
    const c = veil; c.style.transition = `opacity ${self.fade}ms ease`; requestAnimationFrame(() => requestAnimationFrame(() => { c.style.opacity = '0'; })); setTimeout(() => { c.remove(); if (veil === c) veil = null; }, self.fade + 80);
  }
  function leave() {
    if (!job) return; const j = job; job = null; A?.post('stop'); if (P.source && P.source === stage.source) P.source = null; if (P.sourceHeld) P.sourceHeld = false; street = 0; if (P.over) P.over = null; hold = false; lock(false); veil?.remove(); veil = null; if (j.reset && j.heal > 0) P.history.reset(); self.state = A ? 'ready' : self.state; self.progress = { spp: 0, target: 0 };
  }
  function heard(m) { word = performance.now(); try { take(m); } catch (e) { fail(e); } }
  function take(m) {
    if (m.op === 'lost') fail(new Error('graphics card lost: ' + (m.reason || '')), true); else if (m.op === 'broken') fail(new Error('fault in the thread: ' + (m.reason || ''))); else if (m.op === 'slow') fail(new Error(`too slow here: ${m.why}`), true); else if (m.op === 'trouble') console.warn('path tracer:', m.reason);
    else if (!job || m.key !== job.key) return; else if (m.op === 'state') { self.stats.gpu = m; if (m.share !== undefined) self.progress.share = m.share; } else if (m.op === 'tile') { stage.tile(m); if (m.i === m.of - 1) { job.fresh = true; job.spp = m.spp; if (m.last) { job.done = true; self.progress.target = m.spp; } } }
  }

  /** a view whose traced picture was far from the drawn one (the eye inside a wall, under the ground): it stays as it is until the camera moves or something is changed */ let barred = null, refused = 0;
  let before = performance.now(); function step() {
    const v = viewNow(), now = performance.now(), idle = self.reason = pause(v); frames++; lull(Math.min(.1, (now - before) / 1e3), !!job?.live); before = now;
    if (idle || !last || moved(last, v)) { if (!last || moved(last, v)) { last = v; rested = now; frames = 0; } leave(); return; }
    if (barred) { if (!moved(barred, v)) { self.reason = barred.why; return; } barred = null; }
    if (job && now - looked > 500) { looked = now; const k = shape() + light(); if (k !== world.shape + world.light && k === seen) { leave(); rested = now; frames = 0; return; } seen = k; } // lamps that have come up, models that have arrived: once they are settled the picture begins anew
    if (!job) {
      const even = settled(now); if (!calm() || loading || busy || ctx.assets.pending > 0 || !arrived() || document.hidden) return; const later = p => p.catch(fail);
      if (!A) { if (!booting) later(boot()); } else if (!fits(v)) later(load(v)); else if (world.light !== light()) later(relight()); else if (even) begin(v); return;
    }
    if (job.spp < goal() && !job.done && now - word > (self.info?.soft ? 9e5 : 12e4)) throw new Error('no answer from the graphics card for two minutes');
    if (!job.far) { job.reset = !P.far; if (stage.background(16, SLICE * 2)) { job.far = true; job.heal = job.reset ? 8 : 0; } } else if (job.heal > 0 && P.source !== stage.source) { job.heal--; draw.call(P, 0, ctx); } // the far view behind the traced part; then the real-time picture gathers its history again, under the veil
    const up = P.source === stage.source || street > 0; if (street > 0 && street < 1) street = Math.min(1, Math.max(1e-3, (now - job.shown) / self.fade));
    if (job.live && !up && (blow > 0 || P.stats?.still < 12)) return; // the leaves come to rest first, and the resolve has seen them so
    if (job.far && job.fresh) { job.fresh = false; job.mix = up ? .3 : 1; stage.compose(job.view, job.split, job.mix, job.gain); self.progress.spp = job.spp; if (job.mix < 1) { if (!job.live) draw.call(P, 0, ctx); } else if (quiet()) show(); }
    else if (job.mix < 1 && up) { job.mix = Math.min(1, job.mix * 1.25); stage.compose(job.view, job.split, job.mix, job.gain); if (!job.live) draw.call(P, 0, ctx); }
  }

  Object.assign(self, {
    /** every frame, before the pipeline draws */
    update() { if (self.state !== 'failed') try { step(); } catch (e) { if (e.view && ++refused < 3) { const v = viewNow(); leave(); barred = { ...v, why: self.reason = e.message }; } else fail(e); } },
    /** measures this view: the three kinds of rays in millions per second, milliseconds per pass, then how long pictures of 8, 32 … paths per pixel take */
    async benchmark({ spp = 64, wait: most = 6e4 } = {}) {
      const v = viewNow(), no = self.state === 'failed' ? self.reason : pause(v); if (no && no !== 'performance test') return { state: self.state, reason: no, info: self.info }; const end = performance.now() + most, until = async f => { while (!f() && performance.now() < end && self.state !== 'failed') await wait(50); };
      asked = true; try {
      await until(() => job && world); if (!job) return { state: self.state, reason: self.reason || 'no picture within the time', info: self.info }; const { view } = job; leave(); busy = true; let r; try { r = await A.call('benchmark', { view, exposure: G.uExposure.value }); } finally { busy = false; } rested = 0;
      const t0 = performance.now(), times = {}; await until(() => { if (job?.spp && !times[job.spp]) times[job.spp] = Math.round(performance.now() - t0); return job?.spp >= spp || moved(v, viewNow()); }); return { state: self.state, ...r, pictures: times, load: self.stats.times, change: self.stats.change };
      } finally { asked = false; }
    },
    resize() { leave(); rested = performance.now(); frames = 0; },
    dispose() { leave(); unhook?.(); if (wind) wind.z = blow < 1 ? breeze : wind.z; P.render = draw; A?.dispose(); B?.dispose(); A = B = null; stage.dispose(); },
  });
  document.addEventListener('visibilitychange', () => { if (document.hidden) leave(); rested = performance.now(); });
  canvas.addEventListener('webglcontextlost', () => { leave(); stage.release(); });
  store.on('*', k => { leave(); barred = null; rested = performance.now(); frames = 0; if (k === 'paths' && self.state === 'failed' && wanted()) { note(null); self.state = 'waiting'; self.reason = ''; } }); return self; // switched on by hand: another try
}
