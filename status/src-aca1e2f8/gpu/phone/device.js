// The graphics card by way of WebGPU. Returns null wherever the path tracer cannot run; the caller then stays with WebGL2.
const MB = 1048576;
/** { device, info, limits, features, timestamps, lost: promise } or null. min: bytes that one buffer must be able to hold */
export async function openDevice({ min = 256 * MB, max = 1024 * MB, power = 'high-performance' } = {}) {
  const gpu = globalThis.navigator?.gpu; if (!gpu) return null;
  try {
    const adapter = await gpu.requestAdapter({ powerPreference: power }); if (!adapter) return null;
    const L = adapter.limits, room = Math.min(max, L.maxStorageBufferBindingSize, L.maxBufferSize); if (room < min || L.maxStorageBuffersPerShaderStage < 8 || L.maxTextureArrayLayers < 256) return null;
    const want = ['timestamp-query', 'texture-compression-bc', 'texture-compression-astc'].filter(f => adapter.features.has(f)), device = await adapter.requestDevice({ requiredFeatures: want, requiredLimits: { maxStorageBufferBindingSize: room & ~3, maxBufferSize: room & ~3, maxTextureDimension2D: Math.min(L.maxTextureDimension2D, 8192) } });
    const i = adapter.info || {}; return { device, room, info: { vendor: i.vendor || '', architecture: i.architecture || '', device: i.device || '', description: i.description || '', soft: !!(i.isFallbackAdapter ?? adapter.isFallbackAdapter) || /swiftshader|software|llvmpipe|basic render/i.test(`${i.vendor} ${i.architecture} ${i.device} ${i.description}`) }, features: want, timestamps: want.includes('timestamp-query'), lost: device.lost };
  } catch (e) { console.info('path tracer: no WebGPU device', e?.message || e); return null; }
}
/** keeps account of what is allocated */
export function ledger(device) {
  const list = new Map(); let bytes = 0;
  const add = (r, n) => { list.set(r, n); bytes += n; return r; };
  return { get bytes() { return bytes; }, /** what for: [name, bytes], largest first */ get parts() { const o = {}; for (const [r, n] of list) o[r.label] = (o[r.label] || 0) + n; return Object.entries(o).sort((a, b) => b[1] - a[1]); }, buffer: (size, usage, label, o) => add(device.createBuffer({ size: Math.max(Math.ceil(size / 4) * 4, 16), usage, label, ...o }), size), texture: (d, n) => add(device.createTexture(d), n), drop(r) { if (!r || !list.has(r)) return; bytes -= list.get(r); list.delete(r); r.destroy(); }, clear() { for (const r of list.keys()) r.destroy(); list.clear(); bytes = 0; } };
}
