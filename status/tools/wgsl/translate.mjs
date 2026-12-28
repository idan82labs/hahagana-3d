// GLSL ES 3.00 of a WebGL2 program -> WGSL and what the layer (src/wg/layer.js) has to know about it: glslang (after the changes below) -> SPIR-V -> naga.
// Rows of render targets run upwards as in WebGL: the clip space of Vulkan, which the SPIR-V is written for, is upside down compared with WebGPU, naga turns it back, and so row 0 is y = -1, as in WebGL. Only the canvas needs it the other way round.
import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path'; import { spawnSync } from 'node:child_process';
export const TOOLS = { glslang: process.env.GLSLANG || 'glslangValidator', naga: process.env.NAGA || 'naga', opt: process.env.SPIRV_OPT || 'spirv-opt' };
const run = (c, a) => { const r = spawnSync(c, a, { encoding: 'utf8', maxBuffer: 1 << 28 }); if (r.error) throw new Error(`${c}: ${r.error.message}`); return { ok: r.status === 0, text: (r.stdout || '') + (r.stderr || ''), out: r.stdout }; };
/** `mediump` becomes real 16-bit arithmetic (GLSL: precision words inside functions, `precision mediump float;`, `uniform mediump …`). A browser without shader-f16 gets the text with f32 in its place, see src/wg/layer.js */
const HALF = ['--convert-relaxed-to-half', '--simplify-instructions', '--eliminate-dead-code-aggressive'];
const TEX = { sampler2D: ['texture2D', 'sampler'], sampler3D: ['texture3D', 'sampler'], sampler2DArray: ['texture2DArray', 'sampler'], samplerCube: ['textureCube', 'sampler'], sampler2DShadow: ['texture2D', 'samplerShadow'], sampler2DArrayShadow: ['texture2DArray', 'samplerShadow'], usampler2D: ['utexture2D', 'sampler'], isampler2D: ['itexture2D', 'sampler'], usampler3D: ['utexture3D', 'sampler'], usampler2DArray: ['utexture2DArray', 'sampler'] };
const LOC = { mat2: 2, mat3: 3, mat4: 4 }, BASE = { float: 'f', int: 'i', uint: 'u', bool: 'i' }, vec = t => { const m = /^(b|i|u)?vec([234])$/.exec(t); return m ? [m[1] === 'b' ? 'i' : m[1] || 'f', +m[2]] : BASE[t] ? [BASE[t], 1] : null; };
/** place in a uniform block: [alignment, size] in bytes; the same in std140 and in WGSL as long as arrays hold vectors of 3 or 4 or matrices */
const std = t => { const m = /^mat([34])$/.exec(t); if (m) return [16, 16 * m[1]]; const v = vec(t); if (!v) throw new Error('type of a uniform: ' + t); return [v[1] === 1 ? 4 : v[1] === 2 ? 8 : 16, v[1] * 4]; };
const hash = t => { let h = 5381; for (let i = 0; i < t.length; i++) h = (Math.imul(h, 33) ^ t.charCodeAt(i)) >>> 0; return h.toString(16); };
/** the key under which the layer looks a program up; the same function is in src/wg/layer.js */
export const keyOf = (v, f) => hash(v) + hash(f);

/** text -> what stands at the outermost level: { fn, text } functions, { text } everything else up to its semicolon */
function parts(text) {
  const out = []; let from = 0, depth = 0; for (let i = 0; i < text.length; i++) { const c = text[i];
    if (c === '(') depth++; else if (c === ')') depth--; else if (c === ';' && !depth) { out.push({ text: text.slice(from, i + 1) }); from = i + 1; }
    else if (c === '{') { let j = i + 1, d = 1; while (d) { const k = text[j++]; if (k === '{') d++; else if (k === '}') d--; } const m = /(\w+)\s*\([^()]*\)\s*$/.exec(text.slice(from, i)); i = j - 1; if (m && !depth) { out.push({ fn: m[1], text: text.slice(from, j) }); from = j; } } }
  if (text.slice(from).trim()) out.push({ text: text.slice(from) }); return out;
}
/** without functions that main() never reaches */
function live(text) { const P = parts(text), F = new Map(), on = new Set(), todo = ['main']; for (const p of P) if (p.fn) F.set(p.fn, (F.get(p.fn) || '') + p.text); const see = t => { for (const m of t.matchAll(/\b(\w+)\s*\(/g)) if (F.has(m[1]) && !on.has(m[1])) { on.add(m[1]); todo.push(m[1]); } }; on.add('main'); for (const p of P) if (!p.fn && /=/.test(p.text)) see(p.text); while (todo.length) see(F.get(todo.pop()) || ''); return P.filter(p => !p.fn || on.has(p.fn)); }
/** `x[…]` with any brackets inside -> `x[…]<tail>` */
function indexed(text, name, tail) { const re = new RegExp(`\\b${name}\\s*\\[`, 'g'); let out = '', at = 0, m; while ((m = re.exec(text))) { let i = re.lastIndex, d = 1; while (d) { const c = text[i++]; if (c === '[') d++; else if (c === ']') d--; } out += text.slice(at, i) + tail; at = i; re.lastIndex = i; } return out + text.slice(at); }

/** after `mediump`: SPIR-V takes 16-bit numbers for the place of a look-up, WGSL only 32 bits. Every look-up is a statement of its own in the text of naga */
function wide(t) {
  if (!/\bf16\b/.test(t)) return t; const kind = new Map([...t.matchAll(/^var (\w+): (texture_\w+)/gm)].map(m => [m[1], m[2]])), re = /\btexture(Sample|Gather)(\w*)\(/g; let out = '', at = 0;
  for (let m; (m = re.exec(t));) { const args = []; let i = re.lastIndex, from = i, d = 0; for (;; i++) { const c = t[i]; if (c === '(' || c === '[') d++; else if ((c === ')' || c === ']') && d--) continue; if (d < 0 || (c === ',' && !d)) { args.push(t.slice(from, i).trim()); from = i + 1; if (d < 0) break; } }
    const k = kind.has(args[0]) ? 0 : 1, T = kind.get(args[k]); if (!T) continue; const v = `vec${/3d|cube/.test(T) ? 3 : 2}<f32>`, more = k + 3 + /array/.test(T), put = (n, type) => { if (!/^-?[\d.]+f$/.test(args[n])) args[n] = `${type}(${args[n]})`; };
    put(k + 2, v); if (/Grad/.test(m[2])) { put(more, v); put(more + 1, v); } else if (/Bias|Compare/.test(m[2]) || (/Level/.test(m[2]) && !/depth/.test(T))) put(more, 'f32'); out += t.slice(at, re.lastIndex) + args.join(', '); at = re.lastIndex = i; }
  return out + t.slice(at);
}
/** functions with a sampler among their parameters -> a copy for every sampler they are called with: Vulkan has no sampler that is texture and filter in one as a parameter */
function unsampled(text) {
  for (let round = 0; round < 20; round++) {
    const P = parts(text), F = P.filter(p => p.fn && /\(([^()]*\bu?i?sampler\w+\s+\w+[^()]*)\)\s*\{/.test(p.text)); if (!F.length) return text; const S = new Set([...text.matchAll(/\buniform\s+u?i?sampler\w+\s+([^;]+);/g)].flatMap(m => m[1].split(',').map(s => s.trim()))), made = new Map();
    const calls = (t, f, run) => { const re = new RegExp(`\\b${f}\\s*\\(`, 'g'); let out = '', at = 0, m; while ((m = re.exec(t))) { let i = re.lastIndex, d = 1, from = i; const args = []; while (d) { const c = t[i++]; if (c === '(') d++; else if (c === ')') { d--; if (!d) args.push(t.slice(from, i - 1)); } else if (c === ',' && d === 1) { args.push(t.slice(from, i - 1)); from = i; } } const r = run(args); if (r) { out += t.slice(at, m.index) + r; at = i; re.lastIndex = i; } } return out + t.slice(at); };
    for (const p of F) { const m = /^([\s\S]*?)\b(\w+)\s*\(([^()]*)\)\s*\{/.exec(p.text), par = m[3].split(',').map(s => s.trim()), at = par.map((s, i) => (/\bu?i?sampler\w+\s+\w+$/.test(s) ? i : -1)).filter(i => i >= 0), nm = par.map(s => /(\w+)$/.exec(s)[1]), rest = p.text.slice(m[0].length);
      const use = t => calls(t, m[2], args => { if (args.length !== par.length || !at.every(i => S.has(args[i].trim()))) return; const k = [m[2], ...at.map(i => args[i].trim())].join('_of_'); if (!made.has(k)) { let b = rest; for (const i of at) b = b.replace(new RegExp(`\\b${nm[i]}\\b`, 'g'), args[i].trim()); made.set(k, { before: p, text: `${m[1]}${k}(${par.filter((_, i) => !at.includes(i)).join(', ')}) {${b}` }); } return `${k}(${args.filter((_, i) => !at.includes(i)).join(',')})`; });
      for (const q of P) if (q.fn && q !== p) q.text = use(q.text); }
    if (!made.size) return P.filter(p => !F.includes(p)).map(p => p.text).join('\n'); text = P.map(p => [...made.values()].filter(c => c.before === p).map(c => c.text).join('\n') + (F.includes(p) ? '' : p.text)).join('\n');
  } return text;
}

let tmp; export function translate({ name, v, f }) {
  tmp ||= fs.mkdtempSync(path.join(os.tmpdir(), 'wgsl-')); const file = n => path.join(tmp, name.replace(/[^\w.-]+/g, '_') + '-' + process.pid + n), fail = (w, t) => { throw new Error(`${name}: ${w}: ${t}`); };
  // 1. what the preprocessor leaves
  const pre = (t, stage) => { const p = file('.in.' + stage); fs.writeFileSync(p, t); const r = run(TOOLS.glslang, ['-E', p]); if (!r.ok) fail('preprocessor', r.text.slice(0, 500)); return r.out.replace(/^\s*#.*$/gm, '').replace(/\bprecision\s+(?!mediump\s+float|highp\s+float)\w+\s+\w+\s*;/g, '').replace(/^\s*precision\s+highp\s+float\s*;/, '').replace(/\blowp\b/g, 'mediump').replace(/\n{2,}/g, '\n'); };
  let V = pre(v, 'vert'), F = pre(f, 'frag'); const point = /\bgl_PointSize\b/.test(V);
  if (point) { // WebGPU has only points of one pixel: a square for each, six corners, the attributes per instance (the layer does that)
    V = 'float pointSize_; uniform vec4 uPointPx_; out vec2 vPoint_;\n' + V.replace(/\bgl_PointSize\b/g, 'pointSize_').replace(/\bvoid\s+main\s*\(\s*(void)?\s*\)/, 'void main_()').replace(/\bgl_VertexID\b/g, 'gl_InstanceIndex')
      + '\nvoid main() { pointSize_ = 1.; main_(); int k = gl_VertexIndex; vec2 c = vec2(k == 1 || k == 3 || k == 4 ? 1. : 0., k == 2 || k == 4 || k == 5 ? 1. : 0.); vPoint_ = vec2(c.x, 1. - c.y); gl_Position.xy += (c * 2. - 1.) * pointSize_ * uPointPx_.xy * gl_Position.w; }\n';
    F = 'in vec2 vPoint_;\n' + F.replace(/\bgl_PointCoord\b/g, 'vPoint_');
  }
  if (/\bgl_DrawID\b/.test(V)) V = V.replace(/\bgl_InstanceID\b/g, '(gl_InstanceIndex & 65535)').replace(/\bgl_DrawID\b/g, '(gl_InstanceIndex >> 16 & 65535)'); // several draws in one call: the layer counts them in the upper half of the first instance
  let A = live(unsampled(V)), B = live(unsampled(F)); const soft = new Set(); for (const L of [A, B]) for (const p of L) if (!p.fn && !/^\s*precision\b/.test(p.text)) { const m = /\buniform\s+mediump\s+\w+\s+([^;]+);/.exec(p.text); if (m) for (const k of m[1].matchAll(/(\w+)\s*(?:\[[^\]]*\])?\s*(?:,|$)/g)) soft.add(k[1]); if (/\b(uniform|in|out)\b/.test(p.text)) p.text = p.text.replace(/\b(highp|mediump)\b\s*/g, ''); } const body = L => L.filter(p => p.fn || /=/.test(p.text)).map(p => p.text).join('\n');
  // 2. declarations
  const U = new Map(), S = new Map(), attrs = [], loc = new Map(); let n = 0, a = 0, outs = 0;
  const names = l => l.split(',').map(s => { const m = /^\s*(\w+)\s*(?:\[\s*([^\]]+?)\s*\])?\s*$/.exec(s); if (!m) fail('declaration', l); return [m[1], m[2] ? +m[2].replace(/u$/, '') : 0]; }), reads = (k, t) => new RegExp(`\\b${k}\\b`).test(t);
  const VB = body(A), FB = body(B), common = (s, by) => { const m = /^\s*(?:layout\s*\([^)]*\)\s*)?uniform\s+(\w+)\s+([^;{]+);$/.exec(s); if (!m) return; for (const [k, c] of names(m[2])) { if (!reads(k, by)) continue; if (TEX[m[1]]) { if (c) fail('array of samplers', k); S.set(k, m[1]); } else { if (Number.isNaN(c)) fail('length of the array', k); const o = U.get(k); if (o && (o.type !== m[1] || o.count !== c)) fail('uniform declared twice', k); U.set(k, { type: m[1], count: c }); } } return ''; };
  const pass = (m, dir) => { const q = (m[1] || '').trim(); return names(m[3]).map(([k, c]) => { if (!reads(k, FB)) return dir === 'in' ? '' : `${m[2]} ${k}${c ? `[${c}]` : ''};`; /* Safari counts what goes from stage to stage */ if (!loc.has(k)) { if (dir === 'in') fail('nobody writes', k); loc.set(k, n); n += (LOC[m[2]] || 1) * (c || 1); } return `layout(location = ${loc.get(k)}) ${q} ${dir} ${m[2]} ${k}${c ? `[${c}]` : ''};`; }).join(' '); }, IO = d => new RegExp(`^\\s*((?:(?:flat|smooth|centroid|invariant)\\s+)*)${d}\\s+(\\w+)\\s+([^;(){}=]+);$`);
  // The pixel stage comes first: its numbers and textures stand in front, in its own order, and it is told of no others. So programs that differ in the corner stage alone have the same text for the pixels, letter by letter, and a graphics driver compiles that once
  for (const p of B) if (!p.fn) p.text = common(p.text, FB) ?? p.text; const front = [U.size, S.size];
  for (const p of A) if (!p.fn) { let r = common(p.text, VB), m; if (r === undefined && (m = IO('out').exec(p.text))) r = pass(m, 'out'); if (r === undefined && (m = /^\s*(?:layout\s*\([^)]*\)\s*)?in\s+(\w+)\s+([^;(){}=]+);$/.exec(p.text))) r = names(m[2]).filter(([k]) => reads(k, VB)).map(([k]) => { attrs.push([k, a, m[1]]); a += LOC[m[1]] || 1; return `layout(location = ${attrs.at(-1)[1]}) in ${m[1]} ${k};`; }).join(' '); if (r !== undefined) p.text = r; }
  for (const p of B) if (!p.fn) { let r, m; if ((m = IO('in').exec(p.text))) r = names(m[3]).every(([k]) => !reads(k, FB)) ? '' : pass(m, 'in'); if (r === undefined && (m = /^\s*(?:layout\s*\(\s*location\s*=\s*(\d+)[^)]*\)\s*)?out\s+(\w+)\s+(\w+)\s*;$/.exec(p.text))) { outs = Math.max(outs, +(m[1] || 0) + 1); r = `layout(location = ${m[1] || 0}) out ${m[2]} ${m[3]};`; } if (r !== undefined) p.text = r; }
  V = A.map(p => p.text).join('\n').replace(/\bgl_VertexID\b/g, 'gl_VertexIndex').replace(/\bgl_InstanceID\b/g, 'gl_InstanceIndex'); F = B.map(p => p.text).join('\n');
  // 3. the block of numbers. Arrays of single numbers and pairs: 16 bytes apart in a block, 4 or 8 in WGSL -> arrays of vec4
  const uniforms = [], lines = []; let size = 0; for (const [k, u] of U) { const w = vec(u.type); let type = u.type === 'bool' ? 'int' : u.type; if (u.count && w && w[1] < 3) { type = { f: 'vec4', i: 'ivec4', u: 'uvec4' }[w[0]]; const tail = w[1] === 1 ? '.x' : '.xy'; V = indexed(V, k, tail); F = indexed(F, k, tail); }
    const [al, sz] = u.count ? [16, (Math.ceil(std(type)[1] / 16) * 16) * u.count] : std(type); size = Math.ceil(size / al) * al; uniforms.push([k, u.type, u.count, size]); size += sz; lines.push(`${soft.has(k) && /^vec|^float/.test(type) ? 'mediump ' : ''}${type} ${k}${u.type === 'bool' && !u.count ? '_b' : ''}${u.count ? `[${u.count}]` : ''}; `); } size = Math.ceil(size / 16) * 16;
  let b = 0; const textures = [...S].map(([k, t]) => [k, t, b++, b++]), D = (n = 1e9, k = 1e9) => '#version 450\n#extension GL_EXT_samplerless_texture_functions : enable\n' + (n && lines.length ? `layout(std140, set = 0, binding = 0) uniform Block_ { ${lines.slice(0, n).join('')}};\n` : '') + uniforms.filter(u => u[1] === 'bool' && !u[2]).map(([k]) => `#define ${k} (${k}_b != 0)\n`).join('') /* a block holds no yes or no */ + textures.slice(0, k).map(([k, t, i, j]) => { const [x, s] = TEX[t]; return `layout(set = 1, binding = ${i}) uniform ${x} ${k}_t; layout(set = 1, binding = ${j}) uniform ${s} ${k}_s;\n#define ${k} ${t}(${k}_t, ${k}_s)\n`; }).join('');
  // 4. translate
  const W = {}; for (const [stage, t] of [['vert', V], ['frag', F]]) { const p = file('.' + stage), full = (stage === 'frag' ? D(...front) : D()) + t; fs.writeFileSync(p, full); const r = run(TOOLS.glslang, ['-V', '--target-env', 'vulkan1.0', '-o', p + '.spv', p]);
    if (!r.ok) { const L = full.split('\n'); fail('glslang ' + stage, r.text.split('\n').filter(l => /ERROR/.test(l)).slice(0, 4).map(l => { const q = /:(\d+):/.exec(l); return l.replace(/^.*?:(\d+):/, '$1:') + (q ? ' | ' + (L[q[1] - 1] || '').trim().slice(0, 200) : ''); }).join('\n   ')); }
    if (/\bmediump\b/.test(full)) { const o = run(TOOLS.opt, [...HALF, p + '.spv', '-o', p + '.spv']); if (!o.ok) fail('spirv-opt ' + stage, o.text.slice(0, 500)); }
    const w = run(TOOLS.naga, [p + '.spv', p + '.wgsl']); if (!w.ok) fail('naga ' + stage, w.text.slice(0, 700)); W[stage] = wide(fs.readFileSync(p + '.wgsl', 'utf8').replace(/^\s+/gm, '')); }
  // 5. what the layer changes when it knows the arrays, the kind of depth and whether the target is the canvas: the head of the vertex stage and its last word on the position
  const m = /@vertex\s*\nfn main\((.*)\) -> (VertexOutput|@builtin\(position\)(?: @invariant)? vec4<f32>) \{\n/.exec(W.vert) || fail('naga', 'entry point'), args = m[1].split(/,\s*(?=@)/).filter(Boolean), at = args.filter(x => x.startsWith('@location')).map(x => /^@location\((\d+)\)(?: @interpolate\(\w+\))? (\w+): (.+)$/.exec(x).slice(1)), built = args.filter(x => x.startsWith('@builtin'));
  const y = /let (\w+) = (\w+(?:\.\w+)*)\.y;\n\2\.y = -\(\1\);\n/.exec(W.vert) || fail('naga', 'turned y'), tail = W.vert.slice(m.index + m[0].length), cut = tail.indexOf(y[0]);
  const vs = { head: W.vert.slice(0, m.index), attrs: at.map(([l, p, t]) => [+l, p, t]), built: built.join(', '), out: m[2], body: tail.slice(0, cut), pos: y[2], end: tail.slice(cut + y[0].length) };
  const has = new Map(); for (const [stage, bit] of [['vert', 1], ['frag', 2]]) for (const g of W[stage].matchAll(/@group\(1\) @binding\((\d+)\)\s*\nvar (\w+): ([^;]+);/g)) if (new RegExp(`\\b${g[2]}\\b`).test(W[stage].replace(g[0], ''))) { const o = has.get(+g[1]) || [g[3], 0]; o[1] |= bit; has.set(+g[1], o); }
  const slots = textures.map(([k, t, i, j]) => [k, t, has.get(i) || null, has.get(j) || null]), used = slots.filter(t => t[2]); if (used.some((t, i) => t !== slots[i])) fail('naga', 'a texture that nobody reads'); // the layer counts: slot k = bindings 2k and 2k + 1
  return { name, key: keyOf(v, f), point, /* covers its target completely */ full: /void main\(\) \{ vUv = uv; gl_Position = vec4\(position\.xy, 0\., 1\.\); \}/.test(v), outs, size, uniforms, attrs: attrs.filter(x => at.some(q => +q[0] === x[1])), textures: used, vs, fs: W.frag, depth: /@builtin\(frag_depth\)/.test(W.frag) };
}
