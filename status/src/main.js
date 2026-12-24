// Boot + frame loop. Every feature lives in a module with `create(ctx)`; a missing or failing module is reported, never fatal.
import * as THREE from 'three';
import { createStore, DEFAULTS } from './core/store.js';
import { createAssets } from './core/assets.js';
import { TIERS, guessTier } from './core/quality.js';
import * as frames from './core/frames.js';
import { G } from './render/globals.js';

const MODULES = [ // [key, path] – created in this order; `pipeline`, `materials`, `sky` must exist before the world
  ['pipeline', './render/pipeline.js'], ['materials', './render/materials.js'], ['sky', './render/sky.js'], ['instancer', './render/instancer.js'],
  ['rt', './rt/index.js'], ['rtfx', './render/rtfx.js'], ['building', './world/building.js'], ['interiors', './world/interiors.js'], ['site', './world/site.js'], ['far', './world/far.js'],
  ['nav', './nav/index.js'], ['photo', './rt/photo.js'], ['ui', './ui/index.js'],
];
const Q = new URLSearchParams(location.search), num = s => s.split(',').map(Number);
const saved = k => { try { return localStorage.getItem(k); } catch { return null; } }; // storage can be blocked (embedded page, private window)
const boot = document.getElementById('boot'), problems = (window.__PROBLEMS = []);
const report = (k, e) => { problems.push(`${k}: ${e?.stack || e}`); console.error(`[${k}]`, e?.stack || e); };

async function main() {
  const canvas = document.getElementById('view');
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: false, alpha: false, stencil: false, depth: true, powerPreference: 'high-performance', preserveDrawingBuffer: Q.has('shot') || Q.has('cam') });
  renderer.info.autoReset = false; renderer.autoClear = false; renderer.outputColorSpace = THREE.SRGBColorSpace; renderer.toneMapping = THREE.NoToneMapping;
  const assets = createAssets(renderer);
  const [levels, shots, matDefs, offices, frameDef] = await Promise.all([assets.json('data/levels.json'), assets.json('data/shots.json'), assets.json('data/materials.json'), assets.jsonOpt('data/offices.json', []), assets.json('data/frames.json')]);
  const tier = Q.get('q') || saved('status.quality') || 'auto', autoTier = guessTier(renderer.getContext());
  const store = createStore({ ...DEFAULTS, lang: Q.get('lang') || saved('status.lang') || DEFAULTS.lang, quality: tier });
  const events = new EventTarget(), scene = new THREE.Scene(); scene.matrixWorldAutoUpdate = true;
  const camera = new THREE.PerspectiveCamera(50, innerWidth / innerHeight, .1, 30000); // real aspect from the start: navigation converts the fov of a shared link while it is created
  const ctx = {
    THREE, renderer, canvas, scene, camera, store, assets, events, frames, frameDef, levels, shots, matDefs, offices, G, params: Q, ui: Q.get('ui') !== '0', deterministic: Q.has('frames'),
    ffl: Object.fromEntries(levels.levels.map(l => [l.id, l.ffl])), get quality() { const t = store.get('quality'); return { name: t === 'auto' ? autoTier : t, ...TIERS[t === 'auto' ? autoTier : t] }; }, renderScale: 1,
    emit: (type, detail) => events.dispatchEvent(new CustomEvent(type, { detail })), modules: {}, report,
  };
  window.__STATUS = ctx;
  // --- initial view from the URL
  const shot = shots[Q.get('shot')] || shots.dusk_corner;
  const setCam = (eye, look, fov) => { camera.position.copy(frames.b2three(...eye)); camera.lookAt(frames.b2three(...look)); if (fov) camera.fov = fov; camera.userData.target = frames.b2three(...look); camera.updateProjectionMatrix(); };
  ctx.setCam = setCam; setCam(Q.has('cam') ? num(Q.get('cam')) : shot.eye, Q.has('look') ? num(Q.get('look')) : shot.look, +(Q.get('fov') || shot.fov));
  const init = { time: +(Q.get('time') || shot.time) }; for (const k of ['level', 'office', 'mode', 'cutaway', 'weather', 'lights']) if (Q.has(k)) init[k] = Q.get(k); for (const k of ['explode', 'ev']) if (Q.has(k)) init[k] = +Q.get(k); store.set(init);
  assets.onProgress((d, t) => { boot.querySelector('i').style.width = `${Math.round(100 * d / t)}%`; });
  // --- modules
  const only = Q.get('only')?.split(',');
  for (const [key, path] of MODULES) {
    if (only && !only.includes(key) && !['pipeline', 'materials', 'sky', 'instancer'].includes(key)) continue;
    if (!ctx.ui && key === 'ui') continue;
    try { const m = await import(path); const inst = await m.create(ctx); ctx.modules[key] = ctx[key] = inst || {}; if (inst?.group && !inst.group.parent) scene.add(inst.group); }
    catch (e) { report(key, e); }
  }
  // --- size
  const resize = () => { const w = innerWidth, h = innerHeight, dpr = ctx.deterministic ? devicePixelRatio : Math.min(devicePixelRatio, ctx.quality.dpr); renderer.setPixelRatio(1); renderer.setSize(Math.round(w * dpr), Math.round(h * dpr), false); camera.aspect = w / h; camera.updateProjectionMatrix(); ctx.pipeline?.resize?.(Math.round(w * dpr), Math.round(h * dpr)); for (const m of Object.values(ctx.modules)) if (m !== ctx.pipeline) m.resize?.(w, h); };
  addEventListener('resize', resize); store.on('quality', resize); resize();
  // --- loop
  const order = () => Object.entries(ctx.modules).filter(([k]) => k !== 'pipeline'); let last = 0, n = 0, ema = 16;
  const frame = (dt) => {
    G.uTime.value += dt; G.uDt.value = dt; G.uFrame.value = n++; renderer.info.reset();
    for (const [k, m] of order()) try { m.update?.(dt, ctx); } catch (e) { if (!m.__failed) { m.__failed = true; report(k + '.update', e); } }
    camera.updateMatrixWorld(); G.uCamPos.value.copy(camera.position);
    if (ctx.pipeline?.render) ctx.pipeline.render(dt, ctx); else renderer.render(scene, camera);
  };
  if (ctx.deterministic) { // reproducible screenshots: wait for assets, then a fixed number of fixed steps
    const N = +Q.get('frames') || 8; const idle = async () => { for (let c = 0; c < 3;) { await new Promise(r => setTimeout(r, 60)); c = assets.pending === 0 ? c + 1 : 0; } };
    await idle(); frame(1 / 60); await idle(); for (let i = 0; i < N; i++) { frame(1 / 60); await new Promise(r => setTimeout(r)); }
    boot.remove(); window.__STATS = { frames: N, problems, tris: renderer.info.render.triangles, calls: renderer.info.render.calls, textures: renderer.info.memory.textures, geometries: renderer.info.memory.geometries, tier: ctx.quality.name }; window.__READY = true; return;
  }
  await Promise.race([ctx.materials?.ready, new Promise(r => setTimeout(r, 15000))]); // shaders are compiled behind the loading screen, not in the first visible frames
  boot.classList.add('done'); setTimeout(() => boot.remove(), 900);
  renderer.setAnimationLoop(t => { // governor: trade internal resolution for frame time
    const dt = Math.min(.1, Math.max(.001, (t - (last || t)) / 1000)); last = t; ema += (dt * 1000 - ema) * .05;
    if (n % 45 === 44 && !document.hidden) { const q = ctx.quality; if (ema > 21) ctx.renderScale = Math.max(q.minScale, ctx.renderScale * .92); else if (ema < 14.5) ctx.renderScale = Math.min(1, ctx.renderScale * 1.04); }
    window.__STATS = { ms: +ema.toFixed(1), scale: +ctx.renderScale.toFixed(2), tris: renderer.info.render.triangles, calls: renderer.info.render.calls, problems }; frame(dt); if (n === 2) { window.__READY = true; ctx.emit('ready'); }
  });
}
main().catch(e => { window.__FATAL = e?.stack || String(e); report('boot', e); const t = boot?.querySelector('.boot-text'); if (t) t.textContent = 'טעינת המודל נכשלה · failed to load'; });
