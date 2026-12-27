// The traced picture inside the WebGL page: tiles from the other thread -> HDR picture that pipeline.source shows, with the far view (real time, all sub-pixel offsets averaged) behind it.
import * as THREE from 'three';
import { G } from '../render/globals.js';
import { COMMON } from '../render/glsl/common.glsl.js';
import { SKY } from '../render/sky.js';
import { pass, draw, guard, target2D } from '../render/sky/gpu.js';

export function createStage(ctx, render = (dt, c) => ctx.pipeline.render(dt, c)) { // render: draws a real-time frame
  const { renderer, pipeline: P, scene } = ctx, gl = renderer.getContext(), S = renderer.state; let W = 0, H = 0, film = null, back = null, out = null, job = null, ready = false, way = null;
  const plain = () => { for (const [k, v] of [[gl.UNPACK_FLIP_Y_WEBGL, false], [gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false], [gl.UNPACK_ALIGNMENT, 4], [gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.NONE]]) S.pixelStorei(k, v); };
  function texture(w, h) { const t = gl.createTexture(), x = new THREE.ExternalTexture(t); S.activeTexture(gl.TEXTURE0); S.bindTexture(gl.TEXTURE_2D, t); gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA8, w, h); for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, k, gl.NEAREST); for (const k of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, k, gl.CLAMP_TO_EDGE); return { t, x, w, h, drop() { gl.deleteTexture(t); x.dispose(); } }; }
  function put(f, x, y, w, h, { bytes, row }) {
    S.activeTexture(gl.TEXTURE0); S.bindTexture(gl.TEXTURE_2D, f.t); plain(); S.pixelStorei(gl.UNPACK_ROW_LENGTH, row / 4); gl.texSubImage2D(gl.TEXTURE_2D, 0, x, y, w, h, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(bytes)); S.pixelStorei(gl.UNPACK_ROW_LENGTH, 0);
  }
  // bytes of wgsl/denoise.wgsl.js (compose): 2 x 2 points per pixel, first row = top of the picture. Haze as in the real-time shaders
  const mix = pass('pt:mix', /* glsl */`${COMMON}${SKY} uniform sampler2D uFilm, uBack; uniform mat4 uCam; uniform vec4 uLens, uHave; uniform float uGain; layout(location=0) out vec4 o; // uLens: half width and height of the picture at 1 m, its middle; uHave: size of the picture, is there a far view, weight
uvec3 at(ivec2 p) { return uvec3(texelFetch(uFilm, p, 0).rgb * 255. + .5); }
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy), q = ivec2(p.x, int(uHave.y) - 1 - p.y) * 2; uvec3 a = at(q), b = at(q + ivec2(1, 0)), s = at(q + ivec2(0, 1)), z = at(q + ivec2(1, 1));
  vec3 c = vec3(unpackHalf2x16(a.x | a.y << 8u | a.z << 16u | b.x << 24u), unpackHalf2x16(b.y | b.z << 8u).x), share = vec3(s) / 255.; float far = unpackHalf2x16(z.x | z.y << 8u).x, k = float(z.z) / 255.;
  vec2 uv = (vec2(p) + .5) / uHave.xy, v = (uv * 2. - 1.) * uLens.xy + uLens.zw; vec3 d = mat3(uCam) * vec3(v, -1.), eye = uCam[3].xyz;
  if (k > 0. && far > 0.) { vec3 t = applyAerial(vec3(0.), eye + normalize(d) * far), f = applyAerial(vec3(1.), eye + normalize(d) * far) - t; c = c * f + t * k; }
  if (uHave.z > .5) c += share * textureLod(uBack, uv, 0.).rgb;
  o = vec4(min(max(c * uGain, vec3(0.)), vec3(6e4)), uHave.w);
}`, { ...G, uFilm: { value: null }, uBack: { value: null }, uCam: { value: new THREE.Matrix4() }, uLens: { value: new THREE.Vector4() }, uHave: { value: new THREE.Vector4() }, uGain: { value: 1 } }, { blending: THREE.CustomBlending, blendSrc: THREE.SrcAlphaFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendEquation: THREE.AddEquation });
  const add = pass('pt:add', 'precision highp float; precision highp sampler2D; uniform sampler2D uTex; uniform float uK; in vec2 vUv; layout(location=0) out vec4 o; void main() { o = vec4(min(textureLod(uTex, vUv, 0.).rgb, vec3(6e4)), uK); }', { uTex: { value: null }, uK: { value: 1 } }, { blending: THREE.CustomBlending, blendSrc: THREE.SrcAlphaFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendEquation: THREE.AddEquation });
  // one shifted picture of the far view: every pixel takes the nearest of its samples, the closer the more. Sum of weights in alpha
  const near1 = pass('pt:far', 'precision highp float; precision highp sampler2D; uniform sampler2D uTex; uniform vec4 uJit; in vec2 vUv; layout(location=0) out vec4 o; void main() { vec2 s = vec2(textureSize(uTex, 0)), x = vUv * s, c = floor(x + uJit.xy) + .5, d = (c - uJit.xy - x) * uJit.zw; float w = exp(-2.3 * dot(d, d)) + 1e-4; o = vec4(min(texelFetch(uTex, clamp(ivec2(c), ivec2(0), ivec2(s) - 1), 0).rgb, vec3(2e3)) * w, w); }', { uTex: { value: null }, uJit: { value: new THREE.Vector4() } }, { blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor, blendEquation: THREE.AddEquation });
  const even = pass('pt:even', 'precision highp float; precision highp sampler2D; uniform sampler2D uTex; layout(location=0) out vec4 o; void main() { vec4 v = texelFetch(uTex, ivec2(gl_FragCoord.xy), 0); o = vec4(v.rgb / max(v.a, 1e-6), 1.); }', { uTex: { value: null } });
  // ---- outside the street lives on: the real-time picture is drawn all the time, and whatever its resolve marks as moving (taa.js: cars, their shade, brake lights, signals, beams, mirror images of cars) is taken from it.
  // So that it stands in the light of the traced picture, it is multiplied with how much brighter that is around there: mean of log2(traced / drawn) over everything that rests
  const LIVE = 'precision highp float; precision highp sampler2D; uniform sampler2D uLive, uAux, uTraced, uTex; uniform float uK, uDark; in vec2 vUv; layout(location=0) out vec4 o; float moves(ivec2 p) { float b = texelFetch(uAux, p, 0).b; return b >= 16. ? 1. : smoothstep(.1, .45, fract(b)); }', live = { uLive: { value: null }, uAux: { value: null }, uTraced: { value: null }, uTex: { value: null }, uK: { value: 1 }, uDark: { value: .01 } };
  const grade = [pass('pt:light', LIVE + ` void main() { ivec2 s = textureSize(uLive, 0), p = ivec2(gl_FragCoord.xy) * 4; vec3 t = vec3(0.), w = t; float n = 0.;
    for (int y = 0; y < 4; y++) for (int x = 0; x < 4; x++) { ivec2 q = min(p + ivec2(x, y), s - 1); float k = 1. - moves(q); if (k <= 0.) continue; n += k; w += k * texelFetch(uLive, q, 0).rgb; t += k * textureLod(uTraced, (vec2(q) + .5) / vec2(s), 0.).rgb; }
    float g = n / 16.; n = max(n, .01) * uDark; o = vec4(clamp(log2((t + n) / (w + n)), -2., 2.) * g, g); }`, live),
    pass('pt:light8', LIVE + ` void main() { vec2 s = floor(vec2(textureSize(uTex, 0) + 7) / 8.); o = vec4(0.); for (int y = 0; y < 4; y++) for (int x = 0; x < 4; x++) o += textureLod(uTex, (gl_FragCoord.xy - .5 + (vec2(x, y) + .5) / 4.) / s, 0.) / 16.; }`, live),
    pass('pt:light32', LIVE + ` void main() { ivec2 p = ivec2(gl_FragCoord.xy), s = textureSize(uTex, 0) - 1; vec4 a = vec4(0.), b = a; for (int y = -4; y <= 4; y++) for (int x = -4; x <= 4; x++) { float d = float(x * x + y * y); a += exp(-d / 6.) * texelFetch(uTex, clamp(p + ivec2(x, y), ivec2(0), s), 0); b += textureLod(uTex, (vec2(x, y) + 4.5) / 9., 0.); }
    a += b * .01; o = vec4(a.rgb / max(a.a, 1e-4), uK); }`, live, { blending: THREE.CustomBlending, blendSrc: THREE.SrcAlphaFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendEquation: THREE.AddEquation }),
    pass('pt:street', LIVE + ` void main() { ivec2 p = ivec2(gl_FragCoord.xy); vec3 w = texelFetch(uLive, p, 0).rgb, t = textureLod(uTraced, vUv, 0.).rgb; o = vec4(min(mix(w, mix(t, w * exp2(textureLod(uTex, vUv, 0.).rgb), moves(p)), uK), vec3(6e4)), 1.); }`, live)];
  const near = () => { const far = new Set(), s = new Set(); scene.traverse(o => { const u = o.userData, to = u.far || u.sky ? far : o.isMesh || o.isPoints || o.isLine ? s : null; for (const m of to ? [o.material, u.depthMaterial].flat() : []) if (m) { to.add(m); for (const g of Object.values(m.userData?.glass || {})) to.add(g); } }); for (const m of far) s.delete(m); return s; };
  const self = { /** to be compiled ahead */ passes: [mix, add, near1, even, ...grade],
    get source() { return out; }, get ready() { return ready; }, /** is there a far view for this picture? */ get far() { return !!back && !job; }, get bytes() { return W * H * (16 + (out ? 8 : 0) + (back ? 8 : 0)) + (way ? way.w * way.h * 8.5 : 0); },
    size(w, h) { ready = false; if (w === W && h === H && film) return; self.release(); W = w; H = h; film = texture(2 * w, 2 * h); out = target2D(w, h); },
    tile(m) { if (film) put(film, m.x * 2, m.y * 2, m.w * 2, m.h * 2, m); },
    /** the picture that has arrived goes over the one before with weight k; gain: how the camera exposes it, against the drawn one */
    compose({ world, proj }, split, k = 1, gain = 1) {
      const u = mix.uniforms; u.uFilm.value = film.x; u.uBack.value = back?.texture || null; u.uCam.value.fromArray(world); u.uLens.value.set(1 / proj[0], 1 / proj[5], proj[8] / proj[0], proj[9] / proj[5]); u.uHave.value.set(W, H, split && back ? 1 : 0, ready ? k : 1); u.uGain.value = gain; mix.uniformsNeedUpdate = true; ready = true;
      const c = G.uCamPos.value, eye = c.clone(); c.set(world[12], world[13], world[14]); try { guard(renderer, () => draw(renderer, mix, out)); } finally { c.copy(eye); } return out;
    },
    /** the picture with the living street, for pipeline.over: t = targets of the pipeline (hook afterTAA), k = how far it has come in, paint(material, target) */
    street(t, k, paint) {
      const O = t.output, w = O.width, h = O.height, at = d => [Math.ceil(w / d), Math.ceil(h / d)]; if (!way || way.w !== w || way.h !== h) { way?.drop(); const a = target2D(...at(4)), b = target2D(Math.ceil(a.width / 8), Math.ceil(a.height / 8)), c = target2D(b.width, b.height), d = target2D(w, h); way = { w, h, to: [a, b, c, d], fresh: true, drop() { for (const q of this.to) q.dispose(); } }; }
      const [a, b, c, d] = way.to; live.uLive.value = O.textures[0]; live.uAux.value = O.textures[1]; live.uTraced.value = out.texture; live.uDark.value = .02 / G.uExposure.value; const go = (i, tex, to, v) => { live.uTex.value = tex; live.uK.value = v; grade[i].uniformsNeedUpdate = true; paint(grade[i], to); };
      go(0, null, a, 1); go(1, a.texture, b, 1); go(2, b.texture, c, way.fresh ? 1 : .15); go(3, c.texture, d, k); way.fresh = false; return { texture: d.texture, textures: [d.texture, O.textures[1]], width: w, height: h };
    },
    /** the far view alone, `total` sub-pixel offsets averaged, about `budget` ms per call; true when it is finished. The rest of the scene only becomes invisible to the camera, its shadows stay */
    background(total, budget) {
      const t = performance.now(), X = P.exposure?.settings, pull = X?.pull; job ??= { n: 0, lost: 0, sum: null }; if (!back) back = target2D(renderer.domElement.width, renderer.domElement.height);
      if (P.far) {
        const w = back.width, h = back.height; job.sum ||= target2D(w, h); if (!job.n) guard(renderer, () => { renderer.setRenderTarget(job.sum); renderer.setClearColor(0, 0); renderer.clear(true, false, false); });
        for (; job.n < total && performance.now() - t < budget; job.n++) { const x = halton(job.n + 1, 2) - .5, y = halton(job.n + 1, 3) - .5, tex = P.far(x, y), q = P.targets.hdr; if (!tex) { if (++job.lost > 200) throw new Error('no far view'); return false; } near1.uniforms.uTex.value = tex; near1.uniforms.uJit.value.set(x, y, Math.max(1, w / q.width), Math.max(1, h / q.height)); near1.uniformsNeedUpdate = true; guard(renderer, () => draw(renderer, near1, job.sum)); }
        if (job.n >= total) { even.uniforms.uTex.value = job.sum.texture; even.uniformsNeedUpdate = true; guard(renderer, () => draw(renderer, even, back)); job.sum.dispose(); }
      }
      else { const hidden = [...near()].filter(m => m.visible !== false), keep = { dt: G.uDt.value, source: P.source, lens: P.lens?.aperture, scale: ctx.renderScale, hold: P.hold }; for (const m of hidden) m.visible = false; P.source = null; P.hold = false; G.uDt.value = 0; if (X) X.pull = -1; /* the view through windows as bright as it is: a source is held back later, all at once */ if (keep.lens) P.lens.aperture = 0; try { ctx.renderScale = 1; if (!job.n) P.history.reset(); do { G.uFrame.value++; render(0, ctx); job.n++; } while (job.n < total && performance.now() - t < budget); if (job.n >= total) { const o = P.targets.output; add.uniforms.uTex.value = o.textures?.[0] || o.texture; add.uniforms.uK.value = 1; add.uniformsNeedUpdate = true; guard(renderer, () => draw(renderer, add, back)); P.history.reset(); } } finally { for (const m of hidden) m.visible = true; G.uDt.value = keep.dt; if (X) X.pull = pull; if (keep.lens) P.lens.aperture = keep.lens; ctx.renderScale = keep.scale; P.source = keep.source; P.hold = keep.hold; } }
      if (job.n < total) return false; job = null; return true;
    },
    /** another view: the far view has to be drawn again */ forget() { job?.sum?.dispose(); job = null; },
    release() { self.forget(); film?.drop(); out?.dispose(); back?.dispose(); way?.drop(); film = out = back = way = null; W = H = 0; ready = false; }, dispose() { self.release(); for (const m of self.passes) m.dispose(); },
  }; return self;
}
const halton = (i, b) => { let f = 1, r = 0; while (i > 0) { f /= b; r += f * (i % b); i = Math.floor(i / b); } return r; };
