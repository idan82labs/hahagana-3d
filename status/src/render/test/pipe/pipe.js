// Stand-alone page for the frame graph. ?cam=x,y,z&look=x,y,z (B frame) &fov &time=day|dusk|night &q &frames &view &move=dx,dy,dz (metres per frame)
import * as THREE from 'three';
import { createStore, DEFAULTS } from '../../../core/store.js';
import { TIERS } from '../../../core/quality.js';
import { b2three } from '../../../core/frames.js';
import { G } from '../../globals.js';
import { create } from '../../pipeline.js';
import { buildScene, SKYU } from './scene.js';
const Q = new URLSearchParams(location.search), num = s => s.split(',').map(Number), problems = window.__PROBLEMS = [];
try {
  const canvas = document.getElementById('view'), renderer = new THREE.WebGLRenderer({ canvas, antialias: false, alpha: false, stencil: false, preserveDrawingBuffer: true }); renderer.autoClear = false; renderer.info.autoReset = false; renderer.setPixelRatio(1); renderer.setSize(innerWidth, innerHeight, false);
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(+(Q.get('fov') || 50), innerWidth / innerHeight, .1, 30000), q = Q.get('q') || 'high', store = createStore({ ...DEFAULTS, ev: +(Q.get('ev') || 0) });
  const ctx = window.__CTX = { THREE, renderer, canvas, scene, camera, store, G, params: Q, deterministic: Q.has('frames'), events: new EventTarget(), renderScale: +(Q.get('scale') || 1), report: (k, e) => { problems.push(k + ': ' + (e?.stack || e)); console.error(k, e?.stack || e); }, get quality() { return { name: q, ...TIERS[q] }; } };
  const eye = b2three(...num(Q.get('cam') || '-16,-72,1.4')), look = b2three(...num(Q.get('look') || '36,6,19')); camera.position.copy(eye); camera.lookAt(look); camera.updateProjectionMatrix();
  const time = Q.get('time') || 'day', sd = Q.has('sun') ? num(Q.get('sun')) : time === 'day' ? [-.35, -.62, .55] : [-.7, -.5, .05]; G.uSunDir.value.copy(b2three(...sd)).normalize();
  if (time === 'day') { G.uSunE.value.set(92, 86, 74); G.uLampA.value.set(1, 1, 1, 1); } else { G.uSunE.value.set(0, 0, 0); SKYU.uHor.value.set(.16, .11, .12); SKYU.uZen.value.set(.018, .035, .085); SKYU.uGround.value.set(.02, .02, .022); if (time === 'night') { SKYU.uHor.value.multiplyScalar(.05); SKYU.uZen.value.multiplyScalar(.05); } }
  const pipe = ctx.pipeline = window.__PIPE = await create(ctx); window.__SCENE = buildScene(scene, { noglass: Q.has('noglass'), far: Q.get('far') !== '0' }); if (Q.has('ambient')) { window.__SCENE.main.defines = { AMBIENT_ONLY: 1 }; }
  pipe.resize(innerWidth, innerHeight); const mv = Q.has('move') ? num(Q.get('move')) : null, N = +(Q.get('frames') || 8); let n = 0;
  window.__frame = (dt = 1 / 60) => { G.uTime.value += dt; G.uDt.value = dt; G.uFrame.value = n++; renderer.info.reset(); pipe.render(dt, ctx); };
  const dm = mv ? b2three(...mv) : null; if (dm) { camera.position.addScaledVector(dm, -N); } // the last frame always ends at `cam`
  for (let i = 0; i < N; i++) { if (dm) { camera.position.add(dm); if (Q.has('track')) camera.lookAt(look); } window.__frame(); await new Promise(r => setTimeout(r)); }
  if (Q.has('refao')) { const { referenceAO } = await import('./ref.js'), S = window.__SCENE, u = pipe.gfx, W = innerWidth, H = innerHeight, o = await referenceAO(scene, camera, W, H, +(Q.get('r0') || .8), +(Q.get('r1') || 2.6), +(Q.get('refao') || 100)); const c = document.createElement('canvas'); c.width = W; c.height = H; c.style.cssText = 'position:fixed;inset:0'; const x = c.getContext('2d'), d = x.createImageData(W, H); for (let i = 0; i < W * H; i++) { d.data[i * 4] = d.data[i * 4 + 1] = d.data[i * 4 + 2] = o[i]; d.data[i * 4 + 3] = 255; } x.putImageData(d, 0, 0); document.body.append(c); }
  const e = renderer.getContext().getError(); if (e) problems.push('gl error ' + e); window.__STATS = { problems, ...pipe.stats, exposure: G.uExposure.value }; window.__READY = true;
} catch (e) { window.__FATAL = e.stack || String(e); console.error(e); }
