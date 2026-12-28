// Bindings and readers of the scene. Layout of the buffers: engine/crates/rt-gpu/src/{geometry,tables}.rs; numbers of the page: src/gpu/scene.js
// shared: so many pictures of the renderer are read instead of our own arrays (phones, src/gpu/borrow.js)
const span = (n, f, end = '\n') => Array.from({ length: n }, (_, i) => f(i)).join(end);
export const scene = ({ arrays = 6, shared = 0, pictures = false } = {}) => /* wgsl */ `
struct Params {
  cam_pos: vec3f, width: u32,
  cam_x: vec3f, height: u32, // right, up (times half the picture at distance 1), forward
  cam_y: vec3f, cone: f32, // growth of a pixel's footprint per metre
  cam_z: vec3f, aperture: f32,
  shift: vec2f, focus: f32, sky_scale: f32,
  sun_dir: vec3f, sun_omc: f32, // 1 - cos of the radius
  sun_radiance: vec3f, sun_on: u32,
  lamps: array<vec4f, 2>,
  bounces: u32, roulette: u32, splits: u32, full_nee: u32, // ..., panes of which both ways are followed, surfaces that send a ray to every kind of light
  limit: f32, flags: u32, log2_spp: u32, seed: u32,
  slots: u32, extra: u32, tiles: u32, rows: u32, // paths in flight, room for further shadow rays, 8 x 8 pixel tiles per row, rows of the film (a ring)
  sweeps: vec4u, // paths per pixel and number of the first one in even sweeps over the picture, the same for odd ones
  turn: u32, until: u32, at_list: u32, at_masks: u32, // rows from one sweep to the next, pixels that may begin so far, where the lists of light samples are, where in \`nodes\` the solid texels of cut-out pictures are (trace.wgsl.js)
  at_lobes: u32, at_rows: u32, at_glass: u32, at_insts: u32,
  at_entries: u32, at_panes: u32, at_mirrors: u32, at_dim: u32,
  at_lnodes: u32, at_lights: u32, at_lslots: u32, at_env: u32,
  root: u32, mirrors: u32, lights: u32, offices: u32,
  tex_size: array<vec4f, ${shared ? Math.ceil(shared / 4) : 2}>, // edge of the pictures in each array
  wet: f32, sky_on: u32, tries: u32, gain: f32, // rain, is there a sky, lamps tried at the first surface, power of two that brings the light near 1
  cell_mid: vec3f, cell_size: f32, // memory of light (cache.wgsl.js): centre, edge of the smallest patches
  at_cells: u32, cell_mask: u32, spare2_: u32, learn: u32, // where it begins, number of patches - 1 (0 = none), how many of 256 new paths learn
  unit: f32, keep: f32, least: f32, chain: u32, // unit of the sums, visits after which old ones are forgotten, visits a patch needs to be believed, length of the paths that learn
  after: u32, // number of surfaces behind the first one that the memory of light must not stand for, plus one
  at_app: u32, smudge: u32, wear: f32, // rows of the real-time renderer (app.wgsl.js, 0 = none), picture of wipe marks and hands, strength of everyday wear
  level_y: array<vec4f, 3>, // height of the floors
  seam: array<vec4f, 6>, // joints of two clad walls: direction (x, z), - first joint, pitch; heights of two joints in every storey, on the roof, step on the ground floor; plane of the outer face
  sky_rows: vec2f, // rows of the picture of the sky as the eye sees it, and of the sky as a lamp below it (0 = the same one)
  pull: f32, pane: f32, // pane: how much of the unfiltered sky panes mirror (paneSky() in render/glsl/glass_optics.glsl.js), all of it by day
  hull: array<vec4f, 8>, notch: array<vec4f, 6>, // seen from a room the view outside is held back by this gain; the storey the camera stands on (render/exposure.js, BEYOND)
  house: vec4f, // places of the ground floor and of the highest storey with rooms in the list of storeys, from floor to floor (core/house.js)
}
const REGULARIZE = 1u; const CAUSTICS = 2u; const KEEP_SKY = 4u; const SHOW = 64u; const EARLY = 128u; // Params.flags; from bit 8 on: show only 1 colour, 2 normal, 3 roughness, 4 number of the material (tests)

@group(0) @binding(0) var<uniform> S: Params;
@group(0) @binding(1) var<storage, read> nodes: array<vec4u>;
@group(0) @binding(2) var<storage, read> tris: array<vec2u>; // blocks: corners of the triangles of a node, counted backwards, then the triangles
@group(0) @binding(3) var<storage, read> records: array<vec4u>; // two for every triangle
@group(0) @binding(4) var<storage, read> table: array<vec4u>;
@group(0) @binding(5) var sky_map: texture_2d<f32>;
@group(0) @binding(6) var sky_smp: sampler;

// ---------------------------------------------------------------- triangles (rt-gpu/src/geometry.rs)
const FILTER = 0x200000u; const CUT = 0x400000u; const BOX = 0x800000u; const LAMP_TRI = 0x10000000u; const FLAT = 0x80000000u;
/// corner on the grid of its piece
fn grid(i: u32) -> vec3f { let e = tris[i]; return vec3f(vec3u(e.x & 0x1fffffu, (e.x >> 21u) | ((e.y & 1023u) << 11u), (e.y >> 10u) & 0x1fffffu)); }
fn mat_of(e: vec2u) -> u32 { return (e.y >> 24u) | (((e.x >> 24u) & 15u) << 8u); }
/// uv of the first corner, edges to the second and third
struct Uvs { o: vec2f, a: vec2f, b: vec2f }
fn uvs_of(r: u32) -> Uvs {
  let k = bitcast<f32>((((records[2u * r].z >> 26u) & 31u) + 103u) << 23u); let q = records[2u * r + 1u];
  let d = vec4f(bitcast<vec4i>(vec4u(q.z << 16u, q.z, q.w << 16u, q.w)) >> vec4u(16u)) * k; return Uvs(bitcast<vec2f>(q.xy), d.xy, d.zw);
}
fn normal26(w: u32) -> vec3f { return oct_unfold(vec2f(vec2i(bitcast<i32>(w << 19u) >> 19u, bitcast<i32>(w << 6u) >> 19u)) / 4095.0); }
/// w: weights of the corners
fn tint_of(t: u32, w: vec3f) -> vec3f {
  if ((t >> 31u) == 0u) { return unpack4x8unorm(t).rgb; }
  let c = vec3f((vec3u(t) >> vec3u(0u, 5u, 11u)) & vec3u(31u, 63u, 31u)) / vec3f(31.0, 63.0, 31.0); return c * c * (dot(vec3f((vec3u(t) >> vec3u(16u, 21u, 26u)) & vec3u(31u)), w) / 31.0);
}

fn tf(i: u32) -> vec4f { return bitcast<vec4f>(table[i]); }
fn table_float(at: u32, i: u32) -> f32 { return bitcast<f32>(table[at + (i >> 2u)][i & 3u]); }

${pictures ? /* wgsl */ `
@group(2) @binding(0) var tex_smp: sampler;
@group(2) @binding(1) var noise_map: texture_2d_array<f32>;
const STAINS = 0u; const GRIT = ${shared ? 6 : 1}u; const WAVES = ${shared ? 7 : 2}u; // its layers: large stains, grain finer than a texel, waves of polished surfaces
${shared ? span(shared, i => `@group(2) @binding(${2 + i}) var pic${i}: texture_2d_array<f32>;`) : span(arrays, i => `@group(2) @binding(${2 + i}) var data${i}: texture_2d_array<f32>;\n@group(2) @binding(${2 + arrays + i}) var color${i}: texture_2d_array<f32>;`)}
${shared ? /* wgsl */ `
/// Picture handle: 0 = none, else 1 + layer | number of the picture << 12 | finest level that is there and wanted << 17 | the normal map holds x and y alone << 21. uv: one repeat = 1, first row at v = 0; width of the look-up in the same units
/// Tiling sets are three arrays (colour, normal, occlusion / roughness / height), stored with the bottom row first. Pictures of leaves and people have their own ones, first row on top
fn level_of(k: u32, width: f32, a: u32) -> f32 { return max(log2(max(width * S.tex_size[a >> 2u][a & 3u], 1.0)), f32((k >> 17u) & 15u)); }
fn with_z(c: vec4f, k: u32) -> vec4f { if ((k & 0x200000u) == 0u) { return c; } let e = c.xy * 2.0 - 1.0; return vec4f(c.xy, 0.5 + 0.5 * sqrt(max(1.0 - dot(e, e), 0.0)), 1.0); }
fn tex_a(h: u32, uv: vec2f, width: f32) -> vec4f { let k = h - 1u; return textureSampleLevel(pic0, tex_smp, vec2f(uv.x, -uv.y), k & 4095u, level_of(k, width, 0u)); }
fn tex_n(h: u32, uv: vec2f, width: f32) -> vec4f { let k = h - 1u; return with_z(textureSampleLevel(pic1, tex_smp, vec2f(uv.x, -uv.y), k & 4095u, level_of(k, width, 1u)), k); }
fn tex_r(h: u32, uv: vec2f, width: f32) -> vec4f { let k = h - 1u; return textureSampleLevel(pic2, tex_smp, vec2f(uv.x, -uv.y), k & 4095u, level_of(k, width, 2u)); }
fn leaf(h: u32, uv: vec2f, width: f32) -> vec4f {
  let k = h - 1u; let l = k & 4095u; let a = (k >> 12u) & 31u; let lod = level_of(k, width, a); var c: vec4f;
  ${span(shared - 3, i => `${i < shared - 4 ? `if (a == ${i + 3}u) ` : ''}{ c = textureSampleLevel(pic${i + 3}, tex_smp, uv, l, lod); }`, ' else ')} return with_z(c, k);
}` : /* wgsl */ `
/// Picture handle: 0 = none, else 1 + layer + 4096 x array (+ ${arrays} arrays: read as sRGB colour). uv: one repeat = 1, first row at v = 0; width of the look-up in the same units
fn leaf(h: u32, uv: vec2f, width: f32) -> vec4f {
  let l = (h - 1u) & 4095u; let a = (h - 1u) >> 12u; let c = a % ${arrays}u; let lod = log2(max(width * S.tex_size[c >> 2u][c & 3u], 1.0));
  ${span(arrays * 2, i => `${i < arrays * 2 - 1 ? `if (a == ${i}u) ` : ''}{ return textureSampleLevel(${i < arrays ? 'data' : 'color'}${i % arrays}, tex_smp, uv, l, lod); }`, ' else ')}
}
fn tex_a(h: u32, uv: vec2f, width: f32) -> vec4f { return leaf(h, uv, width); } // colour, normal, occlusion / roughness / height of a tiling set
fn tex_n(h: u32, uv: vec2f, width: f32) -> vec4f { return leaf(h, uv, width); }
fn tex_r(h: u32, uv: vec2f, width: f32) -> vec4f { return leaf(h, uv, width); }`}
` : ''}
// ---------------------------------------------------------------- materials
struct Row { color: vec3f, rough: f32, avg: vec3f, rough_tex: f32, emit: vec3f, beam: f32, metal: f32, spec: f32, normal: f32, coat: f32, coat_rough: f32, sheen: f32, trans: f32, alpha_test: f32, tile: f32, macro_color: f32, macro_rough: f32, puddle: f32, flags: u32, channel: u32, glass: u32, albedo: u32, normals: u32, arh: u32, mean_lum: f32, mean_rough: f32 }
const TWO_SIDED = 1u; const FOLIAGE = 2u; const TRIPLANAR = 4u; const STOCHASTIC = 8u; const WET = 16u; const CAR_PAINT = 32u; const GRAIN = 64u;
fn row(mat: u32) -> Row {
  let i = S.at_rows + 8u * mat; let a = tf(i); let b = tf(i + 1u); let c = tf(i + 2u); let d = tf(i + 3u); let e = tf(i + 4u); let f = tf(i + 5u); let g = table[i + 6u]; let h = table[i + 7u];
  return Row(a.xyz, a.w, b.xyz, b.w, c.xyz, c.w, d.x, d.y, d.z, d.w, e.x, e.y, e.z, e.w, f.x, f.y, f.z, f.w, g.x & 0xffffu, g.x >> 16u, g.y, g.z, g.w, h.x, bitcast<f32>(h.y), bitcast<f32>(h.z));
}
/// dimmed radiance of a lamp, kilonits
fn emission(m: Row, office: u32, front: bool) -> vec3f {
  if (!(front || (m.flags & TWO_SIDED) != 0u) || all(m.emit <= vec3f(0.0))) { return vec3f(0.0); }
  var k = vec3f(S.lamps[(m.channel & 7u) >> 2u][m.channel & 3u]);
  if (m.channel == 0u && office < S.offices) { k *= tf(S.at_dim + office).rgb; }
  if (m.channel == 6u && S.at_app != 0u) { k *= mix(vec3f(1.32, 0.93, 0.6), vec3f(1.0), clamp(k.x * 1.34 - 0.34, 0.0, 1.0)); } // dimmed monitors are warmer
  return m.emit * k;
}
/// radiance of a lamp that gathers its light around its normal, compared with an even one of the same flux. Negative: lamps as the real-time renderer draws them (rt-gpu/src/tables.rs, shine)
fn beam_gain(beam: f32, c: f32) -> f32 {
  if (beam == 1.0) { return 1.0; } if (beam > 0.0) { return 0.5 * (beam + 1.0) * pow(max(c, 1e-6), beam - 1.0); }
  let m = max(c, 0.02); let opal = 0.51 + 0.85 * m * sqrt(m); if (beam == -1.0) { return opal; } return 0.47 * (1.0 - beam) * pow(m, -beam - 1.0) + 0.06 * opal;
}
/// pane of a triangle of glass, 0 = none
fn find_pane(r: u32) -> u32 { return records[2u * r].w; }
`;
