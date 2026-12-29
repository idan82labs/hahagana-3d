// Bindings and readers of the scene. Layout of the buffers: engine/crates/rt-gpu/src/{geometry,tables}.rs; numbers of the page: src/gpu/scene.js
export const scene = ({ arrays = 6 } = {}) => /* wgsl */ `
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
  slots: u32, extra: u32, tiles: u32, spp: u32, // paths in flight, room for further shadow rays, 8 x 8 pixel tiles per row, samples per pixel to stop at
  at_lobes: u32, at_rows: u32, at_glass: u32, at_insts: u32,
  at_entries: u32, at_panes: u32, at_mirrors: u32, at_dim: u32,
  at_lnodes: u32, at_lights: u32, at_lslots: u32, at_env: u32,
  root: u32, mirrors: u32, lights: u32, offices: u32,
  tex_size: array<vec4f, 2>, // edge of the pictures in each array
  wet: f32, sky_on: u32, tries: u32, gain: f32, // rain, is there a sky, lamps tried at the first surface, power of two that brings the light near 1
  cell_mid: vec3f, cell_size: f32, // memory of light (cache.wgsl.js): centre, edge of the smallest patches
  at_cells: u32, cell_mask: u32, locks: u32, learn: u32, // where it begins, number of patches - 1 (0 = none), locks, how many of 256 new paths learn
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
@group(0) @binding(2) var<storage, read> tris: array<vec4u>;
@group(0) @binding(3) var<storage, read> prims: array<vec4u>;
@group(0) @binding(4) var<storage, read> table: array<vec4u>;
@group(0) @binding(5) var sky_map: texture_2d<f32>;
@group(0) @binding(6) var sky_smp: sampler;
@group(0) @binding(7) var tex_smp: sampler;
@group(0) @binding(8) var noise_map: texture_2d_array<f32>; // layers: large stains, grain finer than a texel, waves of polished surfaces
${Array.from({ length: arrays }, (_, i) => `@group(0) @binding(${9 + i}) var data${i}: texture_2d_array<f32>;\n@group(0) @binding(${9 + arrays + i}) var color${i}: texture_2d_array<f32>;`).join('\n')}

fn tf(i: u32) -> vec4f { return bitcast<vec4f>(table[i]); }
fn table_float(at: u32, i: u32) -> f32 { return bitcast<f32>(table[at + (i >> 2u)][i & 3u]); }

/// Picture handle: 0 = none, else 1 + layer + 4096 x array (+ ${arrays} arrays: read as sRGB colour). uv: one repeat = 1, first row at v = 0; width of the look-up in the same units
fn tex(h: u32, uv: vec2f, width: f32) -> vec4f {
  let l = (h - 1u) & 4095u; let a = (h - 1u) >> 12u; let c = a % ${arrays}u; let lod = log2(max(width * S.tex_size[c >> 2u][c & 3u], 1.0));
  switch a { ${Array.from({ length: arrays * 2 }, (_, i) => `${i < arrays * 2 - 1 ? `case ${i}u` : 'default'}: { return textureSampleLevel(${i < arrays ? 'data' : 'color'}${i % arrays}, tex_smp, uv, l, lod); }`).join(' ')} }
}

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
fn find_pane(prim: u32) -> u32 { let a = prims[prim * 4u + 2u].zw; let b = prims[prim * 4u + 3u].x; return (a.x >> 24u) | ((a.y >> 24u) << 8u) | ((b >> 24u) << 16u); }
`;
