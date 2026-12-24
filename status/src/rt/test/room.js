// The functions for the floor the camera is on, checked by numbers on a real floor: ?view=l4&q=low&rt=1&cascades=1&shadow=512&n=96
//   volume  baked light at hits against the code of the drawn shader (glsl/uber_vertex.glsl.js), with made-up probes · occluded  rtOccludedRoom against rtOccluded for rays that stay in the room
//   lamps   8 strongest + rest against the sum over all lamps, and that sum against the ceiling map of the material system (unshadowed, on the floor)
import * as THREE from 'three';
import { boot, plain, aim } from './scene.js';
import { COMMON } from '../../render/glsl/common.glsl.js';
import { RT, rtUniforms } from '../trace.glsl.js';

export async function run(Q) {
  const { ctx, frame, idle, within, problems } = await boot(Q, ['pipeline', 'materials', 'sky', 'instancer', 'rt', 'building', 'interiors']), N = +(Q.get('n') || 96), V = ctx.materials.uniforms, gfx = ctx.pipeline.gfx, out = {}, t0 = performance.now();
  // probes that vary from point to point, in the layout of mat_bake.js: 12 levels, 2 heights
  if (Q.get('volume') !== '0') { const nx = 24, ny = 14, nh = 2, nl = 12; let s = 7; const rnd = () => ((s = (Math.imul(s, 1664525) + 1013904223) >>> 0) / 4294967296), tex = [0, 1, 2, 3].map(() => { const t = new THREE.Data3DTexture(Uint16Array.from({ length: nx * ny * nh * nl * 4 }, (_, i) => THREE.DataUtils.toHalfFloat(i % 4 ? rnd() - .5 : .5 + 2 * rnd())), nx, ny, nh * nl); t.type = THREE.HalfFloatType; t.minFilter = t.magFilter = THREE.LinearFilter; t.needsUpdate = true; return t; });
    const step = 3, x0 = -.4, y0 = .3; V.uVol.value = tex; V.uVolXf.value.set(x0, y0, 1 / (step * nx), 1 / (step * ny)); V.uVolH.value.set(.6, 1 / 1.2, nh, nl * nh); V.uVolLevel.value.forEach((_, i, a) => { a[i] = i; }); V.uVolOn.value = 1; }
  plain(ctx); aim(ctx, Q, Q.get('view') || 'l4'); frame(); await idle(); for (let i = 0; i < 4; i++) { plain(ctx); frame(); await idle(); } out.ready = Math.round(performance.now() - t0); out.stats = ctx.rt.stats; const level = ctx.rt.stats.room; if (level < 0) return { ...out, problems, error: 'no room' };
  const room = ctx.offices.filter(o => o.level === ctx.levels.levels[level].id && o.poly?.length > 2).sort((a, b) => b.area - a.area)[0], X = room.poly.map(p => p[0]), Y = room.poly.map(p => p[1]), box = new THREE.Vector4(Math.min(...X), Math.min(...Y), Math.max(...X), Math.max(...Y)); out.office = room.id;
  const mat = gfx.material('test:room', `${COMMON}${RT} uniform vec4 uBox; uniform int uMode; layout(location=0) out vec4 o;
    uniform highp sampler3D uVol[4]; uniform vec4 uVolXf, uVolH; uniform float uVolLevel[12];
    vec3 drawn(vec3 loc, vec3 n, int level, float dim) { // sampleVolume() of the vertex shader + the dot products of the fragment shader
      float l = uVolLevel[level]; vec3 c = vec3((vec2(loc.x, -loc.z) - uVolXf.xy) * uVolXf.zw + .5 / vec2(textureSize(uVol[0], 0).xy), (l * uVolH.z + clamp((loc.y - uVolH.x) * uVolH.y, 0., uVolH.z - 1.) + .5) / uVolH.w); vec4 a = textureLod(uVol[3], c, 0.) * vec4(vec3(dim), 1.);
      vec4 r = textureLod(uVol[0], c, 0.) + a.r * vec4(1., 0., a.a, 0.), g = textureLod(uVol[1], c, 0.) + a.g * vec4(1., 0., a.a, 0.), b = textureLod(uVol[2], c, 0.) + a.b * vec4(1., 0., a.a, 0.), m = vec4(1., n); return max(vec3(dot(m, r), dot(m, g), dot(m, b)), vec3(0.)); }
    void main() {
      ivec2 px = ivec2(gl_FragCoord.xy); vec3 h = hash33(vec3(gl_FragCoord.xy, 3.)), k = hash33(vec3(gl_FragCoord.yx, 9.)); int level = int(uRtRoom.w); vec3 q = vec3(mix(uBox.x, uBox.z, h.x), h.z * 2.6 + .1, -mix(uBox.y, uBox.w, h.y)), n = normalize(k * 2. - 1.), p = q + vec3(0., uRtLevel[level].x, 0.); o = vec4(0.);
      if (uMode == 0) { float dim; bool baked; vec3 a = rtInside(q - n * uRtVolH.w, n, 0, level, vec2(1.), dim, baked), b = drawn(q, n, level, dim); o = vec4(a, baked ? length(a - b) / max(length(b), 1e-3) : -1.); }
      else if (uMode == 1) { float d = 1.5 + 3. * h.x; bool a = rtOccludedRoom(p, n, d), b = rtOccluded(p, n, d); RtHit t; bool c = rtTrace(p, n, d, t); o = vec4(a, b, c, c ? float(t.inst) : -1.); }
      else { vec3 f = vec3(q.x, 0., q.z), F = f + vec3(0., uRtLevel[level].x, 0.), up = vec3(0., 1., 0.), l; float d; vec3 near = vec3(0.), all = vec3(0.); for (int i = 0; i < 8; i++) { int j = rtLampNear(F, i); if (j >= 0) near += rtLampLight(j, F, up, l, d); }
        for (int i = 0; i < 700; i++) { if (i >= rtLampCount()) break; all += rtLampLight(i, F, up, l, d); } float H = 2.95; vec3 map = PI * textureLod(uCeil, vec3(f.xz * uCeilXf.xy + uCeilXf.zw, level), log2(H * 1.15 / uCeilTexel)).rgb; o = vec4(luma(near), luma(rtLampRest(F, up)), luma(all), luma(map)); }
    }`, { ...rtUniforms, uVol: V.uVol, uVolXf: V.uVolXf, uVolH: V.uVolH, uVolLevel: V.uVolLevel, uBox: { value: box }, uMode: { value: 0 } });
  const T = gfx.target(N, N, { type: THREE.FloatType, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter }), px = new Float32Array(N * N * 4), run = m => { mat.uniforms.uMode.value = m; mat.uniformsNeedUpdate = true; within('afterOpaque', () => { gfx.draw(mat, T); ctx.renderer.readRenderTargetPixels(T, 0, 0, N, N, px); }); return Array.from({ length: N * N }, (_, i) => px.slice(i * 4, i * 4 + 4)); }, sum = (l, f) => l.reduce((s, x) => s + f(x), 0), r3 = v => +v.toPrecision(3);
  const v = run(0); out.volume = { points: v.length, notBaked: sum(v, q => +(q[3] < 0)), worst: r3(Math.max(...v.map(q => q[3]))), mean: r3(sum(v, q => q[0]) / v.length) };
  const c = run(1); out.occluded = { rays: c.length, blocked: sum(c, q => q[0]), different: sum(c, q => +(q[0] !== q[1])), glassOrLampOnly: sum(c, q => +(!q[1] && q[2])) };
  const l = run(2), med = f => { const s = l.map(f).filter(Number.isFinite).sort((a, b) => a - b); return [.1, .5, .9].map(p => r3(s[s.length * p | 0])); }; out.lamps = { count: ctx.rt.uniforms.uRtRoom.value.z, floorKlx: r3(sum(l, q => q[2]) / l.length), 'near / all (10, 50, 90 %)': med(q => q[0] / q[2]), '(near + rest) / all': med(q => (q[0] + q[1]) / q[2]), 'all / ceiling map': med(q => q[2] / q[3]) };
  return { ...out, problems: problems.map(s => s.slice(0, 300)) };
}
