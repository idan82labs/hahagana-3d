// The pictures of the materials as the renderer has them on the card (phones): nothing is copied, the paths read the same compressed arrays as the picture on the screen.
//   createBorrow(ctx, shared) -> { shared, sizes, views(), noise(), await places(sets, materials) -> list for Builder.set_pictures, jobs (masks.js), smudge, bytes }
// Order: colour, normal, occlusion / roughness / height of the tiling sets (three arrays, bottom row first), then the pictures of leaves and people (top row first): first all colours, then slopes and the rest as far as there is room.
import { maskPlan, cutsOf } from './masks.js';
const KINDS = ['albedo', 'normal', 'arh'], ATLAS = ['uAtlasAlb', 'uAtlasNrm', 'uAtlasArh'], XY = 0x200000, SMALL = 128; // SMALL: edge of the versions that are there before the full files (render/mat_textures.js)
/** number of pictures that the kernel with textures reads: 3 arrays and 5 x 3 single ones, fewer where the card allows fewer (two more are the sky and the noise) */
export const sharedOf = limits => Math.min(18, Math.max(8, limits.maxSampledTexturesPerShaderStage - 2));
const MEANS = /* wgsl */ `
@group(0) @binding(0) var color: texture_2d_array<f32>;
@group(0) @binding(1) var arh: texture_2d_array<f32>;
@group(0) @binding(2) var<storage, read_write> o: array<vec2f>;
fn mean(t: texture_2d_array<f32>, layer: u32) -> vec3f { // of the level with 4 x 4 texels
  let l = i32(textureNumLevels(t)) - 3; var s = vec3f(0.0); for (var i = 0; i < 16; i++) { s += textureLoad(t, vec2i(i & 3, i >> 2u), i32(layer), max(l, 0)).rgb; } return s / 16.0;
}
@compute @workgroup_size(8) fn means(@builtin(global_invocation_id) id: vec3u) { if (id.x >= arrayLength(&o)) { return; } o[id.x] = vec2f(dot(mean(color, id.x), vec3f(0.2126, 0.7152, 0.0722)), mean(arh, id.x).y); }`;

export function createBorrow(ctx, shared) {
  const { wg, materials: M } = ctx, { device } = wg, T = M.textures, leaves = new Map(); ctx.scene.traverse(o => { for (const m of [o.material].flat()) { const v = m?.userData?.variant; if (v?.atlas && m.uniforms?.uAtlasAlb && !leaves.has(v.atlas)) leaves.set(v.atlas, m.uniforms); } });
  const known = tex => (tex && wg.texture(tex)) || null, names = [...leaves.keys()], singles = ATLAS.flatMap((u, k) => names.map(n => ({ set: n, k, tex: () => leaves.get(n)[u].value }))).slice(0, shared - 3), pics = [...KINDS.map(k => ({ k, tex: () => T.arrays[k].tex })), ...singles], none = device.createTexture({ label: 'no picture', size: [1, 1, 1], format: 'rgba8unorm', usage: GPUTextureUsage.TEXTURE_BINDING });
  const whole = t => t.createView({ dimension: '2d-array' }), handle = (layer, pic, finest, xy) => 1 + (layer | pic << 12 | finest << 17 | (xy ? XY : 0));
  /** finest level of a tiling set in an array of this size, -1: nothing there */ const finest = (set, size) => { if (!(T.at(set) >= 0)) return -1; const have = T.isReady(set) ? 1024 >> (T.finest?.(set) || 0) : SMALL; return Math.max(0, Math.log2(size / have)); };
  /** luminance of the colours, roughness: means of every layer */
  async function means() {
    const a = known(T.arrays.albedo.tex), b = known(T.arrays.arh.tex), n = a.depthOrArrayLayers, U = GPUBufferUsage, o = device.createBuffer({ size: n * 8, usage: U.STORAGE | U.COPY_SRC }), r = device.createBuffer({ size: n * 8, usage: U.COPY_DST | U.MAP_READ });
    const pipe = await device.createComputePipelineAsync({ label: 'means of the pictures', layout: 'auto', compute: { module: device.createShaderModule({ code: MEANS }), entryPoint: 'means' } }), e = device.createCommandEncoder(), c = e.beginComputePass(); c.setPipeline(pipe); c.setBindGroup(0, device.createBindGroup({ layout: pipe.getBindGroupLayout(0), entries: [whole(a), whole(b), { buffer: o }].map((resource, binding) => ({ binding, resource })) })); c.dispatchWorkgroups(Math.ceil(n / 8)); c.end();
    e.copyBufferToBuffer(o, 0, r, 0, n * 8); device.queue.submit([e.finish()]); await r.mapAsync(GPUMapMode.READ); const v = new Float32Array(r.getMappedRange().slice(0)); o.destroy(); r.destroy(); return v;
  }
  const self = {
    shared, jobs: [], blocks: 0, smudge: 0, /** edges of the pictures */ get sizes() { return Array.from({ length: Math.ceil(shared / 4) * 4 }, (_, i) => known(pics[i]?.tex())?.width || 1); }, views: () => Array.from({ length: shared }, (_, i) => whole(known(pics[i]?.tex()) || none)), noise: () => whole(known(M.uniforms.uMapArr.value) || none),
    /** all of them on the card? */ get ready() { return KINDS.every(k => known(T.arrays[k].tex)) && !!known(M.uniforms.uMapArr.value); },
    /** sets: what the packed scene uses, materials: text with what is cut out */
    async places(sets, materials) {
      const mean = await means(), cuts = cutsOf(materials), out = [], jobs = []; for (const s of sets) {
        const e = { set: s.set, albedo: 0, normal: 0, arh: 0, lum: 1, rough: .5, mask: 0 }, cut = s.cut && cuts.get(s.set); let from = null;
        if (s.atlas) singles.forEach((q, i) => { const t = q.set === s.set && known(q.tex()); if (!t || t.width < 2) return; e[KINDS[q.k]] = handle(0, 3 + i, 0, q.k === 1); if (!q.k) from = [t, 0, 0]; });
        else { const l = T.layer.get(s.set); if (l === undefined) continue; KINDS.forEach((k, i) => { const f = finest(s.set, T.arrays[k].size); if (f < 0) return; e[k] = handle(l, i, f, i === 1); if (!i) from = [known(T.arrays[k].tex), l, f]; }); e.lum = mean[2 * l] || 1; e.rough = mean[2 * l + 1] || .5; if (s.set === 'smudge') self.smudge = e.arh; }
        if (cut && from) { const [t, layer, f] = from; jobs.push({ set: s.set, size: t.width >> f, layer, least: cut, below: !s.atlas, dark: !s.atlas, view: t.createView({ dimension: '2d-array', baseMipLevel: f, mipLevelCount: 1 }) }); } out.push(e);
      }
      const plan = maskPlan(jobs); for (const j of jobs) j.place = plan.at.get(j.set); for (const e of out) e.mask = plan.codes.get(e.set) || 0; self.jobs = jobs; self.blocks = plan.blocks; return out;
    },
    dispose() { none.destroy(); } };
  return self;
}
