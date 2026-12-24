// Lab of rtfx.js: ?scene=street|hall · time, wet, q (tier), rtfx (rays per pixel, 0 = off). window.__shot({...}) takes further pictures from the same page (live.mjs), window.__reload(n) new filter and trace shaders.
import * as THREE from 'three';
import { createStore, DEFAULTS } from '../../../core/store.js';
import { createAssets } from '../../../core/assets.js';
import { TIERS } from '../../../core/quality.js';
import * as frames from '../../../core/frames.js';
import { G } from '../../globals.js';
import * as S from './scene.js';
const Q = new URLSearchParams(location.search), problems = window.__PROBLEMS = [], report = (k, e) => { problems.push(k + ': ' + (e?.stack || e)); console.error(k, e?.stack || e); };
try {
  const canvas = document.getElementById('view'), renderer = new THREE.WebGLRenderer({ canvas, antialias: false, alpha: false, stencil: false, preserveDrawingBuffer: true }); renderer.autoClear = false; renderer.info.autoReset = false; renderer.setPixelRatio(1); renderer.setSize(innerWidth, innerHeight, false);
  const assets = createAssets(renderer), [levels, matDefs, offices] = await Promise.all([assets.json('data/levels.json'), assets.json('data/materials.json'), assets.jsonOpt('data/offices.json', [])]), scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(50, innerWidth / innerHeight, .1, 30000);
  const store = createStore({ ...DEFAULTS, time: +(Q.get('time') || 17.4), lights: Q.get('lights') || 'auto', weather: Q.has('wet') ? 'wet' : 'clear' }), events = new EventTarget();
  const ctx = window.__CTX = { THREE, renderer, canvas, scene, camera, store, assets, frames, levels, matDefs, offices, G, params: Q, deterministic: true, events, renderScale: 1, ffl: Object.fromEntries(levels.levels.map(l => [l.id, l.ffl])), emit: (type, detail) => events.dispatchEvent(new CustomEvent(type, { detail })), modules: {}, report, tier: Q.get('q') || 'high', get quality() { return { name: ctx.tier, ...TIERS[ctx.tier] }; }, wet: Q.has('wet') ? +Q.get('wet') : undefined };
  const names = [['pipeline', '../../pipeline.js'], ['materials', '../../materials.js'], ['sky', '../../sky.js'], ['instancer', '../../instancer.js'], ['rt', '../../../rt/index.js'], ['rtfx', '../../rtfx.js']];
  for (const [k, p] of names) try { ctx[k] = ctx.modules[k] = await (await import(p)).create(ctx); if (ctx[k]?.group) scene.add(ctx[k].group); } catch (e) { report(k, e); }
  for (const s of (Q.get('scene') || 'street').split(',')) for (const n of S[s](ctx)) { const r = ctx.materials.prepare(n); for (const [name, o] of r.byName) if (/^L\d\d/.test(name)) o.position.y = ctx.ffl[name.slice(0, 3)]; r.object.updateMatrixWorld(true); scene.add(r.object); }
  const aim = (eye, look, fov) => { camera.position.copy(frames.b2three(...eye)); camera.lookAt(frames.b2three(...look)); if (fov) camera.fov = fov; camera.updateProjectionMatrix(); }; aim(...S.VIEWS[Q.get('view') || (Q.get('scene') === 'hall' ? 'hall' : 'street')]); ctx.pipeline.resize(innerWidth, innerHeight);
  let n = 0; const frame = (dt = 1 / 60) => { G.uTime.value += dt; G.uDt.value = dt; G.uFrame.value = n++; renderer.info.reset(); for (const [k] of names) if (k !== 'pipeline') try { ctx[k]?.update?.(dt, ctx); } catch (e) { report(k + '.update', e); } if (ctx.wet !== undefined) G.uWet.value = ctx.wet; camera.updateMatrixWorld(); G.uCamPos.value.copy(camera.position); ctx.pipeline.render(dt, ctx); };
  const gl = renderer.getContext(), finish = () => gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(4)), idle = async () => { for (let c = 0; c < 3;) { await new Promise(r => setTimeout(r, 40)); c = assets.pending === 0 ? c + 1 : 0; } };
  await idle(); frame(); await idle(); frame(); finish();
  /** { view | cam, look, fov, time, wet, ev, lights, q, on: rtfx on/off, show: view of rtfx, debug: view of the pipeline, frames, keep: do not start afresh, move: [dx, dy, dz] per frame, js } */
  window.__shot = async o => {
    if (o.q && o.q !== ctx.tier) { ctx.tier = o.q; store.set({ quality: o.q }); } if (o.view) aim(...S.VIEWS[o.view]); if (o.cam) aim(o.cam, o.look, o.fov); const ch = {}; for (const k of ['time', 'ev', 'lights']) if (o[k] !== undefined) ch[k] = o[k]; if (Object.keys(ch).length) store.set(ch);
    if (o.wet !== undefined) ctx.wet = o.wet; if (o.on !== undefined && ctx.rtfx) ctx.rtfx.enabled = o.on; ctx.rtfx?.setView(o.show || ''); ctx.pipeline.setView(o.debug || ''); if (o.js) await (0, eval)(`(async (ctx, S, THREE) => { ${o.js} })`)(ctx, S, THREE);
    if (!o.keep) { ctx.pipeline.invalidateShadows(); ctx.pipeline.history.reset(); ctx.rtfx?.reset(); } await idle(); const t = performance.now(), N = o.frames || 6; for (let i = 0; i < N; i++) { if (o.move) { camera.position.x += o.move[0]; camera.position.y += o.move[2]; camera.position.z -= o.move[1]; } frame(); if (i % 4 === 3) { finish(); await new Promise(r => setTimeout(r)); } } await idle(); finish();
    const e = gl.getError(); if (e) problems.push('gl error ' + e); return { ms: Math.round((performance.now() - t) / N), exposure: +G.uExposure.value.toPrecision(3), rt: ctx.rt?.stats?.triangles, room: ctx.rt?.stats?.room, rtfx: ctx.rtfx?.stats, still: ctx.pipeline.stats.still, problems: problems.splice(0) };
  };
  window.__reload = async v => { const dir = new URL('../../glsl/', import.meta.url).href, made = {}; const load = async f => { if (made[f]) return made[f]; let t = await (await fetch(dir + f + '?v=' + v)).text(); for (const m of [...t.matchAll(/from '\.\/([\w.]+)'/g)]) t = t.replace(m[0], `from '${/^rtfx_/.test(m[1]) ? await load(m[1]) : dir + m[1]}'`); return made[f] = URL.createObjectURL(new Blob([t], { type: 'text/javascript' })); };
    const all = {}; for (const f of ['rtfx_trace.glsl.js', 'rtfx_filter.glsl.js', 'rtfx_gather.glsl.js']) try { Object.assign(all, await import(await load(f))); } catch (e) { if (f !== 'rtfx_gather.glsl.js') throw e; } ctx.rtfx.swap(all); return 'reloaded ' + v; };
  /** samplers per program whose name matches */
  window.__samplers = re => { const T = new Set([gl.SAMPLER_2D, gl.SAMPLER_3D, gl.SAMPLER_CUBE, gl.SAMPLER_2D_ARRAY, gl.SAMPLER_2D_SHADOW, gl.SAMPLER_2D_ARRAY_SHADOW, gl.UNSIGNED_INT_SAMPLER_2D, gl.INT_SAMPLER_2D]); return renderer.info.programs.filter(p => new RegExp(re).test(p.name)).map(p => { const a = []; for (let i = 0, k = gl.getProgramParameter(p.program, gl.ACTIVE_UNIFORMS); i < k; i++) { const u = gl.getActiveUniform(p.program, i); if (T.has(u.type)) a.push(u.name + (u.size > 1 ? '*' + u.size : '')); } return [p.name, a.length, a.join(' ')]; }); };
  window.__STATS = { problems, tris: renderer.info.render.triangles, rt: ctx.rt?.stats, rtfx: ctx.rtfx?.stats }; window.__READY = true;
} catch (e) { window.__FATAL = e.stack || String(e); console.error(e); }
