// Textures of the materials: arrays by size, each seen as plain numbers and as sRGB colour; smaller copies are made on the graphics card (box filter in linear light, colours weighted by opacity).
export const ARRAYS = 6, SIZES = [2048, 1024, 512, 256, 128, 64];
const SHADER = `@group(0) @binding(0) var src: texture_2d<f32>;
@vertex fn v(@builtin(vertex_index) i: u32) -> @builtin(position) vec4f { return vec4f(f32(i & 1u) * 4.0 - 1.0, f32(i >> 1u) * 4.0 - 1.0, 0.0, 1.0); }
@fragment fn f(@builtin(position) p: vec4f) -> @location(0) vec4f {
  let q = vec2i(p.xy) * 2; let m = vec2i(textureDimensions(src)) - 1; var c = vec3f(0.0); var a = 0.0; var n = 0.0;
  for (var i = 0; i < 4; i++) { let t = textureLoad(src, min(q + vec2i(i & 1, i >> 1u), m), 0); let w = t.a + 0.00004; c += t.rgb * w; a += t.a; n += w; }
  return vec4f(c / n, a * 0.25);
}`;
export const levels = n => Math.floor(Math.log2(n)) + 1;
export function mipMaker(device) {
  const module = device.createShaderModule({ code: SHADER }), pipes = {}, pipe = format => (pipes[format] ||= device.createRenderPipeline({ layout: 'auto', vertex: { module, entryPoint: 'v' }, fragment: { module, entryPoint: 'f', targets: [{ format }] }, primitive: { topology: 'triangle-list' } }));
  /** all smaller levels of one layer; srgb: average in linear light */
  return (enc, texture, layer, srgb) => {
    const format = srgb ? 'rgba8unorm-srgb' : 'rgba8unorm', p = pipe(format), view = l => texture.createView({ format, dimension: '2d', baseMipLevel: l, mipLevelCount: 1, baseArrayLayer: layer, arrayLayerCount: 1 });
    for (let l = 1; l < texture.mipLevelCount; l++) { const r = enc.beginRenderPass({ colorAttachments: [{ view: view(l), loadOp: 'clear', storeOp: 'store', clearValue: [0, 0, 0, 0] }] }); r.setPipeline(p); r.setBindGroup(0, device.createBindGroup({ layout: p.getBindGroupLayout(0), entries: [{ binding: 0, resource: view(l - 1) }] })); r.draw(3); r.end(); }
  };
}
/** list of { size } -> where each picture goes: { handles: [1 + layer | array << 12], arrays: [{ size, layers }] } */
export function arrange(list) {
  const by = new Map(); for (const t of list) by.set(t.size, (by.get(t.size) || 0) + 1);
  const sizes = [...by.keys()].sort((a, b) => b - a); if (sizes.length > ARRAYS) throw new Error('too many different picture sizes'); // the page scales to powers of two
  const next = sizes.map(() => 0); return { handles: list.map(t => { const a = sizes.indexOf(t.size); return 1 + (next[a]++ | a << 12); }), arrays: sizes.map((size, i) => ({ size, layers: next[i] })) };
}
/** what queue.writeTexture does, for four bytes per texel, but only the card writes: Safari lets the processor write whenever nothing is under way, and a texture that sees both loses levels that the card has made (GitHub's Macs, round 22).
 * The copy goes into enc; the answer is its buffer: destroy it after the submit */
export function upload(device, enc, to, px, w, h) {
  const row = Math.ceil(w / 64) * 256, line = w * 4, from = device.createBuffer({ label: 'upload', size: row * h, usage: GPUBufferUsage.COPY_SRC | GPUBufferUsage.COPY_DST }), u = new Uint8Array(px.buffer, px.byteOffset, line * h); let a = u;
  if (row !== line) { a = new Uint8Array(row * h); for (let y = 0; y < h; y++) a.set(u.subarray(y * line, (y + 1) * line), y * row); }
  device.queue.writeBuffer(from, 0, a); enc.copyBufferToTexture({ buffer: from, bytesPerRow: row, rowsPerImage: h }, to, [w, h]); return from;
}
export const arrayBytes = a => a.layers * a.size * a.size * 4 * 4 / 3;
/** the arrays on the graphics card; put(i, pixels) uploads picture i */
export function createArrays(device, mem, plan) {
  const mips = mipMaker(device), T = plan.arrays.map((a, i) => mem.texture({ label: `pictures ${a.size}`, size: [a.size, a.size, a.layers], format: 'rgba8unorm', viewFormats: ['rgba8unorm-srgb'], mipLevelCount: levels(a.size), usage: GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.COPY_DST | GPUTextureUsage.RENDER_ATTACHMENT }, arrayBytes(a)));
  const none = mem.texture({ label: 'no picture', size: [1, 1, 1], format: 'rgba8unorm', viewFormats: ['rgba8unorm-srgb'], usage: GPUTextureUsage.TEXTURE_BINDING }, 4), view = (i, format) => (T[i] || none).createView({ dimension: '2d-array', format });
  return { textures: T, data: Array.from({ length: ARRAYS }, (_, i) => view(i, 'rgba8unorm')), color: Array.from({ length: ARRAYS }, (_, i) => view(i, 'rgba8unorm-srgb')), sizes: Array.from({ length: 8 }, (_, i) => plan.arrays[i]?.size || 1),
    put(i, px, srgb) { const h = plan.handles[i] - 1, a = h >> 12, layer = h & 4095, n = plan.arrays[a].size, enc = device.createCommandEncoder(); const from = upload(device, enc, { texture: T[a], origin: [0, 0, layer] }, px, n, n); mips(enc, T[a], layer, srgb); device.queue.submit([enc.finish()]); from.destroy(); } };
}
