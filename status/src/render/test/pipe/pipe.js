// Stand-alone page for the frame graph. ?cam=x,y,z&look=x,y,z (B frame) &fov &time=day|dusk|night &q &frames &view &move=dx,dy,dz (metres per frame)
// &win=x,y,W,H: the page shows only the window at pixel x,y of a W x H picture (close-ups at full pixel density for little work)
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
  if (Q.has('win')) { const [x, y, FW, FH] = num(Q.get('win')); camera.aspect = FW / FH; camera.setViewOffset(FW, FH, x, y, innerWidth, innerHeight); }
  if (Q.has('shift')) { const [x, y] = num(Q.get('shift')); camera.view = { enabled: true, fullWidth: 1, fullHeight: 1, offsetX: x / 2, offsetY: -y / 2, width: 1, height: 1 }; camera.updateProjectionMatrix(); } // shifted lens exactly as nav/rig.js sets it
  const time = Q.get('time') || 'day', sd = Q.has('sun') ? num(Q.get('sun')) : time === 'day' ? [-.35, -.62, .55] : [-.7, -.5, .05]; G.uSunDir.value.copy(b2three(...sd)).normalize();
  if (time === 'day') { G.uSunE.value.set(92, 86, 74); G.uLampA.value.set(1, 1, 1, 1); } else { G.uSunE.value.set(0, 0, 0); SKYU.uHor.value.set(.16, .11, .12); SKYU.uZen.value.set(.018, .035, .085); SKYU.uGround.value.set(.02, .02, .022); if (time === 'night') { SKYU.uHor.value.multiplyScalar(.05); SKYU.uZen.value.multiplyScalar(.05); } }
  const pipe = ctx.pipeline = window.__PIPE = await create(ctx); window.__SCENE = buildScene(scene, { mirror: +(Q.get('mirror') || 0), noglass: Q.has('noglass'), far: Q.get('far') !== '0', canopy: Q.has('canopy') }); if (Q.has('ambient')) { window.__SCENE.main.defines = { AMBIENT_ONLY: 1 }; }
  if (Q.has('many')) { // CPU cost: N separate small meshes sharing 12 materials
    const { Boxes } = await import('./scene.js'), S = window.__SCENE, n = +Q.get('many'), mats = Array.from({ length: 12 }, () => S.main.clone()); mats.forEach(m => { m.uniforms = S.main.uniforms; }); for (let i = 0; i < n; i++) { const b = new Boxes(), x = (i % 40) * 1.7, y = 1 + Math.floor(i / 40) * 1.8; b.box(-.4, -.4, -.4, .4, .4, .4, [.3 + .5 * Math.random(), .4, .4]); const m = new THREE.Mesh(b.geo(), mats[i % 12]); m.position.set(x, y, 2); m.userData.depthMaterial = S.depth; m.userData.shadowMaterial = S.shadow; scene.add(m); } pipe.collect();
  }
  pipe.resize(innerWidth, innerHeight); const mv = Q.has('move') ? num(Q.get('move')) : null, N = +(Q.get('frames') || 8); let n = 0;
  window.__frame = (dt = 1 / 60) => { G.uTime.value += dt; G.uDt.value = dt; G.uFrame.value = n++; renderer.info.reset(); pipe.render(dt, ctx); };
  const dm = mv ? b2three(...mv) : null; if (dm) { camera.position.addScaledVector(dm, -N); } // the last frame always ends at `cam`
  const gl = renderer.getContext(), yaw = +(Q.get('yaw') || 0) * Math.PI / 180, up = new THREE.Vector3(0, 1, 0), W0 = innerWidth, H0 = innerHeight; if (yaw) camera.rotateOnWorldAxis(up, -yaw * N); // `yaw` degrees per frame
  const floats = rt => { renderer.setRenderTarget(rt); const f = new Float32Array(rt.width * rt.height * 4); gl.readPixels(0, 0, rt.width, rt.height, gl.RGBA, gl.FLOAT, f); renderer.setRenderTarget(null); return f; }, b64 = a => { const b = new Uint8Array(a.buffer, a.byteOffset, a.byteLength); let s = ''; for (let i = 0; i < b.length; i += 32768) s += String.fromCharCode.apply(null, b.subarray(i, i + 32768)); return btoa(s); };
  window.__dump = (k = 'output') => b64(floats(pipe.targets[k])); const K = +(Q.get('seq') || 0), seq = window.__SEQ = []; // `seq=K`: keep the last K canvas images
  if (Q.has('ss')) { // brute-force reference: k x k sub-pixel offsets without TAA, averaged in linear radiance
    const k = +Q.get('ss'), acc = new Float64Array(W0 * H0 * 4); pipe.taa.enabled = false; for (let i = 0; i < k * k; i++) { camera.setViewOffset(W0, H0, ((i % k) + .5) / k - .5, (Math.floor(i / k) + .5) / k - .5, W0, H0); window.__frame(); const f = floats(pipe.targets.output); for (let j = 0; j < f.length; j++) acc[j] += f[j]; await new Promise(r => setTimeout(r)); }
    const out = new Float32Array(acc.length); for (let j = 0; j < out.length; j++) out[j] = acc[j] / (k * k); window.__dump = () => b64(out);
  } else for (let i = 0; i < N; i++) { if (dm) { camera.position.add(dm); if (Q.has('track')) camera.lookAt(look); } if (yaw) camera.rotateOnWorldAxis(up, yaw); window.__frame(); if (i >= N - K) { const b = new Uint8Array(W0 * H0 * 4); gl.bindFramebuffer(gl.FRAMEBUFFER, null); renderer.setRenderTarget(null); gl.readPixels(0, 0, W0, H0, gl.RGBA, gl.UNSIGNED_BYTE, b); seq.push(b); } await new Promise(r => setTimeout(r)); }
  if (K) window.__seq = () => { const a = new Uint8Array(W0 * H0 * 4 * seq.length); seq.forEach((b, i) => a.set(b, i * b.length)); return b64(a); };
  if (Q.has('refao')) { const { referenceAO } = await import('./ref.js'), S = window.__SCENE, u = pipe.gfx, W = innerWidth, H = innerHeight, o = await referenceAO(scene, camera, W, H, +(Q.get('r0') || .8), +(Q.get('r1') || 2.6), +(Q.get('refao') || 100)); const c = document.createElement('canvas'); c.width = W; c.height = H; c.style.cssText = 'position:fixed;inset:0'; const x = c.getContext('2d'), d = x.createImageData(W, H); for (let i = 0; i < W * H; i++) { d.data[i * 4] = d.data[i * 4 + 1] = d.data[i * 4 + 2] = o[i]; d.data[i * 4 + 3] = 255; } x.putImageData(d, 0, 0); document.body.append(c); }
  const e = renderer.getContext().getError(); if (e) problems.push('gl error ' + e); window.__STATS = { problems, ...pipe.stats, exposure: G.uExposure.value }; window.__READY = true;
} catch (e) { window.__FATAL = e.stack || String(e); console.error(e); }
