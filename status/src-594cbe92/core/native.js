// Rust kernels (engine/crates/status-core, built into assets/core by tools/build-wasm.sh) for work that is too heavy for JavaScript. The module has no imports, so every user can
// have a copy with a memory of its own. Where this gives null (no WebAssembly, file missing, ?wasm=0) the callers go on with their JavaScript.
import { link } from './link.js'; import { lean, desk } from './quality.js';
const FILE = 'assets/core/status_core.8ff74120.wasm', WORKER = new URL('./worker.js', import.meta.url); let code = null, far = null;
/** the compiled module, once for all */
export const compiled = async ctx => (ctx.params?.get('wasm') === '0' || !ctx.assets.bin ? null : code ??= ctx.assets.bin(FILE).then(b => WebAssembly.compile(b)).catch(() => null));
/** a copy on this thread: fn = its functions; view(Type, address, n): numbers in its memory, to be made again whenever moved() says that the memory has grown */
export async function kernel(ctx) {
  const m = await compiled(ctx); if (!m) return null; let fn, last = null; try { fn = (await WebAssembly.instantiate(m)).exports; } catch (e) { console.warn('status-core', e?.message || e); return null; }
  return { fn, view: (T, at, n) => new T(fn.memory.buffer, at, n), moved() { const b = fn.memory.buffer; if (b === last) return false; last = b; return true; } };
}
/** a copy on another thread, one for the whole app: { call(op, data, transfer) -> Promise<{ out, ms }>, mode }, operations in worker.js. track: the page is not complete before the answer is there */
export async function helper(ctx) {
  const module = await compiled(ctx); if (!module) return null;
  return far ??= link({ url: WORKER, here: () => import('./worker.js'), name: 'status-core' }).then(async h => { await h.call('init', { module, less: lean && !desk }); return h; }).catch(e => { console.warn('status-core worker', e); return null; });
}
