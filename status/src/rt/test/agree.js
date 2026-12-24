// Is the tracer in the shader right? The same rays on the GPU (rtWalk over the uploaded texture), in the CPU copy of the traversal (trace.rs, must be identical) and in rt-core's own
// float hierarchy (RtReference, cargo feature `check`). Triangle soup, furniture, building pieces, 60 turned and scaled instances, the test city.
// usage: STATUS_OVERLAY="assets/geo=<building files>:assets/rtcheck=<folder of rt_check.js>" node run.mjs --test agree [--q "rays=131072&only=soup,city"]
import * as THREE from 'three';
import { G } from '../../render/globals.js';
import { COMMON } from '../../render/glsl/common.glsl.js';
import { RT, rtUniforms } from '../trace.glsl.js';
import { createScene } from '../scene.js';
import { city, facadeRays, rng } from './block.js';
import { parseGlb } from './glb.js';
import { buildBlob, materialRows, GRID } from './wasm.js';
import * as W from '../../../assets/rt/rt_wasm.js';

const root = new URL('../../../', import.meta.url), json = f => fetch(new URL(f, root)).then(r => r.json()), glb = async f => { const r = await fetch(new URL(f, root)); return r.ok ? parseGlb(await r.arrayBuffer()) : null; };
const NW = 1024;

export async function run(Q) {
  const n = Math.ceil((+Q.get('rays') || 131072) / NW) * NW, only = Q.get('only')?.split(','), rows = n / NW, renderer = new THREE.WebGLRenderer({ canvas: document.getElementById('view') }), out = [`rays per case: ${n}`]; renderer.debug.onShaderError = (g, p, vs, fs) => { throw new Error(g.getShaderInfoLog(fs) || g.getProgramInfoLog(p)); };
  const C = await import(new URL('assets/rtcheck/rt_check.js', root)); await C.default({ module_or_path: new URL('assets/rtcheck/rt_check_bg.wasm', root) });
  const module = await WebAssembly.compileStreaming(fetch(new URL('assets/rt/rt_wasm_bg.wasm', root))), defs = await json('data/materials.json'), plain = materialRows(defs); plain.flags.fill(1); // everything two-sided and closed, as in the reference
  const real = materialRows(defs), tex = new THREE.DataTexture(new Float32Array(NW * 2 * rows * 4), NW * 2, rows, THREE.RGBAFormat, THREE.FloatType), target = new THREE.WebGLRenderTarget(NW, rows, { type: THREE.FloatType, format: THREE.RGBAFormat, count: 2, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, depthBuffer: false });
  const material = new THREE.ShaderMaterial({ glslVersion: THREE.GLSL3, uniforms: { ...G, ...rtUniforms, uRays: { value: tex } }, depthTest: false, vertexShader: 'void main() { gl_Position = vec4(position.xy, 0., 1.); }', fragmentShader: `#define RT_COUNT\n${COMMON}${RT}
    uniform highp sampler2D uRays; layout(location = 0) out vec4 a; layout(location = 1) out vec4 b;
    void main() { ivec2 p = ivec2(gl_FragCoord.xy); vec4 o = texelFetch(uRays, ivec2(p.x * 2, p.y), 0), d = texelFetch(uRays, ivec2(p.x * 2 + 1, p.y), 0); float t = d.w; uint prim, inst; vec2 w; bool h = rtWalk(o.xyz, d.xyz, uRtPar.zw, o.w > .5, t, prim, inst, w);
      a = vec4(t, h ? float(prim) : -1., h && inst != RT_NONE ? float(inst) : -1., w.x); b = vec4(rtCount); }` });
  const scene = new THREE.Scene(), cam = new THREE.Camera(); scene.add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), material));
  function gpu(rays, any) { const d = tex.image.data; for (let i = 0; i < n; i++) { const r = i * 7; d.set([rays[r], rays[r + 1], rays[r + 2], any ? 1 : 0, rays[r + 3], rays[r + 4], rays[r + 5], rays[r + 6]], i * 8); } tex.needsUpdate = true; const t = performance.now(); renderer.setRenderTarget(target); renderer.render(scene, cam);
    const a = new Float32Array(n * 4), b = new Float32Array(n * 4); renderer.readRenderTargetPixels(target, 0, 0, NW, rows, a, undefined, 0); renderer.readRenderTargetPixels(target, 0, 0, NW, rows, b, undefined, 1); renderer.setRenderTarget(null); return { a, b, ms: performance.now() - t }; }
  const sc = await createScene(renderer, module, { grid: GRID, rows: 256 }); rtUniforms.uRtPar.value.x = 4096;

  async function test(name, { fixed, list = [], items = [], mats = plain, rays, reference = true, grid = GRID, split = .3 }) {
    if (only && !only.includes(name)) return; const S = sc.S, ref = new C.RtReference(), first = [], ids = [], sources = []; let fixedId = null;
    const load = async parts => { const b = buildBlob(W, mats, parts, { split, grid: parts === fixed ? grid : undefined }), p = sc.load(b.blob); while (sc.busy) sc.step(1e4); return [await p, b]; };
    if (fixed) { let b; [fixedId, b] = await load(fixed); S.set_fixed(fixedId); if (reference) for (const [, p] of b.src) ref.add(p.position, p.index, new Float32Array()); } else S.set_fixed(0xffffffff);
    const nf = fixed ? fixed.reduce((s, p) => s + p.index.length / 3, 0) : 0; for (const parts of list) ids.push((await load(parts))[0]);
    const placed = items.map(([k, x, y, z, yaw, s]) => { const it = S.add_item(ids[k], x, y, z, yaw, s, new Uint32Array()), m = new THREE.Matrix4().compose(new THREE.Vector3(x, y, z), new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), yaw * Math.PI / 180), new THREE.Vector3(s, s, s)); if (reference) { let f = null; for (const p of list[k]) { const q = ref.add(p.position, p.index, new Float32Array(m.elements)); f ??= q; } first[it] = f; } return it; });
    sc.commit(); if (reference) ref.build();
    const R = rays(ref), g = gpu(R), c = S.trace_many(R, false), e = reference ? ref.trace_many(R) : null, any = gpu(R, true), ca = S.trace_many(R, true); let same = 0, steps = 0, anySame = 0, hits = 0, hm = 0, far = 0, twin = 0, cells = 0, worst = '';
    for (let i = 0; i < n; i++) {
      const o = i * 4, k = i * 7, t = g.a[o], prim = g.a[o + 1]; if (prim === c[k + 1] && (prim < 0 || Math.abs(t - c[k]) <= 2e-6 * (1 + t) && g.a[o + 2] === c[k + 2])) same++; if (g.b[o] === c[k + 3] && g.b[o + 1] === c[k + 4]) steps++; if ((any.a[o + 1] >= 0) === (ca[k + 1] >= 0)) anySame++; cells += g.b[o] + g.b[o + 1] + g.b[o + 2]; if (prim >= 0) hits++;
      if (!e) continue; const et = e[i * 2], ep = e[i * 2 + 1]; if ((prim >= 0) !== (ep >= 0)) { hm++; continue; } if (prim < 0) continue; const s = src(S, prim, g.a[o + 2]); if (Math.abs(t - et) > tolerance(R, k, et, ref, ep)) { far++; if (!worst) worst = `ray ${i}: ${t} instead of ${et}, triangle ${s} / ${ep}`; } else if (s !== ep) twin++;
    }
    function src(S, prim, inst) { const w = S.source(prim); return inst < 0 ? w : first[S.item_of(inst)] + w; }
    const pc = v => (100 * v / n).toFixed(3) + ' %'; out.push(`${name.padEnd(10)} hit ${(100 * hits / n).toFixed(1)} % | shader = CPU copy: hits ${pc(same)}, step counts ${pc(steps)}, any-hit ${pc(anySame)}${e ? ` | against rt-core: ${pc(n - hm - far)} agree (${hm} hit or miss, ${far} distance), ${twin} same place on a twin` : ''} | ${(cells / n).toFixed(1)} cells | ${g.ms.toFixed(0)} ms${worst ? ' | ' + worst : ''}`); console.log(out[out.length - 1]);
    placed.forEach(i => S.drop_item(i)); ids.forEach(i => i !== null && S.drop_blas(i)); if (fixedId !== null) S.drop_blas(fixedId); ref.free();
  }
  /** snapping moves a surface by up to half a corner unit; seen at a grazing angle the distance changes more */
  function tolerance(R, k, t, ref, prim) { const N = ref.normal(prim); return 1.5e-3 / Math.max(1e-3, Math.abs(N[0] * R[k + 3] + N[1] * R[k + 4] + N[2] * R[k + 5])) * TOL + 4e-6 * (t + 100); }
  let TOL = 1; const r = rng(5), box = parts => { const lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9]; for (const p of parts) for (let i = 0; i < p.position.length; i++) { lo[i % 3] = Math.min(lo[i % 3], p.position[i]); hi[i % 3] = Math.max(hi[i % 3], p.position[i]); } return [lo, hi]; };
  /** half anywhere in the box, half mirrored at what the ray before hit */
  const mixed = ([lo, hi]) => ref => { const R = new Float32Array(n * 7), dir = () => { const z = 2 * r() - 1, a = 2 * Math.PI * r(), s = Math.sqrt(1 - z * z); return [s * Math.cos(a), z, s * Math.sin(a)]; }; for (let i = 0; i < n; i += 2) R.set([...lo.map((v, a) => v + (hi[a] - v) * (1.4 * r() - .2)), ...dir(), 900], i * 7);
    const one = new Float32Array(n / 2 * 7); for (let i = 0; i < n / 2; i++) one.set(R.subarray(i * 14, i * 14 + 7), i * 7); const e = ref.trace_many(one); for (let i = 0; i < n / 2; i++) { const o = R.subarray(i * 14, i * 14 + 7), q = i * 14 + 7; if (e[i * 2 + 1] < 0) { R.set([...lo.map((v, a) => v + (hi[a] - v) * r()), ...dir(), 900], q); continue; } const N = [...ref.normal(e[i * 2 + 1])], d = o[3] * N[0] + o[4] * N[1] + o[5] * N[2]; const s = d > 0 ? -1 : 1; R.set([0, 1, 2].map(a => o[a] + o[3 + a] * e[i * 2] + N[a] * s * .02).concat([0, 1, 2].map(a => o[3 + a] - 2 * d * N[a]), 900), q); } return R; };

  const soup = (m, size, span) => { const p = [], idx = []; for (let i = 0; i < m; i++) { const c = [r() * span - span / 2 + 35, r() * span * .2, r() * span - span / 2 - 13]; for (let v = 0; v < 3; v++) p.push(...c.map(x => x + (r() - .5) * size)); idx.push(i * 3, i * 3 + 1, i * 3 + 2); } return [{ name: 'soup', material: 'x', position: new Float32Array(p), index: new Uint32Array(idx) }]; };
  { const s = soup(20000, 3, 80); await test('soup', { fixed: s, rays: mixed(box(s)) }); }
  const F = (await Promise.all(['chair_task', 'desk_bench', 'sofa_2', 'plant_ficus', 'printer_mfp', 'laptop'].map(f => glb(`assets/furniture/${f}.glb`)))).map(f => f.filter(p => !/LOD[12]/.test(p.name)));
  { const items = []; for (let i = 0; i < 60; i++) items.push([i % 6, 20 + 30 * r(), 5 * r(), -30 + 30 * r(), 360 * r(), .4 + 2 * r()]); await test('instances', { list: F, items, rays: mixed([[20, 0, -30], [50, 6, 0]]) }); }
  const L02 = await glb('assets/geo/bld_L02.glb'), typ = await glb('assets/geo/bld_facade_typ.glb'); for (const [k, f] of [['floor', L02], ['facade', typ]]) if (f) { const p = f.filter(q => q.extras.rt !== 'proxy'); await test(k, { fixed: p, rays: mixed(box(p)) }); }
  const world = city({ objects: await json('data/site/objects.json'), levels: await json('data/site/levels.json'), glb: { typ, L01: await glb('assets/geo/bld_facade_L01.glb'), exterior: await glb('assets/geo/bld_exterior.glb'), L02 } }), shots = await json('data/shots.json'), outline = (await json('data/plan/common.json')).outline, eyes = ['dusk_corner', 'sw_facade', 'entrance', 'rear', 'aerial_roof', 'aerial_dusk', 'aerial_day'].map(k => shots[k].eye);
  const list = [], items = [], keys = []; for (const [k, parts, y] of world.floors) { if (!keys.includes(k)) { keys.push(k); list.push(parts); } items.push([keys.indexOf(k), 0, y, 0, 0, 1]); } list.push(world.car); for (const [x, y, z, a] of world.cars) items.push([list.length - 1, x, z, -y, a, 1]);
  await test('city', { fixed: world.fixed, list, items, rays: () => facadeRays(outline, eyes, n) }); // geometry only
  await test('cityleaf', { fixed: world.fixed, list, items, mats: real, reference: false, rays: () => facadeRays(outline, eyes, n) }); // with holes in the leaves, one-sided walls, transparent panes: against the CPU copy
  out.push(`uploaded ${(sc.stats.uploaded / 1048576).toFixed(1)} MB, texture ${sc.rows} rows ${(sc.bytes / 1048576).toFixed(1)} MB`); return out.join('\n');
}
