// Pictures that go from the real-time renderer to the photo and back.
//   skyPicture(renderer, w)            sky, clouds and skyline all around as RGB9E5, in the layout of Far in engine/crates/rt-wasm/src/photo.rs; skyBands: generator, the same in thin bands so that the page can draw in between, on demand with a second, small picture below it: the sky as a lamp
//   warm(renderer, passes)             compiles the shaders of this file and `passes` ahead of time without holding up the page
//   readTextures(ctx, sets, budget)    generator -> [{ set, map, size, px }]: the texture sets as RGBA8, read back from the GPU in the size the picture needs
//   createStage(ctx)                   what stands on the screen while a photo is made: { capture, size, background, windows, leave, low, block, compose, source, ready, dispose }
import * as THREE from 'three';
import { G } from '../render/globals.js';
import { COMMON } from '../render/glsl/common.glsl.js';
import { SKY, SKY_HD, SKY_LIGHT } from '../render/sky.js';
import { FAR_PANO } from '../world/far_pano.glsl.js';
import { BEYOND } from '../render/exposure.js';
import { pass, draw, guard, target2D } from '../render/sky/gpu.js';

const SCALE = 1 / 32, near = { minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter };

let sky = null; // this pass stays: every other hour needs it again
const skyPass = () => sky ||= pass('photo', /* glsl */`${COMMON}${SKY}${SKY_HD}${SKY_LIGHT}${FAR_PANO} uniform vec4 uSize; /* size of the whole picture, scale, first row of this band */ uniform bool uLamp; layout(location=0) out highp uvec4 o;
uint e5(vec3 c) { c = clamp(c, 0., 65408.); float m = max(max3(c), 1.6e-5), e = max(floor(log2(m)) + 16., 0.), d = exp2(e - 24.); if (floor(m / d + .5) >= 512.) { d *= 2.; e += 1.; } uvec3 q = uvec3(floor(c / d + .5)); return q.r | q.g << 9u | q.b << 18u | uint(e) << 27u; }
vec3 around(vec3 d) { vec4 e = farPano(d); return (uLamp ? skyLit(d, textureLod(uEnv, d, 0.)) : skyRadianceHD(d)) * (1. - e.a) + e.rgb; } // uLamp: what surfaces are lit by, without the graduated filter that only the eye looks through
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy); float t = 2. * (float(p.y) + uSize.w + .5) / uSize.y - 1., a = abs(t), el = (a < .5 ? a * 24. : 12. + (a - .5) * 156.) * sign(t) * PI / 180.;
  uint q[4]; for (int i = 0; i < 4; i++) { float az = (float(p.x * 4 + i) + .5) / uSize.x * TAU; vec3 d = vec3(cos(el) * cos(az), sin(el), cos(el) * sin(az)); q[i] = e5(around(d) * uSize.z); } o = uvec4(q[0], q[1], q[2], q[3]);
}`, { ...G, uSize: { value: new THREE.Vector4() }, uLamp: { value: false } });
/** w, w / 4: size of the picture; lamp: rows of the second one, whose pixels follow those of the first */
export function* skyBands(renderer, w, n = 16, lamp = 0) {
  const h = w / 4, rows = h / n, gl = renderer.getContext(), m = skyPass(), rt = new THREE.WebGLRenderTarget(w / 4, rows, { ...near, format: THREE.RGBAIntegerFormat, type: THREE.UnsignedIntType, internalFormat: 'RGBA32UI', depthBuffer: false, generateMipmaps: false }), px = new Uint32Array(w * (h + lamp)), u = m.uniforms;
  try { for (let y = 0; y < h + lamp; y += rows) { const l = y >= h, k = l ? Math.min(rows, h + lamp - y) : rows; u.uLamp.value = l; u.uSize.value.set(w, l ? lamp : h, 1 / SCALE, l ? y - h : y); m.uniformsNeedUpdate = true; guard(renderer, () => { draw(renderer, m, rt); gl.readPixels(0, 0, w / 4, k, gl.RGBA_INTEGER, gl.UNSIGNED_INT, px, y * w); }); yield 'sky'; } } finally { rt.dispose(); } return { w, h, lamp, px, scale: SCALE };
}
export function skyPicture(renderer, w, lamp = 0) { const g = skyBands(renderer, w, 1, lamp); for (;;) { const q = g.next(); if (q.done) return q.value; } }
export async function warm(renderer, passes = []) {
  const s = new THREE.Scene(), g = new THREE.BufferGeometry(), rt = target2D(1, 1), was = renderer.getRenderTarget(); g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(9), 3)); for (const m of [skyPass(), ...passes]) s.add(new THREE.Mesh(g, m));
  let done; renderer.setRenderTarget(rt); try { done = renderer.compileAsync(s, new THREE.Camera()); } finally { renderer.setRenderTarget(was); } try { await done; } finally { rt.dispose(); g.dispose(); } // the page draws while the driver is at work
}

const KINDS = ['albedo', 'normal', 'arh'];
/** sets: [{ set, atlas, texels }] with the number of texels per side that the picture can show; budget: bytes for all of them */
export function* readTextures(ctx, sets, budget, small = false) {
  const { renderer, materials: M } = ctx, T = M.textures, leaves = new Map(); ctx.scene.traverse(o => { for (const m of [o.material].flat()) { const v = m?.userData?.variant; if (v?.atlas && m.uniforms?.uAtlasAlb && !leaves.has(v.atlas)) leaves.set(v.atlas, m.uniforms); } });
  const list = []; for (const s of sets) {
    const u = s.atlas ? leaves.get(s.set) : null, i = s.atlas ? -1 : T.layer.get(s.set), whole = s.atlas || T.isReady(s.set); if (s.atlas ? !(u && u.uAtlasAlb.value.image?.width > 1) : i === undefined || !(whole || T.at?.(s.set) >= 0)) continue; // nothing there: average colour, as on the screen
    const full = s.atlas ? u.uAtlasAlb.value.image.width : whole ? T.arrays.albedo.size >> (T.finest?.(s.set) || 0) : 128 /* the small version, mat_textures.js */, want = Math.min(full, small ? 256 : 1024, Math.max(64, 2 ** Math.round(Math.log2(Math.max(s.texels, 1))))); list.push({ ...s, layer: i, u, size: s.cut ? Math.max(want, Math.min(full, 256)) : want });
  }
  const cost = q => q.size * q.size * 4 * 1.34 * 1.5; for (let sum; (sum = list.reduce((a, q) => a + cost(q), 0)) > budget;) { const q = list.filter(q => q.size > 64).sort((a, b) => b.size / b.texels - a.size / a.texels || b.size - a.size)[0]; if (!q) break; q.size /= 2; } // the one with the most texels per pixel gives way
  // the first row is the top of the picture: tiling sets are stored from the bottom up (pipeline/textures/encode.py), leaf atlases from the top down
  const mk = arr => pass('photo:read', `precision highp float; precision highp sampler2D; precision highp sampler2DArray; uniform ${arr ? 'sampler2DArray' : 'sampler2D'} uTex; uniform vec3 uPar; in vec2 vUv; layout(location=0) out vec4 o; void main() { o = textureLod(uTex, ${arr ? 'vec3(vUv.x, 1. - vUv.y, uPar.x)' : 'vUv'}, uPar.y); if (uPar.z < -.5 && o.b < .25) o.b = .5 + .5 * sqrt(max(1. - dot(o.xy * 2. - 1., o.xy * 2. - 1.), 0.)); if (uPar.z > 1.5) o.a = o.r; if (uPar.z > .5) o.rgb = mix(o.rgb * 12.92, 1.055 * pow(max(o.rgb, vec3(0.)), vec3(1. / 2.4)) - .055, step(vec3(.0031308), o.rgb)); }`, { uTex: { value: null }, uPar: { value: new THREE.Vector3() } });
  const A = mk(true), B = mk(false), targets = new Map(), out = []; try {
    for (const q of list) {
      for (const [k, map] of KINDS.entries()) {
        const m = q.atlas ? B : A, tex = q.atlas ? [q.u.uAtlasAlb, q.u.uAtlasNrm, q.u.uAtlasArh][k].value : T.arrays[map].tex, full = q.atlas ? tex.image?.width || 1 : T.arrays[map].size; if (full < 2 || (q.only && q.only !== map)) continue; const size = Math.min(full, k ? Math.max(q.size / 2, 64) : q.size), px = new Uint8Array(size * size * 4);
        let rt = targets.get(size); if (!rt) targets.set(size, rt = target2D(size, size, { ...near, type: THREE.UnsignedByteType })); m.uniforms.uTex.value = tex; m.uniforms.uPar.value.set(q.layer, Math.log2(full / size), k ? (k === 1 ? -1 : 0) : q.cut && !q.atlas ? 2 : 1); // normal maps may hold x and y alone; mesh cloth is open where its colour map is darker than the threshold (render/glsl/uber.glsl.js, CUTOUT)
        guard(renderer, () => { draw(renderer, m, rt); renderer.readRenderTargetPixels(rt, 0, 0, size, size, px); }); out.push({ set: q.set, map, size, px, cut: q.cut }); yield 'textures';
      }
    }
  } finally { A.dispose(); B.dispose(); for (const t of targets.values()) t.dispose(); } return out;
}

// ================================================================ what the visitor sees meanwhile
export function createStage(ctx) {
  const { renderer, pipeline: P, scene } = ctx, gl = renderer.getContext(), copy = pass('photo:copy', 'precision highp float; precision highp sampler2D; uniform sampler2D uTex; in vec2 vUv; layout(location=0) out vec4 o; void main() { o = vec4(min(textureLod(uTex, vUv, 0.).rgb, vec3(6e4)), 1.); }', { uTex: { value: null } });
  let W = 0, H = 0, still = null, back = null, out = null, full = null, low = null, ready = false, dirty = true, far = null, view = null;
  // seen from a room the view through the windows is held back (render/exposure.js). A photo does that itself, with a mask as fine as the picture: the pipeline's own needs the depth of the scene, which is not drawn any more
  const outside = pass('photo:windows', `${COMMON}${BEYOND} uniform vec4 uPx; in vec2 vUv; layout(location=0) out vec4 o; void main() { float m = 0.; for (int i = 0; i < 4; i++) { vec2 q = vUv + (vec2(i & 1, i >> 1) - .5) * uPx.xy; float d = textureLod(uSceneDepth, q, 0.).r; m += isSkyDepth(d) || !here(worldFromDepth(q, d)) ? .25 : 0.; } o = vec4(m * uPx.z); }`, { ...G, uPx: { value: new THREE.Vector4() } }, { blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor, transparent: true });
  /** two textures for the 8 numbers per pixel of Tracer.finish: radiance + distance, share of the background + cover (-1 = nothing yet) */
  const film = (w, h, filter) => ['a', 'b'].map(() => { const t = gl.createTexture(), S = renderer.state, x = new THREE.ExternalTexture(t); S.activeTexture(gl.TEXTURE0); S.bindTexture(gl.TEXTURE_2D, t); gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA16F, w, h); for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, k, filter); for (const k of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, k, gl.CLAMP_TO_EDGE); return { x, t, w, h }; });
  const drop = f => f?.forEach(q => { gl.deleteTexture(q.t); q.x.dispose(); });
  function upload(f, x, y, w, h, data) { // rows from the top, as the engine has them -> textures with the bottom row first
    const a = new Float32Array(w * h * 4), b = new Float32Array(w * h * 4); for (let j = 0; j < h; j++) for (let i = 0, s = j * w * 8, d = (h - 1 - j) * w * 4; i < w; i++, s += 8, d += 4) { a[d] = Math.min(data[s], 6e4); a[d + 1] = Math.min(data[s + 1], 6e4); a[d + 2] = Math.min(data[s + 2], 6e4); a[d + 3] = Math.min(data[s + 3], 6e4); b[d] = data[s + 4]; b[d + 1] = data[s + 5]; b[d + 2] = data[s + 6]; b[d + 3] = data[s + 7]; }
    const S = renderer.state; S.activeTexture(gl.TEXTURE0); renderer.state.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false); renderer.state.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false); renderer.state.pixelStorei(gl.UNPACK_ALIGNMENT, 4);
    f.forEach((q, k) => { S.bindTexture(gl.TEXTURE_2D, q.t); gl.texSubImage2D(gl.TEXTURE_2D, 0, x, q.h - y - h, w, h, gl.RGBA, gl.FLOAT, k ? b : a); });
  }
  // traced = light from everything near, share = how much of the far view shows through; haze as in the real-time shaders
  const mix = pass('photo:mix', /* glsl */`${COMMON}${SKY} uniform sampler2D uA, uB, uLowA, uLowB, uBack, uStill, uView; uniform mat4 uCam; uniform vec4 uLens; uniform vec4 uHave; uniform vec4 uHold; in vec2 vUv; layout(location=0) out vec4 o; // uLens: half width and height of the picture at 1 m, its middle; uHave: full, low, background, split; uHold: gain of the view through the windows, the one that uStill and the one that uBack already have, mask there
vec4 cubic(sampler2D t, vec2 uv) { vec2 s = vec2(textureSize(t, 0)), p = uv * s - .5, f = fract(p), i = floor(p) + .5; vec2 w0 = (1. - f) * (1. - f) * (1. - f) / 6., w1 = 2. / 3. - .5 * f * f * (2. - f), w3 = f * f * f / 6., w2 = 1. - w0 - w1 - w3, g0 = w0 + w1, g1 = w2 + w3, h0 = (i - 1. + w1 / g0) / s, h1 = (i + 1. + w3 / g1) / s;
  return (textureLod(t, h0, 0.) * g0.x + textureLod(t, vec2(h1.x, h0.y), 0.) * g1.x) * g0.y + (textureLod(t, vec2(h0.x, h1.y), 0.) * g0.x + textureLod(t, h1, 0.) * g1.x) * g1.y; }
void main() {
  vec4 a = vec4(0.), b = vec4(0., 0., 0., -1.); if (uHave.x > .5) { ivec2 p = ivec2(vUv * vec2(textureSize(uA, 0))); b = texelFetch(uB, p, 0); a = texelFetch(uA, p, 0); }
  if (b.a < 0.) { if (uHave.y < .5) { o = vec4(textureLod(uStill, vUv, 0.).rgb, 1.); return; } a = cubic(uLowA, vUv); b = cubic(uLowB, vUv); }
  vec2 q = (vUv * 2. - 1.) * uLens.xy + uLens.zw; vec3 c = a.rgb, d = mat3(uCam) * vec3(q, -1.), eye = uCam[3].xyz; float k = saturate(b.a);
  if (k > 0. && a.a > 0.) { vec3 t = applyAerial(vec3(0.), eye + normalize(d) * a.a), f = applyAerial(vec3(1.), eye + normalize(d) * a.a) - t; c = c * f + t * k; }
  if (uHave.w > .5) c += b.rgb * (uHave.z > .5 ? textureLod(uBack, vUv, 0.).rgb / uHold.z : textureLod(uStill, vUv, 0.).rgb / uHold.y);
  if (uHold.w > .5) { float m = saturate(textureLod(uView, vUv, 0.).r); c *= mix(1., uHold.x, m / (m + (1. - m) * uHold.x + 1e-6)); } // at an edge the part outside is brighter than the part in the room by about as much as it is held back
  o = vec4(min(max(c, vec3(0.)), vec3(6e4)), 1.);
}`, { ...G, uA: { value: null }, uB: { value: null }, uLowA: { value: null }, uLowB: { value: null }, uBack: { value: null }, uStill: { value: null }, uView: { value: null }, uCam: { value: new THREE.Matrix4() }, uLens: { value: new THREE.Vector4() }, uHave: { value: new THREE.Vector4() }, uHold: { value: new THREE.Vector4(1, 1, 1, 0) } }), hold = mix.uniforms.uHold.value;
  const heroes = () => { const s = new Set(); scene.traverse(o => { const u = o.userData; if (!(o.isMesh || o.isPoints || o.isLine) || u.far || u.sky) return; for (const m of [o.material, u.depthMaterial].flat()) if (m) { s.add(m); for (const g of Object.values(m.userData?.glass || {})) s.add(g); } }); scene.traverse(o => { if (o.userData.far || o.userData.sky) for (const m of [o.material, o.userData.depthMaterial].flat()) s.delete(m); }); return s; };
  const self = {
    get source() { return out; },
    /** keeps the picture on the screen (linear, before the display transform) */
    capture() { const t = P.targets.output; still?.dispose(); still = target2D(t.width, t.height); copy.uniforms.uTex.value = t.textures?.[0] || t.texture; copy.uniformsNeedUpdate = true; guard(renderer, () => draw(renderer, copy, still)); hold.x = hold.y = G.uPull?.value ?? 1; hold.w = 0; return still; },
    size(w, h, div) { W = w; H = h; self.release(); full = film(w, h, gl.NEAREST); low = film(Math.ceil(w / div), Math.ceil(h / div), gl.LINEAR); out = target2D(w, h); self.clear(); },
    clear() { ready = false; if (!full) return; const n = new Float32Array(W * 64 * 8).fill(0); for (let i = 7; i < n.length; i += 8) n[i] = -1; for (let y = 0; y < H; y += 64) upload(full, 0, y, W, Math.min(64, H - y), n); mix.uniforms.uHave.value.set(0, 0, 0, 1); dirty = true; },
    /** the far view alone, `total` times resolved over itself, for about `budget` ms per call; true when it is finished. The building only becomes invisible to the camera, its shadows stay */
    background(total, budget) {
      const j = far ??= { n: 0, hidden: [...heroes()].filter(m => m.visible !== false), size: [renderer.domElement.width, renderer.domElement.height], scale: ctx.renderScale }, other = j.size[0] !== W || j.size[1] !== H, keep = { dt: G.uDt.value, source: P.source, lens: P.lens?.aperture }, t = performance.now();
      for (const m of j.hidden) m.visible = false; P.source = null; G.uDt.value = 0; if (keep.lens) P.lens.aperture = 0;
      try {
        ctx.renderScale = W * H > 4e6 ? .6 : 1; if (other) P.resize(W, H); if (!j.n) P.history.reset(); do { G.uFrame.value++; P.render(0, ctx); j.n++; } while (j.n < total && (other || performance.now() - t < budget));
        if (j.n >= total) { const o = P.targets.output; back?.dispose(); back = target2D(W, H); copy.uniforms.uTex.value = o.textures?.[0] || o.texture; copy.uniformsNeedUpdate = true; guard(renderer, () => draw(renderer, copy, back)); mix.uniforms.uHave.value.z = 1; hold.z = G.uPull?.value ?? 1; dirty = true; self.leave(); return true; }
      } catch (e) { self.leave(); throw e; } finally { for (const m of j.hidden) m.visible = true; G.uDt.value = keep.dt; if (keep.lens) P.lens.aperture = keep.lens; if (other) P.resize(...j.size); P.source = keep.source; } return false;
    },
    /** which part of every pixel shows the view through a window: from the depth of `total` pictures of the whole scene, in the size of the photo */
    windows(total = 6) {
      if (hold.x > .99) return; const size = [renderer.domElement.width, renderer.domElement.height], scale = ctx.renderScale, other = size[0] !== W || size[1] !== H, keep = { dt: G.uDt.value, source: P.source, lens: P.lens?.aperture }; view?.dispose(); view = target2D(W, H); P.source = null; G.uDt.value = 0; if (keep.lens) P.lens.aperture = 0; outside.uniforms.uPx.value.set(.5 / W, .5 / H, 1 / total, 0);
      try { ctx.renderScale = W * H > 4e6 ? .6 : 1; if (other) P.resize(W, H); P.history.reset(); for (let i = 0; i < total; i++) { G.uFrame.value++; P.render(0, ctx); outside.uniformsNeedUpdate = true; guard(renderer, () => { if (!i) { renderer.setRenderTarget(view); renderer.setClearColor(0x000000, 0); renderer.clear(true, false, false); } draw(renderer, outside, view); }); } hold.w = 1; dirty = true; }
      finally { ctx.renderScale = scale; G.uDt.value = keep.dt; if (keep.lens) P.lens.aperture = keep.lens; if (other) P.resize(...size); P.source = keep.source; P.history.reset(); }
    },
    /** gives the resolution of the real-time picture back */ leave() { if (far) { ctx.renderScale = far.scale; far = null; P.history.reset(); } },
    /** results of the workers: the whole small picture, or a block of the large one */
    low(data) { upload(low, 0, 0, low[0].w, low[0].h, data); mix.uniforms.uHave.value.y = 1; dirty = true; ready = true; }, block(x, y, w, h, data) { upload(full, x, y, w, h, data); mix.uniforms.uHave.value.x = 1; dirty = ready = true; },
    /** redraws the picture if something is new; split: the far view is laid behind the traced part */
    compose({ world, proj }, split = true) {
      if (!out || !dirty) return out; dirty = false; const u = mix.uniforms; u.uA.value = full[0].x; u.uB.value = full[1].x; u.uLowA.value = low[0].x; u.uLowB.value = low[1].x; u.uBack.value = back?.texture || null; u.uStill.value = still?.texture || null; u.uView.value = view?.texture || null; u.uCam.value.fromArray(world); u.uLens.value.set(1 / proj[0], 1 / proj[5], proj[8] / proj[0], proj[9] / proj[5]); u.uHave.value.w = split ? 1 : 0; mix.uniformsNeedUpdate = true;
      const c = G.uCamPos.value, eye = c.clone(); c.set(world[12], world[13], world[14]); try { guard(renderer, () => draw(renderer, mix, out)); } finally { c.copy(eye); } return out;
    },
    get ready() { return ready; }, get backdrop() { return back; }, touch() { dirty = true; }, release() { self.leave(); drop(full); drop(low); out?.dispose(); back?.dispose(); view?.dispose(); full = low = out = back = view = null; }, dispose() { self.release(); still?.dispose(); still = null; copy.dispose(); mix.dispose(); outside.dispose(); },
  }; return self;
}
