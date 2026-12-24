// What the reflection in the facade costs: for every pixel that sees facade glass, one mirrored ray. Per view: reflection | visited cells (blue 0 … red 64), and the numbers.
//   ?views=street,air,corner&time=15&q=high&w=480&h=270
import { G } from '../../render/globals.js';
import { COMMON } from '../../render/glsl/common.glsl.js';
import { RT, rtUniforms } from '../trace.glsl.js';
import { boot, aim, PRIMARY } from './scene.js';
import { addWorld } from './world.js';

export async function run(Q) {
  Q.set('plain', '1'); Q.set('shadows', '0'); Q.set('ao', '0'); // only the mirrored rays matter here
  const views = (Q.get('views') || 'street,air,corner').split(','), { ctx, frame, idle, within, problems, W, H } = await boot(Q, ['pipeline', 'materials', 'sky', 'instancer', 'rt', 'building']), { THREE, renderer, pipeline } = ctx, gl = renderer.getContext(), gfx = pipeline.gfx, log = {};
  if (Q.get('world') !== '0') await addWorld(ctx, { radius: +(Q.get('radius') || 230), real: Q.get('trees') !== 'cards' }); await idle(); ctx.scene.traverse(m => { if (m.isMesh) m.userData.shadowMaterial = null; }); const T0 = performance.now(), lap = k => { (log.time ??= {})[k] = Math.round(performance.now() - T0); }; lap('world'); frame(); await idle(); frame(); await idle();
  const mirror = gfx.material('test:mirror', `${COMMON}#define RT_COUNT\n${RT}${PRIMARY} layout(location=0) out vec4 o; layout(location=1) out vec4 q;
    void main() { vec3 d = rayOf(gl_FragCoord.xy); RtHit h; o = vec4(0.); q = vec4(0.); if (!rtTrace(uCamPos, d, 900., h) || h.mat < 0) return; uvec4 A, B; rtRead(uint(h.mat), 0, A, B); if ((A.w & 32u) == 0u || uCamPos.y + d.y * h.t > 47.) return;
      vec3 p = uCamPos + d * h.t; rtCount = ivec4(0); float s; vec3 r = reflect(d, h.n), L = rtReflect(p + h.n * .02, r, s); o = vec4(L, 1.); q = vec4(rtCount.x, rtCount.y, rtCount.z, rtCount.w) + vec4(0., 0., s < 1e4 ? 100. : 0., 0.); }`, { ...rtUniforms });
  const o = { type: THREE.FloatType, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, count: 2 }, T = views.map(() => gfx.target(W, H, o));
  for (const [i, name] of views.entries()) {
    aim(ctx, Q, name); for (let k = 0; k < 4; k++) frame(); await idle(); frame();
    const p = new Float32Array(W * H * 4), ms = within('afterGlass', () => { const t = performance.now(); mirror.uniformsNeedUpdate = true; gfx.draw(mirror, T[i]); renderer.readRenderTargetPixels(T[i], 0, 0, W, H, p, undefined, 1); return performance.now() - t; }), c = [[], [], [], [], []]; let hits = 0;
    for (let k = 0; k < W * H * 4; k += 4) { if (!(p[k] + p[k + 1] + p[k + 2] + p[k + 3])) continue; const inst = p[k + 2] % 100; if (p[k + 2] >= 100) hits++; c[0].push(p[k]); c[1].push(p[k + 1]); c[2].push(inst); c[3].push(p[k] + p[k + 1] + inst); c[4].push(p[k + 3]); }
    const n = c[0].length, s = a => { a.sort((x, y) => x - y); return `mean ${(a.reduce((x, y) => x + y, 0) / n).toFixed(1)}  p99 ${a[n * .99 | 0]}  max ${a[n - 1]}`; }; log[name] = { glassPixels: n, hits: +(hits / n).toFixed(3), nodes: s(c[0]), pairs: s(c[1]), instances: s(c[2]), cells: s(c[3]), stack: s(c[4]), texelFetches: +(2 * c[3].reduce((x, y) => x + y, 0) / n).toFixed(1), ms: Math.round(ms) };
  }
  renderer.setSize(W * 2, H * views.length, false); const show = gfx.material('test:heat', `${COMMON} uniform sampler2D uA, uB; uniform float uE; uniform vec4 uAt; layout(location=0) out vec4 o; vec3 ramp(float x) { return saturate(vec3(1.5 - abs(4. * x - 3.), 1.5 - abs(4. * x - 2.), 1.5 - abs(4. * x - 1.))); }
    void main() { ivec2 s = textureSize(uA, 0), p = ivec2(gl_FragCoord.xy) - ivec2(0, int(uAt.x)); bool right = p.x >= s.x; p.x -= right ? s.x : 0; vec4 a = texelFetch(uA, p, 0), b = texelFetch(uB, p, 0); vec3 c = a.rgb * uE; o = vec4(a.a < .5 ? vec3(.12) : right ? ramp((b.x + b.y + mod(b.z, 100.)) / 64.) : linearToSrgb(saturate(c / (1. + c * .55))), 1.); }`, { uA: { value: null }, uB: { value: null }, uE: { value: G.uExposure.value }, uAt: { value: new THREE.Vector4() } });
  within('overlay', () => { renderer.setRenderTarget(null); renderer.setScissorTest(true); views.forEach((_, i) => { const y = (views.length - 1 - i) * H; renderer.setScissor(0, y, W * 2, H); show.uniforms.uA.value = T[i].textures[0]; show.uniforms.uB.value = T[i].textures[1]; show.uniforms.uAt.value.x = y; show.uniformsNeedUpdate = true; gfx.draw(show, null); }); renderer.setScissorTest(false); });
  log.rt = ctx.rt.stats; log.problems = problems.map(s => s.slice(0, 300)); const e = gl.getError(); if (e) log.glError = e; return log;
}
