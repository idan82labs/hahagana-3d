// ctx.photo: the current view as a photo, traced ray by ray by our own engine (engine/crates/rt-core) in web workers. The picture converges in front of the visitor.
//   start({ spp = 256, scale = 1, aperture, focus })   -> promise, resolves when the picture is finished or was stopped. scale 2 = twice the screen resolution; aperture (radius) and focus (along the view axis) in metres, otherwise those of pipeline.lens
//   stop()       while it runs: no more samples, what is there gets its final denoising and stays; with nothing running: puts the picture away
//   save()       -> Promise<Blob>: PNG in the size of the photo, without the interface; also after the picture was put away
//   progress     { spp, target, f }: f 0 .. 1 stays 0 until the first picture is there      busy, shown: state      pick(x, y): distance for `focus` under a point of the screen (0 .. 1 from the upper left)
// Order: wait until the camera rests -> hold the last real-time picture and the exposure -> photo_scene.js collects what is visible, photo_images.js sky, textures and the far view (city, hills, sky:
// real time, laid behind the traced part) -> photo_film.js shares the samples between the workers -> every denoised block goes into the picture that pipeline.source shows.
// Moving the camera or changing the scene puts the picture away.
import * as THREE from 'three';
import { G } from '../render/globals.js';
import { macroNoise } from '../render/mat_textures.js';
import { collect, pack } from './photo_scene.js';
import { skyPicture, readTextures, createStage } from './photo_images.js';
import { createPool, createFilm } from './photo_film.js';

const SCENE_KEYS = ['time', 'level', 'office', 'layouts', 'palettes', 'cutaway', 'explode', 'lights', 'weather', 'quality'], MAX_PIXELS = 2.7e6, WORKERS = 12, SLICE = 12;

export async function create(ctx) {
  const { renderer, camera, store, pipeline: P, params } = ctx, canvas = renderer.domElement, idle = { spp: 0, target: 0, f: 0 }, tick = () => new Promise(r => setTimeout(r));
  const cores = navigator.hardwareConcurrency || 4, ram = navigator.deviceMemory || 8, small = ram <= 4 || /Android|iPhone|iPad|Mobile/i.test(navigator.userAgent); let stage = null, run = null, kept = null, locked = null, composed = 0, turning = false; // run: picture in the making; kept: { view, split, ev } of the picture on the stage

  // ---------------------------------------------------------------- exposure stays where the real-time picture had it (the slider still works)
  function lock(on) { const S = P.exposure?.settings; if (!S) return; if (on && !locked) { const ev = Math.log2(G.uExposure.value) - (+store.get('ev') || 0); locked = { min: S.min, max: S.max, ev }; S.min = S.max = ev; } else if (!on && locked) { S.min = locked.min; S.max = locked.max; locked = null; } }
  const viewNow = () => { camera.updateMatrixWorld(); return { world: Array.from(camera.matrixWorld.elements), proj: Array.from(camera.projectionMatrix.elements) }; };
  /** has the camera moved? limits: 4 mm, 1/50 degree */
  const moved = (a, b) => Math.hypot(a.world[12] - b.world[12], a.world[13] - b.world[13], a.world[14] - b.world[14]) > .004 || [0, 1, 2, 4, 5, 6, 8, 9, 10].some(i => Math.abs(a.world[i] - b.world[i]) > 3.5e-4) || [0, 5, 8, 9].some(i => Math.abs(a.proj[i] - b.proj[i]) > 1e-3);

  /** nothing turns the view by itself while a picture is being made or looked at */
  function rest(on) { const N = ctx.nav; if (!N) return; if (on) { if (N.tour?.playing) N.pauseTour?.(true); if (N.autoRotate) { turning = true; N.autoRotate = false; } } else if (turning) { turning = false; N.autoRotate = true; } }

  // ---------------------------------------------------------------- leaving
  function away() { // back to real time; the picture itself stays in memory until the next one, so that it can still be saved
    stage?.leave(); if (P.source) { P.source = null; P.history.reset(); } P.sourceHeld = false; lock(false); rest(false); self.shown = false;
  }
  function release(r) { r.pool?.then(p => p.workers.forEach(w => w.dispose()), () => {}); r.pool = null; r.sums = null; }
  function dismiss() { const r = run; if (r) { r.over = true; r.film?.cancel(); r.wake?.(); } away(); }
  for (const k of SCENE_KEYS) store.on(k, () => { if (run || self.shown) dismiss(); });

  // ---------------------------------------------------------------- one picture
  async function make(r) {
    const gone = () => { if (r.over) throw r; }, t0 = performance.now(), times = self.times = {}, mark = k => { times[k] = Math.round(performance.now() - t0); };
    // generators work in slices, so that the page stays alive
    const drain = async g => { let t = performance.now(); for (;;) { const q = g.next(); if (q.done) return q.value; if (performance.now() - t > SLICE) { await tick(); gone(); t = performance.now(); } } };
    const n = Math.min(+params?.get('workers') || Math.max(1, Math.min(WORKERS, cores - 1)), 16); r.pool = createPool(n, { only: params?.get('photo') || undefined }); r.pool.catch(() => {});
    rest(true); r.phase = 'rest'; r.calm = r.frames = 0; r.since = performance.now(); r.last = null; await new Promise(f => { r.wake = f; }); gone(); if (r.stuck) throw new Error('the camera does not rest'); mark('rest'); // see update()
    stage ??= createStage(ctx); lock(true); const still = stage.capture(); kept = null; P.source = still; P.sourceHeld = true; /* the view through the windows is held back in these pictures as in real time */ self.shown = true; // the photo before this one is given up now
    const k = Math.min(r.o.scale || 1, Math.sqrt((r.o.scale > 1 ? 4 : 1) * MAX_PIXELS / (canvas.width * canvas.height))), w = Math.round(canvas.width * k), h = Math.round(canvas.height * k), view = r.view = { ...viewNow(), w, h, height: h }, lens = P.lens || {}, aperture = r.o.aperture ?? lens.aperture ?? 0, split = !(aperture > 0);
    await tick(); gone(); const { head, parts } = await drain(pack(collect(ctx), view, { triangles: small ? 6e5 : 1.2e6 })); self.stats = head.stats; mark('scene');
    const pics = await drain(readTextures(ctx, head.sets, small ? 40e6 : 90e6, small)); let at = 0; const list = pics.map(({ px, ...q }) => { const t = { ...q, at }; at += px.length; return t; }), textures = { list, blob: new Blob(pics.map(q => q.px)) }; mark('textures'); await tick(); gone();
    const s = skyPicture(renderer, small ? 2048 : 4096, 128), high = Math.min(1, Math.max(0, ((G.uSkySun?.value.y ?? 1) - .0523) / .2897)), sky = { w: s.w, h: s.h, lamp: s.lamp, scale: s.scale, pane: high * high * (3 - 2 * high), blob: new Blob([s.px]), sunDir: G.uSunDir.value.toArray(), sunE: G.uSunE.value.toArray() }, blob = new Blob(parts), noise = { n: 256, px: macroNoise(256, 256) }; mark('sky');
    stage.size(w, h, 4); kept = { view, split }; if (split) { r.phase = 'far'; await new Promise(f => { r.wake = f; }); gone(); } r.phase = 'windows'; await new Promise(f => { r.wake = f; }); gone(); mark('far');
    const exposure = 2 ** ((locked?.ev || 0) + (+store.get('ev') || 0)), film = r.film = createFilm({ w, h, spp: r.o.spp, exposure, low: (d) => { stage.low(d); mark('first'); }, show: stage.block, log: s => { times[s] = Math.round(performance.now() - t0); } }); self.progress = film.progress; r.phase = 'run';
    // every worker loads the scene on its own; not all at the same time, so that the first ones are ready soon. Their number depends on the memory they need
    const pool = await r.pool; gone(); self.mode = pool.mode; const each = head.stats.bytes * 3 + at * 1.6 + 6e7, most = Math.max(1, Math.floor((ram >= 8 ? 3.2e9 : ram * 2.4e8) / each)); pool.workers.splice(most).forEach(q => q.dispose()); let first = null; self.workers = 0;
    const load = async q => { try { const st = await q.call('load', { head, blob, textures, sky, noise }); await q.call('view', { ...view, aperture, focus: r.o.focus ?? lens.focus ?? P.focus ?? 10, split, bounces: 8, clamp: 40 / exposure, roulette: 1 }); if (r.over) return; times.ready ??= Math.round(performance.now() - t0); self.workers++; self.memory = st; film.feed(q); } catch (e) { first ??= e; q.dispose(); } };
    const lanes = Array.from({ length: Math.min(4, pool.workers.length) }, async (_, i) => { for (let j = i; j < pool.workers.length; j += 4) { if (r.over || film.ended || film.stopping) return; await load(pool.workers[j]); } }); Promise.all(lanes).then(() => { if (!self.workers && !r.over) r.fail?.(first || new Error('no worker')); });
    await Promise.race([film.done, new Promise((_, no) => { r.fail = no; })]); gone(); mark('done'); self.film = params?.has('keepfilm') ? film : null; stage.touch(); composed = 0;
  }

  const self = {
    progress: idle, shown: false, get busy() { return !!run; }, stats: null, times: null, workers: 0, mode: '',
    async start(o = {}) {
      if (run) { const r = run; r.stopped = true; dismiss(); await r.promise.catch(() => {}); } else if (self.shown) away(); if (!P || !G.uExposure) throw new Error('photo needs the pipeline');
      const r = run = { o: { spp: Math.max(1, Math.round(+o.spp || 256)), scale: Math.min(2, Math.max(.25, +o.scale || 1)), aperture: o.aperture, focus: o.focus }, over: false, film: null }; self.progress = { spp: 0, target: r.o.spp, f: 0 };
      const again = async () => { for (;;) try { return await make(r); } catch (e) { release(r); if (e !== r) { away(); self.progress = idle; throw e; } if (r.stopped || r.film?.first) return; r.over = false; r.film = null; } }; // moved before there was anything to see: the same for the new view
      r.promise = again().finally(() => { release(r); if (run === r) run = null; }); return r.promise;
    },
    stop() { if (run?.film?.first) run.film.stop(); else if (run) { run.stopped = true; dismiss(); self.progress = idle; } else if (self.shown) { away(); self.progress = idle; } },
    async save() {
      if (run?.film?.stopping) await run.promise.catch(() => {}); if (!kept || !stage?.source || !stage.ready) throw new Error('there is no picture yet');
      const src = stage.compose(kept.view, kept.split), was = P.source, held = P.sourceHeld, size = [canvas.width, canvas.height], differs = src.width !== size[0] || src.height !== size[1], free = !locked, S = P.exposure.settings, range = [S.min, S.max], scale = ctx.renderScale; let blob; if (free && kept.ev !== undefined) S.min = S.max = kept.ev;
      try { if (differs) { ctx.renderScale = .4; renderer.setSize(src.width, src.height, false); P.resize(src.width, src.height); } P.source = src; P.sourceHeld = true; if (free) P.history.reset(); P.render(0, ctx); blob = new Promise((ok, no) => canvas.toBlob(b => (b ? ok(b) : no(new Error('the browser made no PNG'))), 'image/png')); }
      finally { P.source = was; P.sourceHeld = held; if (free) [S.min, S.max] = range; ctx.renderScale = scale; if (differs) { renderer.setSize(...size, false); P.resize(...size); } if (!was) P.history.reset(); P.render(0, ctx); } return blob; // all in one task: the screen never shows the detour
    },
    pick(x, y) { const v = viewNow(), a = (2 * x - 1 + v.proj[8]) / v.proj[0], b = (1 - 2 * y + v.proj[9]) / v.proj[5], M = v.world, l = Math.hypot(a, b, 1), d = [0, 1, 2].map(i => (M[i] * a + M[4 + i] * b - M[8 + i]) / l), hit = ctx.rt?.pick?.(new THREE.Ray(new THREE.Vector3(M[12], M[13], M[14]), new THREE.Vector3(...d))); return hit ? hit.distance / l : null; },
    /** every frame, before the pipeline draws */
    update() {
      const r = run; if (r?.phase === 'rest') { // the camera has come to rest and the resolve has caught up (which it may never do while cars are driving through the picture)
        const v = viewNow(), now = performance.now(), t = now - r.since; r.frames++; if (r.last && !moved(r.last, v)) r.calm++; else { r.calm = 0; r.from = now; } r.last = v;
        if (!ctx.nav?.moving && (r.calm >= 8 && P.stats.still >= 6 || r.calm >= 4 && now - r.from > 1500)) { r.phase = ''; r.wake(); } else if (t > 30000 && r.frames > 120) { r.phase = ''; r.stuck = true; r.wake(); } return; // counted in frames as well: slow machines need seconds for each
      }
      if (!self.shown || !kept && !r?.view) return; const view = r?.view || kept.view; if (moved(viewNow(), view)) { dismiss(); return; }
      if (r?.phase === 'far') { if (stage.background(small ? 12 : 24, SLICE * 2)) { r.phase = ''; r.wake(); } return; }
      if (r?.phase === 'windows') { r.phase = ''; stage.windows(); r.wake(); return; }
      if (kept && stage.ready && P.source !== undefined) { const now = performance.now(); if (now - composed > 90) { composed = now; const s = stage.compose(kept.view, kept.split); if (P.source !== s) P.source = s; if (locked) kept.ev = locked.ev; } }
    },
    resize() { if (run || self.shown) dismiss(); },
    dispose() { dismiss(); stage?.dispose(); stage = kept = null; },
  }; return self;
}
