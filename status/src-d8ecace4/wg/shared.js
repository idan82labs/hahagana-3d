// Textures that are the same for all draws of the main pass stand in a bind group of their own, @group(2). All programs of that pass have the same layout for it, so it is set once per pass and stays when the program changes.
// Why: Safari goes through all textures of a group whenever the group is set, from version 27.2 on through every level and every layer of them; the three arrays of the surfaces alone have 2700 (tools/wgsl/README.md).
// The translated programs (assets/wg/programs.json) know nothing of it. There every texture stands in @group(1), at 2k and its sampler at 2k + 1; the lines that say so are changed just before the text goes to the compiler. So the pack stays as it is, and a graphics card with room for few textures per stage works without the shared group.
// Text and numbers only, no graphics: tools/wgsl/webkit.sh uses this file too.

/** programs of the main pass, by name */
const MAIN = /^(lite|glass|far)\b/;
/** the names, the largest first; those of one row share one sampler, because a stage has room for 16. Volumes stand first in their row: the third direction of the sampler has to be theirs */
const FILTERED = [['uAlbedoArr', 'uNormalArr'], ['uArhArr'], ['uMapArr', 'uMacroTex'], ['uEnv', 'uLampMap'], ['uAerialTex', 'uVolAll', 'uOutTex', 'uSunVis'], ['uShadowTex'], ['uCeil'], ['uG0', 'uG1', 'uG2', 'uG3', 'uCardA', 'uCardN'], ['uFac'], ['uFarSh']];
/** read texel by texel, without a sampler. Not here: uRays, whose pictures belong to somebody else and change with every frame */
const PLAIN = ['uShadowAux', 'uOfficeTex', 'uMatTex', 'uPaletteTex', 'uGlassTab', 'uBlindTex', 'uPlanTex', 'uBlueNoise'];

export const dimensionOf = wgsl => (/2d_array/.test(wgsl) ? '2d-array' : /3d/.test(wgsl) ? '3d' : /cube/.test(wgsl) ? 'cube' : '2d');
export const isComparison = wgsl => /comparison/.test(wgsl);
/** entry of a bind group layout for a texture. plain: it cannot be filtered */
export const textureEntry = (binding, visibility, wgsl, plain) => ({ binding, visibility, texture: { sampleType: /depth/.test(wgsl) ? 'depth' : /u32/.test(wgsl) ? 'uint' : /i32/.test(wgsl) ? 'sint' : plain ? 'unfilterable-float' : 'float', viewDimension: dimensionOf(wgsl) } });

/** programs of the pack → { slots: [{ name, wgsl, at, seen, filter }], filters: [{ at, seen, compare, slots }], by, entries } | null. seen: 1 vertex stage, 2 fragment stage; entries: of the bind group layout. All programs carry the whole list, so on a card with room for few textures per stage (16 in the software of the tests) it holds only the first names that fit beside what every program has of its own */
export function sharedTextures(programs, limits) {
  const mine = programs.filter(p => MAIN.test(p.name)), table = on => {
    const by = new Map(), all = []; for (const [f, names] of [...FILTERED.map(names => [{ at: 0, seen: 0, compare: null, slots: [] }, names]), [null, PLAIN]]) for (const name of names) for (const p of on.has(name) ? mine : []) {
      const [, , t, s] = p.textures.find(x => x[0] === name) || []; if (!t || (s && !f)) continue; let slot = by.get(name); if (!slot) { slot = { name, wgsl: t[0], at: by.size, seen: 0, filter: f }; by.set(name, slot); if (f) { f.slots.push(slot); if (!all.includes(f)) all.push(f); } }
      if (slot.wgsl !== t[0] || (s && f.compare !== null && f.compare !== isComparison(s[0]))) continue; slot.seen |= t[1]; if (s) { f.seen |= s[1]; f.compare = isComparison(s[0]); }
    }
    const slots = [...by.values()], filters = all.filter(f => f.seen), r = { slots, filters, by }; filters.forEach((f, i) => { f.at = slots.length + i; });
    for (const bit of [1, 2]) { const most = i => Math.max(0, ...mine.map(p => split(p, r).own.filter(k => p.textures[k][i]?.[1] & bit).length)); if (slots.filter(s => s.seen & bit).length + most(2) > limits.maxSampledTexturesPerShaderStage || filters.filter(f => f.seen & bit).length + most(3) > limits.maxSamplersPerShaderStage) return null; } return slots.length ? r : null;
  };
  const names = [...FILTERED.flat(), ...PLAIN]; let r = table(new Set(names)); if (!r) { const on = new Set(); for (const n of names) { on.add(n); const q = table(on); if (q) r = q; else on.delete(n); } } if (!r) return null;
  r.entries = [...r.slots.map(s => textureEntry(s.at, s.seen, s.wgsl, !s.filter?.seen)), ...r.filters.map(f => ({ binding: f.at, visibility: f.seen, sampler: { type: f.compare ? 'comparison' : 'filtering' } }))]; return r;
}

/** the file of the pack holds a text for the pixels that several programs have only once: `texts`, and fs is its number there */
export const openPack = ({ programs, texts = [] }) => ({ programs: programs.map(p => (typeof p.fs === 'number' ? { ...p, fs: texts[p.fs] } : p)) });
export function closePack(programs) { const n = new Map(), texts = []; for (const p of programs) n.set(p.fs, (n.get(p.fs) || 0) + 1); return { texts, programs: programs.map(p => { if (n.get(p.fs) < 2) return p; let i = texts.indexOf(p.fs); if (i < 0) i = texts.push(p.fs) - 1; return { ...p, fs: i }; }) }; }

/** which textures of a program stay in its own group (own: their numbers k) and which are shared (shared: [k, slot]) */
export function split({ name, textures }, table) {
  const own = [], shared = []; textures.forEach(([n, , t, s], k) => { const slot = table && MAIN.test(name) && table.by.get(n), f = slot?.filter; if (slot && t && slot.wgsl === t[0] && !(t[1] & ~slot.seen) && (!s || (f && !(s[1] & ~f.seen) && f.compare === isComparison(s[0])))) shared.push([k, slot]); else own.push(k); }); return { own, shared };
}

/** the text of a stage with the shared textures where they belong */
export function placed(text, { shared }) {
  if (!shared.length) return text; const at = new Map(shared), names = new Map(), done = new Set();
  text = text.replace(/@group\(1\) @binding\((\d+)\)\s*\nvar (\w+): ([^;]+);/g, (line, n, name, type) => { const slot = at.get(n >> 1), f = slot?.filter; if (!slot) return line; if (!(n & 1)) return `@group(2) @binding(${slot.at})\nvar ${name}: ${type};`; if (!f?.seen) return ''; names.set(name, 'smp' + f.at); if (done.has(f)) return ''; done.add(f); return `@group(2) @binding(${f.at})\nvar smp${f.at}: ${type};`; });
  return names.size ? text.replace(new RegExp(`\\b(${[...names.keys()].join('|')})\\b`, 'g'), n => names.get(n)) : text;
}

/** for graphics cards without 16-bit numbers: the same text with 32 bits. rough (tests): every conversion to 16 bits is still rounded like one, so that errors show on a card that has none */
export function widened(text, rough = false) {
  if (!/\bf16\b/.test(text)) return text; text = text.replace(/^\s*enable f16;\s*$/m, '').replace(/\b(vec[234]|mat[234]x[234])h\b/g, '$1<f16>').replace(/\b((?:0x[\da-fA-F.]+(?:p[+-]?\d+)?)|(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?)h\b/g, '$1f'); if (!rough) return text.replace(/\bf16\b/g, 'f32');
  let out = '', from = 0; const re = /\b(?:vec[234]<f16>|f16)\(/g, ends = []; // f16(x) → quantizeToF16(f32(x)): one more bracket where the call ends
  for (let m; (m = re.exec(text));) { let i = re.lastIndex, d = 1; while (d) { const c = text[i++]; if (c === '(') d++; else if (c === ')') d--; } ends.push([m.index, 'quantizeToF16('], [i, ')']); }
  for (const [i, s] of ends.sort((a, b) => a[0] - b[0])) { out += text.slice(from, i) + s; from = i; } return (out + text.slice(from)).replace(/\bf16\b/g, 'f32');
}
