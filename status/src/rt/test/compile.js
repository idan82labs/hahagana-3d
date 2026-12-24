// Does the chunk compile, alone and next to the other shared chunks, and how many samplers are active?
import * as THREE from 'three';
import { G } from '../../render/globals.js';
import { COMMON } from '../../render/glsl/common.glsl.js';
import { SHADOWS } from '../../render/shadows.js';
import { SKY, SKY_HD } from '../../render/sky.js';
import { RT, rtUniforms } from '../trace.glsl.js';
import { gatherPass } from '../../render/glsl/rtfx_gather.glsl.js';
import { tracePass } from '../../render/glsl/rtfx_trace.glsl.js';
export function run() {
  const renderer = new THREE.WebGLRenderer({ canvas: document.getElementById('view') }), gl = renderer.getContext(), scene = new THREE.Scene(), cam = new THREE.Camera(), errors = []; renderer.setSize(64, 64);
  renderer.debug.onShaderError = (g, prog, vs, fs) => { errors.push(g.getShaderInfoLog(fs) || g.getProgramInfoLog(prog)); };
  const tests = {
    reflect: `${COMMON}${RT} in vec2 vUv; layout(location=0) out vec4 o; void main() { float d; vec3 c = rtReflect(vec3(vUv, 1.), normalize(vec3(vUv - .5, 1.)), d); o = vec4(c, d); }`,
    all: `${COMMON}${SHADOWS}${SKY}${SKY_HD}${RT} in vec2 vUv; layout(location=0) out vec4 o; void main() { RtHit h; vec3 p = vec3(vUv, 1.), d = normalize(vec3(vUv - .5, 1.)); vec3 c = vec3(0.); if (rtTrace(p, d, 100., h)) c = rtShade(h, p, d); if (rtOccluded(p, uSunDir, 1e3)) c *= .5; o = vec4(applyAerial(c, p) + sunShadow(p, h.n), 1.); }`,
    lit: `#define RT_TEXTURES\n#define RT_LIGHTMAP\n#define RT_NO_VOLUME\n${COMMON}${RT} in vec2 vUv; layout(location=0) out vec4 o; void main() { float d; vec3 q = vec3(vUv, 1.); rtNoLamps = true; vec3 c = rtReflect(q, normalize(vec3(vUv - .5, 1.)), d); o = vec4(c, d); }`,
    list: `${COMMON}${RT} in vec2 vUv; layout(location=0) out vec4 o; void main() { vec3 q = vec3(vUv, 1.), n = normalize(q), c = vec3(0.); for (int k = 0; k < 16; k++) { int i = rtLightNear(q, k); if (i < 0) break; RtLight l; rtLight(i, l); vec3 e = rtLightGuess(l, q, n), t = rtLightPoint(l, vUv) - q; float d = length(t); if (!rtOccludedRoom(rtStart(q, n), t / d, d)) c += e; }
      float pdf; int f = rtLightFar(vUv.x, pdf); if (f >= 0) { RtLight l; rtLight(f, l); c += rtLightGuess(l, q, n) / pdf; } o = vec4(c, 1.); }`,
    gather: gatherPass(RT), trace: tracePass(RT, ''),
  }, out = {};
  for (const [k, fs] of Object.entries(tests)) {
    const m = new THREE.ShaderMaterial({ glslVersion: THREE.GLSL3, uniforms: { ...G, ...rtUniforms }, vertexShader: 'out vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0., 1.); }', fragmentShader: fs, depthTest: false }); scene.clear(); scene.add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), m));
    const t = performance.now(); renderer.render(scene, cam); const p = renderer.properties.get(m).currentProgram.program, n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS), s = []; for (let i = 0; i < n; i++) { const u = gl.getActiveUniform(p, i); if (/SAMPLER/.test(Object.entries(Object.getPrototypeOf(gl).constructor).find(([, v]) => v === u.type)?.[0] || '')) s.push(u.name); }
    out[k] = { linked: gl.getProgramParameter(p, gl.LINK_STATUS), ms: Math.round(performance.now() - t), samplers: s };
  }
  return { gl: gl.getParameter(gl.VERSION), units: gl.getParameter(gl.MAX_TEXTURE_IMAGE_UNITS), errors, ...out };
}
