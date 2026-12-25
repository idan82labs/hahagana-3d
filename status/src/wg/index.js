// Opens WebGPU for the whole page: device, layer for three.js (layer.js), what the other modules use (README.md). null = the page draws with WebGL2 as before.
import { createLayer } from './layer.js';
const WANTED = ['shader-f16', 'subgroups', 'timestamp-query', 'texture-compression-astc', 'texture-compression-etc2', 'texture-compression-bc', 'rg11b10ufloat-renderable', 'float32-filterable', 'indirect-first-instance', 'bgra8unorm-storage'];
const MOST = ['maxTextureDimension2D', 'maxTextureArrayLayers', 'maxSampledTexturesPerShaderStage', 'maxSamplersPerShaderStage', 'maxStorageBuffersPerShaderStage', 'maxStorageTexturesPerShaderStage', 'maxStorageBufferBindingSize', 'maxBufferSize', 'maxUniformBufferBindingSize', 'maxVertexBuffers', 'maxInterStageShaderVariables', 'maxColorAttachmentBytesPerSample', 'maxComputeWorkgroupStorageSize', 'maxComputeInvocationsPerWorkgroup', 'maxComputeWorkgroupSizeX', 'maxComputeWorkgroupSizeY'];

/** why: receives the reason when there is none */
export async function open(canvas, { report, why = () => {} } = {}) {
  if (!navigator.gpu) return why('no WebGPU in this browser'), null;
  const adapter = await navigator.gpu.requestAdapter({ powerPreference: 'high-performance' }).catch(() => null); if (!adapter) return why('no adapter'), null;
  const requiredLimits = {}; for (const k of MOST) if (adapter.limits[k] !== undefined) requiredLimits[k] = adapter.limits[k];
  const requiredFeatures = WANTED.filter(f => adapter.features.has(f)), [device, pack] = await Promise.all([adapter.requestDevice({ requiredFeatures, requiredLimits }).catch(e => (why(String(e)), null)), fetch('assets/wg/programs.json').then(r => (r.ok ? r.json() : null)).catch(() => null)]);
  if (!device || !pack) return why(device ? 'no translated shaders' : 'no device'), null; const layer = createLayer({ canvas, device, adapter, pack, report }), has = f => device.features.has(f); let renderer = null, frame = 0, busy = 0; layer.prepare({ lanes: 4 }).catch(e => report('webgpu', e));
  return {
    device, queue: device.queue, adapter, gl: layer.gl, layer, limits: device.limits, has: { f16: has('shader-f16'), subgroups: has('subgroups'), stamps: has('timestamp-query'), rg11: has('rg11b10ufloat-renderable'), astc: has('texture-compression-astc'), floatFilter: has('float32-filterable') },
    /** main.js, as soon as there is a renderer. A frame is only started when at most one other is under way: nobody else holds the page back, and work that piles up is felt as delay */
    join(r) { renderer = r; const loop = r.setAnimationLoop; r.setAnimationLoop = f => loop.call(r, f && ((t, x) => { if (busy > 1) return; f(t, x); layer.submit(); frame++; busy++; device.queue.onSubmittedWorkDone().then(() => { busy--; }, () => { busy--; }); })); }, get busy() { return busy; }, /** the sky and the passes of the picture can be drawn without waiting for the compiler */ get base() { return !layer.ahead(n => !/^(lite|glass|uber)/.test(n)); }, /** GPUTexture of a THREE.Texture | null */ texture: t => (t && renderer ? layer.gpuOf(renderer.properties.get(t).__webglTexture) : null), /** GPUBuffer of a buffer of the layer */ buffer: b => b?.gpu || null, encoder: () => layer.encoder(), compute: (label, run) => layer.compute(label, run), submit() { layer.submit(); }, /** marks textures and buffers of the layer that are used in the commands of this moment */ use: (...x) => layer.use(...x), get frame() { return frame; }, get stats() { return layer.stats; },
  };
}
