// Uniform block from the text of its WGSL struct, so that both sides cannot drift apart.
const SIZE = { f32: [1, 1], u32: [1, 1], i32: [1, 1], vec2f: [2, 2], vec2u: [2, 2], vec2i: [2, 2], vec3f: [3, 4], vec3u: [3, 4], vec4f: [4, 4], vec4u: [4, 4] }; // words, alignment
/** struct text -> { words, fields: { name: { at, n, int } } } */
export function layoutOf(code, name) {
  const body = new RegExp(`struct ${name} \\{([\\s\\S]*?)\\n\\}`).exec(code)[1].replace(/\/\/.*$/gm, ''), fields = {}; let at = 0;
  for (const m of body.matchAll(/(\w+)\s*:\s*(array<(\w+),\s*(\d+)>|\w+)\s*(?:,|$)/g)) { const [n, a] = SIZE[m[3] || m[2]], k = m[4] ? +m[4] : 1; at = Math.ceil(at / a) * a; fields[m[1]] = { at, n: m[4] ? n * k : n, int: /u32|i32|vec\d[ui]/.test(m[3] || m[2]) }; at += m[4] ? Math.ceil(n / 4) * 4 * k : n; }
  return { words: Math.ceil(at / 4) * 4, fields };
}
/** set({ name: number | array }) writes into `data` */
export function block(layout) {
  const data = new ArrayBuffer(layout.words * 4), f = new Float32Array(data), u = new Uint32Array(data);
  return { data, get: k => { const e = layout.fields[k], a = e.int ? u : f; return e.n === 1 ? a[e.at] : Array.from(a.subarray(e.at, e.at + e.n)); },
    set(o) { for (const k in o) { const e = layout.fields[k]; if (!e) throw new Error(`no such parameter: ${k}`); const a = e.int ? u : f, v = o[k]; if (e.n === 1) a[e.at] = v; else for (let i = 0; i < Math.min(e.n, v.length); i++) a[e.at + i] = v[i]; } return this; } };
}
