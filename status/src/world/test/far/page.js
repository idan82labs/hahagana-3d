// Stand-alone page of the far view: pipeline + sky + far. window.__shot({ cam: [x, y, z] (building frame), bearing, elev, fov, time, frames }) draws one picture.
import * as THREE from 'three';
import { createStore, DEFAULTS } from '../../../core/store.js';
import { createAssets } from '../../../core/assets.js';
import { TIERS } from '../../../core/quality.js';
import { b2three, fromBearing } from '../../../core/frames.js';
import { G } from '../../../render/globals.js';
const Q = new URLSearchParams(location.search), problems = window.__PROBLEMS = [];
try {
  const canvas = document.getElementById('view'), renderer = new THREE.WebGLRenderer({ canvas, antialias: false, alpha: false, stencil: false, preserveDrawingBuffer: true }); renderer.autoClear = false; renderer.info.autoReset = false; renderer.outputColorSpace = THREE.SRGBColorSpace; renderer.toneMapping = THREE.NoToneMapping; renderer.setPixelRatio(1); renderer.setSize(innerWidth, innerHeight, false);
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(50, innerWidth / innerHeight, .1, 30000), q = Q.get('q') || 'high', store = createStore({ ...DEFAULTS, time: +(Q.get('time') || 10), quality: q }), assets = createAssets(renderer);
  const ctx = window.__CTX = { THREE, renderer, canvas, scene, camera, store, assets, G, params: Q, deterministic: true, events: new EventTarget(), renderScale: 1, emit() {}, report: (k, e) => { problems.push(k + ': ' + (e?.stack || e)); console.error(k, e?.stack || e); }, quality: { name: q, ...TIERS[q] } }; const T = [performance.now()], tick = n => { T.push(performance.now()); console.info(n, Math.round(T.at(-1) - T.at(-2))); };
  ctx.pipeline = await (await import('../../../render/pipeline.js')).create(ctx); if (Q.get('sky') !== '0') { ctx.sky = await (await import('../../../render/sky.js')).create(ctx); scene.add(ctx.sky.group); } tick('pipeline, sky');
  ctx.far = await (await import('../../far.js')).create(ctx); scene.add(ctx.far.group); tick('far'); let n = 0;
  if (Q.get('hero') !== '0') { const { heroStandIn } = await import('./hero.js'); scene.add(await heroStandIn(ctx)); }
  window.__frame = (dt = 1 / 60) => { G.uTime.value += dt; G.uDt.value = dt; G.uFrame.value = n++; renderer.info.reset(); ctx.sky?.update(dt); ctx.far.update(dt, ctx); ctx.pipeline.render(dt, ctx); };
  window.__shot = o => {
    const t0 = performance.now(); if (o.w) { renderer.setSize(o.w, o.h, false); ctx.pipeline.resize(o.w, o.h); camera.aspect = o.w / o.h; } camera.fov = o.fov || 50; camera.position.copy(b2three(...o.cam)); const d = fromBearing(o.bearing, o.elev || 0); camera.lookAt(camera.position.clone().add(d)); camera.updateProjectionMatrix(); camera.updateMatrixWorld(); G.uCamPos.value.copy(camera.position); store.set({ time: o.time ?? store.get('time') }); if (o.ev !== undefined) store.set({ ev: o.ev });
    ctx.pipeline.history?.reset?.(); if (o.hide) ctx.far.group.children.forEach(m => { m.visible = !o.hide.includes(m.name.split(':')[1]); }); for (let i = 0; i < (o.frames || 6); i++) window.__frame(); const gl = renderer.getContext(), e = gl.getError(); if (e) problems.push('gl error ' + e); return { ms: Math.round(performance.now() - t0), draws: ctx.pipeline.stats.draws, tris: ctx.pipeline.stats.tris, exposure: +G.uExposure.value.toPrecision(3), problems };
  };
  ctx.pipeline.resize(innerWidth, innerHeight); window.__STATS = { problems, far: ctx.far.stats() }; window.__READY = true;
} catch (e) { window.__FATAL = e.stack || String(e); console.error(e); }
