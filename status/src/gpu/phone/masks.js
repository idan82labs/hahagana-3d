// Cut-out pictures (leaves, mesh cloth) as bits: solid or hole, 16 x 8 texels in every vec4u, rows of such blocks from the top. So a ray asks four bytes instead of a picture, and the kernels that follow rays need none.
const SHADER = /* wgsl */ `
struct Job { layer: u32, place: u32, below: u32, dark: u32, least: f32, a: f32, b: f32, c: f32 }
@group(0) @binding(0) var pic: texture_2d_array<f32>;
@group(0) @binding(1) var<storage, read_write> bits: array<vec4u>;
@group(0) @binding(2) var<uniform> job: Job;
@compute @workgroup_size(8, 8) fn mask(@builtin(global_invocation_id) id: vec3u) {
  let n = textureDimensions(pic).x; let w = n >> 4u; if (id.x >= w || id.y >= n >> 3u) { return; } var v = vec4u(0u);
  for (var i = 0u; i < 128u; i++) {
    let x = id.x * 16u + (i & 15u); let y = id.y * 8u + (i >> 4u); let c = textureLoad(pic, vec2i(i32(x), i32(select(y, n - 1u - y, job.below != 0u))), i32(job.layer), 0);
    if (select(c.a, c.r, job.dark != 0u) >= job.least) { v[i >> 5u] |= 1u << (i & 31u); }
  }
  bits[job.place + id.y * w + id.x] = v;
}`;
const blocks = n => n * n / 128;
/** list of { set, size } -> { codes: Map(set -> number for Builder::set_pictures), at: Map(set -> first block), blocks: all together }. Code: first block | log2(size / 16) << 28 */
export function maskPlan(list) { const codes = new Map(), at = new Map(); let n = 0; for (const { set, size } of list) { if (size < 32 || size & size - 1) throw new Error('masks need edges of a power of two'); at.set(set, n); codes.set(set, (n | Math.log2(size / 16) << 28) >>> 0); n += blocks(size); } return { codes, at, blocks: n }; }
/** which sets are cut out, and from which opacity on they are solid: text of the materials -> Map(set -> threshold) */
export function cutsOf(materials) { const o = new Map(); for (const m of Object.values(JSON.parse(materials))) { const k = m.set || m.atlas; if (k && m.alphaTest > 0 && !o.has(k)) o.set(k, m.alphaTest); } return o; }
/** writes the bits of all pictures, one after the other, breathe() is awaited after each: jobs { view (2d-array), size, layer, place, least, below: bottom row first, dark: holes are dark, not transparent } into `buffer`, whose first block has the number `first` */
export async function drawMasks(device, buffer, first, jobs, breathe = async () => {}) {
  const pipe = await device.createComputePipelineAsync({ label: 'masks', layout: 'auto', compute: { module: device.createShaderModule({ label: 'masks', code: SHADER }), entryPoint: 'mask' }  });
  for (const j of jobs) { const enc = device.createCommandEncoder(), c = enc.beginComputePass({ label: 'masks' }), d = new ArrayBuffer(32), u = device.createBuffer({ size: 32, usage: GPUBufferUsage.UNIFORM | GPUBufferUsage.COPY_DST }); new Uint32Array(d).set([j.layer, first + j.place, j.below ? 1 : 0, j.dark ? 1 : 0]); new Float32Array(d)[4] = j.least; device.queue.writeBuffer(u, 0, d); c.setPipeline(pipe); c.setBindGroup(0, device.createBindGroup({ layout: pipe.getBindGroupLayout(0), entries: [{ binding: 0, resource: j.view }, { binding: 1, resource: { buffer } }, { binding: 2, resource: { buffer: u } }] })); c.dispatchWorkgroups(Math.ceil(j.size / 128), Math.ceil(j.size / 64)); c.end(); device.queue.submit([enc.finish()]); u.destroy(); await breathe(); }
}
