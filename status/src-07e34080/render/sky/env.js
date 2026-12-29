// Environment cube: sky + clouds + hazy ground (+ whatever the far view draws into it) -> GGX prefiltered mip chain + irradiance SH, low-sky lobes, zenith band.
import * as THREE from 'three';
import { pass, draw, target2D, FACE_DIR, faceCameras, vec } from './gpu.js';
import { SKYVIEW_GLSL, FILTER_GLSL, VEIL_GLSL } from './atmosphere.glsl.js';
import { HEMI_GLSL, VEIL_STREAKS_GLSL } from './clouds.glsl.js';

/** sky with clouds from the tables; needs SKYVIEW_GLSL + HEMI_GLSL */
export const FULLSKY_GLSL = /* glsl */`${SKYVIEW_GLSL}${HEMI_GLSL}
uniform highp sampler2D uSkyPano; uniform vec3 uGroundGlow;
vec4 cloudAt(vec3 d) { return textureLod(uSkyPano, hemiOct(d), 0.); }
vec3 fullSky(vec3 d) { vec3 c = clearSky(d); if (d.y > 0.) { vec4 k = cloudAt(d); return c * k.a + k.rgb * uSkyPar.x; } return c + uGroundGlow * smoothstep(0., .08, -d.y); }
`;
/** share of the light of c = fullSky(d) that is not behind the graduated filter: the veil of the blue hour; needs FULLSKY_GLSL + FILTER_GLSL */
export const SHARE_GLSL = /* glsl */`${VEIL_GLSL}uniform sampler2D uWx; uniform vec2 uWindI, uAxis; uniform float uPixel;${VEIL_STREAKS_GLSL}
float veilShare(vec3 d, vec3 c) { vec3 v = veil(d); if (v.x <= 0.) return 0.; const vec3 Y = vec3(.2126, .7152, .0722); v *= uSkyPar.x * cloudAt(d).a; float l = dot(v, Y); return l / (l + max(dot((c - v) / skyFilter(d.y), Y), 0.) + 1e-9); }
`;
const NS = 48; // samples per prefiltered texel
/** perceptual roughness stored in mip m of n (inverse of envLod(r) = n r (1.7 - 0.7 r) in glsl/brdf.glsl.js) */
export const mipRoughness = (m, n) => (1.7 - Math.sqrt(Math.max(0, 2.89 - 2.8 * m / n))) / 1.4;
function samples(rough, size) { // light directions around +z for V = N, w = mip of the source that matches the sample's footprint
  const a = Math.max(1e-3, rough * rough), a2 = a * a, out = [], px = 4 * Math.PI / (6 * size * size); let W = 0;
  for (let i = 0; i < NS; i++) { const u = (i + .5) / NS, phi = i * 2.399963229728653, c2 = (1 - u) / (1 + (a2 - 1) * u), c = Math.sqrt(c2), s = Math.sqrt(1 - c2), z = 2 * c2 - 1, Dg = a2 / (Math.PI * ((a2 - 1) * c2 + 1) ** 2);
    if (z <= .01) { out.push(new THREE.Vector4(0, 0, 0, 0)); continue; } W += z; out.push(new THREE.Vector4(2 * c * s * Math.cos(phi), 2 * c * s * Math.sin(phi), z, Math.max(0, .5 * Math.log2(4 / (NS * Dg * px)) + .7))); }
  return { list: out, inv: 1 / W };
}
export function createEnv(renderer, U, { size = 256, center = new THREE.Vector3(35, 24, -13), hooks = [] } = {}) {
  const levels = Math.log2(size) - 1, opt = { type: THREE.HalfFloatType, format: THREE.RGBAFormat, minFilter: THREE.LinearMipmapLinearFilter, magFilter: THREE.LinearFilter, generateMipmaps: false };
  const src = new THREE.WebGLCubeRenderTarget(size, { ...opt, depthBuffer: true }), chain = [0, 1].map(() => { const c = new THREE.WebGLCubeRenderTarget(size, { ...opt, depthBuffer: false }); c.texture.mipmaps = Array.from({ length: levels }, (_, i) => ({ width: size >> i, height: size >> i })); return c; });
  U.uFace = { value: 0 };
  const mf = pass('env-face', `${FULLSKY_GLSL}${FILTER_GLSL}${SHARE_GLSL}${FACE_DIR} layout(location=0) out vec4 o; in vec2 vUv; uniform int uFace; void main() { vec2 p = vUv * 2. - 1., e = vec2(.5 / ${size}., -.5 / ${size}.); vec3 c = vec3(0.); for (int i = 0; i < 4; i++) c += fullSky(normalize(faceDir(uFace, p + vec2(i & 1, i >> 1) * 2. * e.x - e.x))); c *= .25; o = vec4(c, veilShare(normalize(faceDir(uFace, p)), c)); }`, U); // alpha: share of the light that is not behind the graduated filter: 0 sky, 1 geometry of the far view, between them the veil of the blue hour
  const P = { uSrc: { value: src.texture }, uFace: U.uFace, uS: { value: samples(.5, size).list }, uInv: { value: 1 }, uMip: { value: 0 } };
  const mp = pass('env-prefilter', `${FACE_DIR} layout(location=0) out vec4 o; in vec2 vUv; uniform highp samplerCube uSrc; uniform int uFace, uMip; uniform vec4 uS[${NS}]; uniform float uInv;
    void main() { vec3 n = normalize(faceDir(uFace, vUv * 2. - 1.)); if (uMip == 0) { o = textureLod(uSrc, n, 0.); return; }
      float s = n.z >= 0. ? 1. : -1., a = -1. / (s + n.z), b = n.x * n.y * a; vec3 x = vec3(1. + s * n.x * n.x * a, s * b, -s * n.x), y = vec3(b, s + n.y * n.y * a, -n.y), c = vec3(0.);
      for (int i = 0; i < ${NS}; i++) { vec4 q = uS[i]; if (q.z > 0.) c += textureLod(uSrc, x * q.x + y * q.y + n * q.z, q.w).rgb * q.z; } o = vec4(c * uInv, 1.); }`, P);
  const bank = Array.from({ length: levels }, (_, m) => samples(mipRoughness(m, levels - 1), size));
  // ---- integrals: 0-8 irradiance SH, 9-12 low lobes B +x +y -x -y, 13 zenith band, 14 horizontal irradiance of the upper hemisphere, 15 cloud transmittance towards the sun
  const out = target2D(16, 1, { type: THREE.FloatType, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter }), Q = { uSrc: { value: src.texture }, uLod: { value: Math.log2(size / 32) }, uSkyPano: null, uSkySun: null, uSkyPar: null, uSkyRim: null, uSkyGrad: null, uSkyBand: null };
  const mi = () => pass('env-integrals', `${FACE_DIR}${HEMI_GLSL}${FILTER_GLSL}uniform vec4 uSkyPar;${VEIL_GLSL} layout(location=0) out vec4 o; uniform highp samplerCube uSrc; uniform float uLod; uniform highp sampler2D uSkyPano; uniform vec3 uSkySun;
    void main() { int id = int(gl_FragCoord.x);
      if (id == 15) { float t = 0., w = 0.; vec3 r = normalize(cross(uSkySun, vec3(.13, 1., .07))), u = cross(r, uSkySun); for (int i = 0; i < 24; i++) { float q = sqrt((float(i) + .5) / 24.) * .012, a = float(i) * 2.39996; vec3 d = normalize(uSkySun + q * (cos(a) * r + sin(a) * u)); if (d.y > .001) { t += textureLod(uSkyPano, hemiOct(d), 0.).a; w += 1.; } } o = vec4(w > 0. ? t / w : 1.); return; }
      vec3 s = vec3(0.); float W = 0.; for (int f = 0; f < 6; f++) for (int j = 0; j < 32; j++) for (int i = 0; i < 32; i++) {
        vec2 p = (vec2(i, j) + .5) / 16. - 1.; vec3 d = faceDir(f, p); float l = dot(d, d), dw = 1. / (l * sqrt(l) * 256.), w; d /= sqrt(l); vec2 h = d.xz / max(length(d.xz), 1e-4); bool lo = d.y > 0. && d.y < .5735764, hi = d.y >= .5735764;
        w = id == 0 ? .25 : id == 1 ? .5 * d.y : id == 2 ? .5 * d.z : id == 3 ? .5 * d.x : id == 4 ? .9375 * d.x * d.y : id == 5 ? .9375 * d.y * d.z : id == 6 ? .078125 * (3. * d.z * d.z - 1.) : id == 7 ? .9375 * d.x * d.z : id == 8 ? .234375 * (d.x * d.x - d.y * d.y)
          : id == 9 ? (lo ? pow(max(h.x, 0.), 2.) : 0.) : id == 10 ? (lo ? pow(max(-h.y, 0.), 2.) : 0.) : id == 11 ? (lo ? pow(max(-h.x, 0.), 2.) : 0.) : id == 12 ? (lo ? pow(max(h.y, 0.), 2.) : 0.) : id == 13 ? (hi ? 1. : 0.) : max(d.y, 0.);
        vec4 q = textureLod(uSrc, d, uLod); s += unfiltered(d, q.rgb, skyFilter(d.y), q.a) * w * dw; W += w * dw; } // the light on surfaces comes from the sky without the filter
      o = vec4(id >= 9 && id <= 13 ? s / W : s, 1.); }`, Q);
  let integ = null, cur = 0, pbo = null, asked = -1; const last = () => integ ??= (Q.uSkyPano = U.uSkyPano, Q.uSkySun = U.uSkySun, Q.uSkyPar = U.uSkyPar, Q.uSkyRim = U.uSkyRim, Q.uSkyGrad = U.uSkyGrad, Q.uSkyBand = U.uSkyBand, mi()), cams = faceCameras(1, 60000, center), buf = new Float32Array(64);
  const api = {
    size, levels, hooks, source: src, get passes() { return [mf, mp, last()]; }, get texture() { return chain[cur].texture; }, get back() { return chain[1 - cur]; }, lodMax: levels - 1,
    faces() { for (let f = 0; f < 6; f++) { U.uFace.value = f; src.texture.generateMipmaps = f === 5 && !hooks.length; draw(renderer, mf, src, f); }
      if (hooks.length) for (let f = 0; f < 6; f++) { src.texture.generateMipmaps = f === 5; renderer.setRenderTarget(src, f); renderer.clearDepth(); for (const h of hooks) h({ renderer, camera: cams[f], face: f, target: src, center }); if (f === 5) { renderer.setRenderTarget(src, f); regen(); } } },
    /** phones: one face with what the far view adds to it, and its sharp copy at once. mips(): after the last of the six, before anything is blurred */
    face(f) { U.uFace.value = f; src.texture.generateMipmaps = false; draw(renderer, mf, src, f); if (hooks.length) { renderer.setRenderTarget(src, f); renderer.clearDepth(); for (const h of hooks) h({ renderer, camera: cams[f], face: f, target: src, center, piece: true }); } api.prefilter(0, 1, f, f + 1); }, mips() { regen(); },
    prefilter(from = 0, to = levels, f0 = 0, f1 = 6) { const t = api.back; for (let m = from; m < to; m++) { const s = size >> m; P.uS.value = bank[m].list; P.uInv.value = bank[m].inv; P.uMip.value = m; for (let f = f0; f < f1; f++) { U.uFace.value = f; t.viewport.set(0, 0, s, s); t.scissor.set(0, 0, s, s); draw(renderer, mp, t, f, m); } } t.viewport.set(0, 0, size, size); t.scissor.set(0, 0, size, size); },
    swap() { cur = 1 - cur; },
    /** returns Float32Array(64) or a promise of it */
    integrals(sync = true) { draw(renderer, last(), out); if (sync) { renderer.readRenderTargetPixels(out, 0, 0, 16, 1, buf); return buf; } return renderer.readRenderTargetPixelsAsync(out, 0, 0, 16, 1, buf); },
    /** Phones: the same without waiting. A question to the graphics card, a fence as well, holds the page up until everything asked for before is done (exposure.js, fetch): so the numbers are put aside by the card itself, and fetched a few
     *  pictures later, when they have long been there. fetch(): the integrals, or null; drop(): nobody wants them any more */
    ask() { const gl = renderer.getContext(); draw(renderer, last(), out); pbo ??= gl.createBuffer(); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, pbo); gl.bufferData(gl.PIXEL_PACK_BUFFER, buf.byteLength, gl.STREAM_READ); gl.readPixels(0, 0, 16, 1, gl.RGBA, gl.FLOAT, 0); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null); asked = 0; },
    fetch() { if (asked < 0 || ++asked < 5) return null; const gl = renderer.getContext(); asked = -1; if (gl.isContextLost()) return null; gl.bindBuffer(gl.PIXEL_PACK_BUFFER, pbo); gl.getBufferSubData(gl.PIXEL_PACK_BUFFER, 0, buf); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null); return buf; }, drop() { asked = -1; },
    dispose() { for (const x of [src, ...chain, out, mf, mp, integ]) x?.dispose(); if (pbo) renderer.getContext().deleteBuffer(pbo); pbo = null; },
  };
  function regen() { const gl = renderer.getContext(), p = renderer.properties.get(src.texture); renderer.state.bindTexture(gl.TEXTURE_CUBE_MAP, p.__webglTexture); gl.generateMipmap(gl.TEXTURE_CUBE_MAP); renderer.state.unbindTexture(); }
  return api;
}
