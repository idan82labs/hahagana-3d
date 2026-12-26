// The numbers of a frame for the rays (wgsl/frame.wgsl.js), written once per frame from the uniforms that the renderer has anyway. No objects are made: about 2 kB, some microseconds.
import { FRAME, PLACES } from './wgsl/frame.wgsl.js';
/** get(name) -> value of a uniform of the renderer. `set` afterwards writes the fields that do not come from one: set('size', x, y, z, w) */
export function createFrame() {
  const data = new ArrayBuffer(PLACES.bytes), F = new Float32Array(data), I = new Int32Array(data), U = new Uint32Array(data), jobs = [];
  /** v: number, vector, matrix, plain array of numbers */
  const one = (at, v, whole) => { if (typeof v === 'number') { if (whole) U[at] = v; else F[at] = v; } else if (typeof v === 'boolean') F[at] = +v; else if (v.elements) F.set(v.elements, at); else if (v.isVector2) { F[at] = v.x; F[at + 1] = v.y; } else if (v.isVector3) { F[at] = v.x; F[at + 1] = v.y; F[at + 2] = v.z; } else if (v.isVector4) { F[at] = v.x; F[at + 1] = v.y; F[at + 2] = v.z; F[at + 3] = v.w; } else if (v.isColor) { F[at] = v.r; F[at + 1] = v.g; F[at + 2] = v.b; } else for (let i = 0, D = whole ? U : F; i < v.length; i++) D[at + i] = v[i]; };
  for (const [name, type, from, n] of FRAME) { if (!from) continue; const at = PLACES[name] / 4, step = type === 'mat4x4f' ? 16 : type === 'f32' ? 1 : type === 'vec2f' ? 2 : 4, whole = type === 'u32' || type === 'i32' || type === 'vec4u'; // f32 and vec2f arrays are packed into vec4f
    jobs.push(get => { const v = typeof from === 'function' ? from(get) : get(from); if (v === null || v === undefined) return; if (!n) one(at, v, whole); else for (let i = 0; i < n && i < v.length; i++) one(at + i * step, v[i], whole); }); }
  return { data, F, U, I, fill(get) { for (const j of jobs) j(get); }, set(name, ...v) { const at = PLACES[name] / 4, whole = FRAME.find(x => x[0] === name)[1].includes('u'); for (let i = 0; i < v.length; i++) (whole ? U : F)[at + i] = v[i]; } };
}
