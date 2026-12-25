// From the film to the picture. The noise of few samples is smoothed in the light alone: what arrives over the diffuse lobe and over rough reflections, each divided by its
// reflectance, so that textures stay as they are. Mirror-like reflections and lamps seen directly are never touched. Edge-avoiding wavelets guided by the variance
// (Dammertz 2010, Schied 2017): with growing sample count the variance falls and the filter fades out by itself.
// Works on tiles with a border, so that the memory stays small and every step is short.
export const REACH = 78; // pixels of border that five steps need
const head = /* wgsl */ `
struct Tile { origin: vec2i, size: vec2i, inner: vec2i, border: vec2i, stride: i32, edge: f32, least: f32, strength: f32 } // first pixel, size with border, size and place of what is written, distance of the taps, ..., samples from which nothing is smoothed (0 = always)
@group(0) @binding(0) var<uniform> S: Params;
@group(0) @binding(1) var<uniform> T: Tile;
fn direction(p: vec2i) -> vec3f { let q = (vec2f(p + T.origin) + 0.5) / vec2f(f32(S.width), f32(S.height)); return normalize(S.cam_z + S.cam_x * (2.0 * q.x - 1.0 + S.shift.x) + S.cam_y * (1.0 - 2.0 * q.y + S.shift.y)); }
`;
/** film -> light without textures, its standard deviation, guides */
export const resolve = head + /* wgsl */ `
@group(0) @binding(2) var<storage, read> film: array<vec4u>;
@group(0) @binding(3) var out_d: texture_storage_2d<rgba16float, write>;
@group(0) @binding(4) var out_s: texture_storage_2d<rgba16float, write>;
@group(0) @binding(5) var out_g: texture_storage_2d<rgba32uint, write>;
/// how far another pixel lies off the plane through this point; 0 = there is nothing
fn off_plane(q: vec2i, n: vec3f, here: vec3f) -> f32 {
  let c = clamp(q + T.origin, vec2i(0), vec2i(i32(S.width), i32(S.height)) - 1); let b = half4(film[u32(c.y) * S.width + u32(c.x) + 3u * S.width * S.height].zw); if (b.w < 0.02) { return 0.0; }
  return abs(dot(n, direction(c - T.origin) * (b.z / b.w) - here));
}
fn deviation(square: f32, l: f32, n: f32) -> f32 { return sqrt(max(square - l * l, select(0.0, 0.25 * l * l, n < 8.0)) / max(n - 1.0, 1.0)); }
@compute @workgroup_size(8, 8) fn resolve(@builtin(global_invocation_id) id: vec3u) {
  let p = vec2i(id.xy); if (any(p >= T.size)) { return; }
  let q = p + T.origin; let P = S.width * S.height; let i = u32(q.y) * S.width + u32(q.x); let n = max(bitcast<f32>(film[i].w), 1.0); let l = film[i + P]; let a = film[i + 2u * P]; let b = film[i + 3u * P];
  let d = half4(l.xy); let s = half4(l.zw); let a0 = half4(a.xy); let a1 = half4(a.zw); let b0 = half4(b.xy); let b1 = half4(b.zw);
  let ad = max(a0.xyz, vec3f(1e-3)); let as_ = max(vec3f(a0.w, a1.xy), vec3f(1e-3)); let w = max(b1.w, 1e-6);
  textureStore(out_d, p, min(vec4f(d.xyz / ad, deviation(d.w, lum(d.xyz), n) / lum(ad)), vec4f(6e4))); textureStore(out_s, p, min(vec4f(s.xyz / as_, deviation(s.w, lum(s.xyz), n) / lum(as_)), vec4f(6e4)));
  let m = vec3f(b0.w, b1.xy); let far = b1.w < 0.02 || all(m == vec3f(0.0));
  if (far) { textureStore(out_g, p, vec4u(oct_encode(vec3f(0.0, 1.0, 0.0)), 0u, 0u, pack2x16float(vec2f(0.0, n)))); return; }
  // pixels that see two surfaces at once (edges, thin things) belong to neither: they take light from both, each by its share
  let nn = normalize(m); let z = b1.z / w; let here = direction(p) * z; let near = max(z * S.cone * T.edge, 0.002); var span = 0.0;
  for (var k = 0; k < 4; k++) { let e = array<vec2i, 4>(vec2i(1, 0), vec2i(0, 1), vec2i(1, 1), vec2i(1, -1))[k]; let u = off_plane(p + e, nn, here); let v = off_plane(p - e, nn, here); if (min(u, v) > near) { span = max(span, u + v); } }
  let weights = vec2f(lum(ad), lum(as_)); // dark points say little about the light
  textureStore(out_g, p, vec4u(oct_encode(nn), bitcast<u32>(z), pack4x8unorm(vec4f(a1.w / w, length(m) / w, sqrt(weights))), pack2x16float(vec2f(min(span, 6e4), n))));
}
`;
/** one step of the wavelet: 5 x 5 taps, T.stride pixels apart */
export const smooth = head + /* wgsl */ `
@group(0) @binding(2) var guide: texture_2d<u32>;
@group(0) @binding(3) var in_d: texture_2d<f32>;
@group(0) @binding(4) var in_s: texture_2d<f32>;
@group(0) @binding(5) var out_d: texture_storage_2d<rgba16float, write>;
@group(0) @binding(6) var out_s: texture_storage_2d<rgba16float, write>;
/// Could the difference be chance? Flat for all that the deviations explain, and the same seen from both sides: a point that is bright because one path in a hundred found the sun shares its light with
/// the dark ones around it. (Weights that fall from the start, or that know the deviation of the centre alone, keep it out, and at two paths a room loses 40 % of its light.)
fn alike(a: f32, b: f32, sigma: f32) -> f32 { let x = (a - b) / (T.strength * sigma + 1e-3 * (a + b) + 1e-6); let y = x * x; return 1.0 / (1.0 + y * y); }
@compute @workgroup_size(8, 8) fn smooth_(@builtin(global_invocation_id) id: vec3u) {
  let p = vec2i(id.xy); if (any(p >= T.size)) { return; }
  let g = textureLoad(guide, p, 0); let d = textureLoad(in_d, p, 0); let s = textureLoad(in_s, p, 0); let z = bitcast<f32>(g.y); let info = unpack2x16float(g.w).yx; // samples, plane
  if (z <= 0.0 || (T.least > 0.0 && info.x >= T.least)) { textureStore(out_d, p, d); textureStore(out_s, p, s); return; }
  let n = oct_decode(g.x); let at = direction(p) * z; let look = unpack4x8unorm(g.z); let rough = look.x; let foot = z * S.cone * f32(T.stride); let near = max(foot * T.edge, 0.002);
  let bent = smoothstep(0.01, 0.08, 1.0 - look.y); let two = info.y > 0.0 || bent > 0.0; let span = info.y + near * (1.0 + 6.0 * bent); // two: a pixel on an edge
  var v = vec2f(0.0); var vw = 0.0; // variance of a neighbourhood: a pixel that got nothing by chance must not count as certain
  for (var j = -1; j <= 1; j++) { for (var i = -1; i <= 1; i++) {
    let q = clamp(p + vec2i(i, j), vec2i(0), T.size - 1); let w = f32((2 - abs(i)) * (2 - abs(j))); let e = vec2f(textureLoad(in_d, q, 0).a, textureLoad(in_s, q, 0).a); v += e * e * w; vw += w;
  } }
  v = max(sqrt(v / vw), vec2f(d.a, s.a)); let ld = lum(d.rgb); let ls = lum(s.rgb);
  let sharp_d = mix(64.0, 1.0, bent); let sharp_n = mix(mix(512.0, 64.0, smoothstep(0.15, 0.6, rough)), 1.0, bent); let reach = select(0.0, 1.0, f32(T.stride) <= 1.0 + 24.0 * smoothstep(0.12, 0.6, rough)); // reflections of smooth surfaces only from close by
  let own = max(look.zw * look.zw, vec2f(2e-3)); var wd = own.x; var ws = own.y; var sd = vec4f(d.rgb * wd, sq(d.a * wd)); var ss = vec4f(s.rgb * ws, sq(s.a * ws)); // light through reflectance, both added up: what a dark point is lit by counts as little as it is seen
  var r = hash2(u32(p.y + T.origin.y) * S.width + u32(p.x + T.origin.x), u32(T.stride)); let loose = u32(T.stride) - 1u; // taps are scattered within their cells: no lattice in the picture
  for (var j = -2; j <= 2; j++) { for (var i = -2; i <= 2; i++) {
    if (i == 0 && j == 0) { continue; }
    r = r * 1664525u + 1013904223u; let q = p + vec2i(i, j) * T.stride + vec2i(vec2u(r >> 24u, r >> 16u) & vec2u(loose)) - T.stride / 2; if (any(q < vec2i(0)) || any(q >= T.size)) { continue; }
    let gq = textureLoad(guide, q, 0); let zq = bitcast<f32>(gq.y); if (zq <= 0.0) { continue; }
    let c = max(dot(n, oct_decode(gq.x)), 0.0); let off = abs(dot(n, direction(q) * zq - at));
    let h = array<f32, 3>(1.0, 0.6666667, 0.1666667); let k = h[abs(i)] * h[abs(j)] * select(exp(-off / near), max(1.0 - off / span, 0.0), two);
    let dq = textureLoad(in_d, q, 0); let sq_ = textureLoad(in_s, q, 0); let lq = unpack4x8unorm(gq.z); let its = lq.zw * lq.zw;
    let a = k * its.x * pow(c, sharp_d) * alike(lum(dq.rgb), ld, max(v.x, dq.a)); let b = k * its.y * pow(c, sharp_n) * reach * alike(lum(sq_.rgb), ls, max(v.y, sq_.a)) * exp(-abs(lq.x - rough) * 8.0);
    sd += vec4f(dq.rgb * a, sq(dq.a * a)); wd += a; ss += vec4f(sq_.rgb * b, sq(sq_.a * b)); ws += b;
  } }
  textureStore(out_d, p, vec4f(sd.rgb, sqrt(sd.a)) / wd); textureStore(out_s, p, vec4f(ss.rgb, sqrt(ss.a)) / ws);
}
`;
/** what mirror-like layers show */
const layers = /* wgsl */ `
fn mirrored(i: u32) -> vec3f { let f = bitcast<vec4f>(film[i]); let l = film[i + S.width * S.height]; return max(f.xyz / max(f.w, 1.0) * S.gain - half4(l.xy).xyz - half4(l.zw).xyz, vec3f(0.0)); }
`;
/** points that found no neighbours to share with (relief, edges), and single bright points in what mirrors show, come down to what is around them. The share of the mirrored light that stays goes into out_d.a */
export const calm = head + layers + /* wgsl */ `
@group(0) @binding(2) var<storage, read> film: array<vec4u>;
@group(0) @binding(3) var in_d: texture_2d<f32>;
@group(0) @binding(4) var in_s: texture_2d<f32>;
@group(0) @binding(5) var out_d: texture_storage_2d<rgba16float, write>;
@group(0) @binding(6) var out_s: texture_storage_2d<rgba16float, write>;
/// mirrored light of a pixel, as it is and through its reflectance
fn both(i: u32) -> vec2f { let a = film[i + 2u * S.width * S.height]; let l = lum(mirrored(i)); return vec2f(l, l / max(lum(half4(a.xy).xyz) + lum(vec3f(half4(a.xy).w, half4(a.zw).xy)), 0.01)); }
/// brighter than all but one of its neighbours, and not because its surface is brighter (sun on a texture): with few samples that is chance, not an image. Lamps (LAMP in path.wgsl.js) and the far view stay
fn settled(q: vec2i, i: u32, n: f32) -> f32 {
  let P = S.width * S.height; let l = both(i); if (n >= 64.0 || l.x <= 0.0 || half4(film[i + 2u * P].zw).w > half4(film[i + 3u * P].zw).w) { return 1.0; } var m = vec2f(0.0); var b = vec2f(0.0);
  for (var k = 0; k < 9; k++) { if (k == 4) { continue; } let c = clamp(q + vec2i(k % 3, k / 3) - 1, vec2i(0), vec2i(i32(S.width), i32(S.height)) - 1); let v = both(u32(c.y) * S.width + u32(c.x)); b = max(b, min(v, m)); m = max(m, v); }
  let r = b / l; return mix(min(max(r.x, r.y), 1.0), 1.0, sq(n / 64.0));
}
fn calmed(t: texture_2d<f32>, p: vec2i, n: f32) -> vec3f {
  let v = textureLoad(t, p, 0).rgb; let l = lum(v); if (n >= 64.0 || l <= 0.0) { return v; } var a = 0.0; var b = 0.0;
  for (var k = 0; k < 9; k++) { if (k == 4) { continue; } let x = lum(textureLoad(t, clamp(p + vec2i(k % 3, k / 3) - 1, vec2i(0), T.size - 1), 0).rgb); if (x > a) { b = a; a = x; } else { b = max(b, x); } }
  return v * mix(min(b / l, 1.0), 1.0, sq(n / 64.0));
}
@compute @workgroup_size(8, 8) fn calm(@builtin(global_invocation_id) id: vec3u) {
  let p = vec2i(id.xy); if (any(p >= T.size)) { return; }
  let q = p + T.origin; let i = u32(q.y) * S.width + u32(q.x); let n = bitcast<f32>(film[i].w); var stay = 1.0; if (half4(film[i + 3u * S.width * S.height].zw).w > 0.5) { stay = settled(q, i, n); }
  textureStore(out_d, p, vec4f(calmed(in_d, p, n), stay)); textureStore(out_s, p, vec4f(calmed(in_s, p, n), 1.0));
}
`;
/** No light may be lost on the way. For blocks of BLOCK x BLOCK pixels (the same ones in all tiles): how much was measured, how much the smooth layers hold, and what was cut from the mirrored one */
export const BLOCK = 32, SUMS = 6;
const blocks = /* wgsl */ `
const BLOCK = ${BLOCK}; const SUMS = ${SUMS}u;
fn first_block() -> vec2i { return T.origin / BLOCK; }
fn block_count() -> vec2i { return (T.origin + T.size - 1) / BLOCK - first_block() + 1; }
fn white_d(a: vec4u) -> vec3f { return max(half4(a.xy).xyz, vec3f(1e-3)); }
fn white_s(a: vec4u) -> vec3f { return max(vec3f(half4(a.xy).w, half4(a.zw).xy), vec3f(1e-3)); }
`;
export const balance = head + layers + blocks + /* wgsl */ `
@group(0) @binding(2) var<storage, read> film: array<vec4u>;
@group(0) @binding(3) var in_d: texture_2d<f32>;
@group(0) @binding(4) var in_s: texture_2d<f32>;
@group(0) @binding(5) var<storage, read_write> sums: array<vec4f>;
@compute @workgroup_size(4, 4) fn balance(@builtin(global_invocation_id) id: vec3u) {
  let count = block_count(); let g = vec2i(id.xy); if (any(g >= count)) { return; }
  let P = S.width * S.height; let corner = (g + first_block()) * BLOCK - T.origin; let from_ = max(corner, vec2i(0)); let to = min(corner + BLOCK, T.size);
  var a: array<vec3f, 6>; for (var k = 0; k < 6; k++) { a[k] = vec3f(0.0); }
  for (var y = from_.y; y < to.y; y++) { for (var x = from_.x; x < to.x; x++) {
    let q = vec2i(x, y) + T.origin; let i = u32(q.y) * S.width + u32(q.x); if (half4(film[i + 3u * P].zw).w < 0.02) { continue; }
    let l = film[i + P]; let w = film[i + 2u * P]; let d = textureLoad(in_d, vec2i(x, y), 0); let s = textureLoad(in_s, vec2i(x, y), 0); let sp = white_s(w);
    a[0] += half4(l.xy).xyz; a[1] += white_d(w) * d.rgb; a[2] += half4(l.zw).xyz; a[3] += sp * s.rgb; if (d.a < 1.0) { a[4] += mirrored(i) * (1.0 - d.a); } a[5] += sp;
  } }
  let at = u32(g.y * count.x + g.x) * SUMS; for (var k = 0u; k < SUMS; k++) { sums[at + k] = vec4f(a[k], 0.0); }
}
`;
/** picture = everything as measured - noisy light + smooth light, written as bytes: 2 x 2 points for every pixel, which any page can read without loss, whatever way they take.
 * Upper two: light as three half floats; lower two: share of what lies behind everything (3 x 8 bits), distance (half float), share of the samples that hit something (8 bits) */
export const compose = head + layers + blocks + /* wgsl */ `
@group(0) @binding(2) var<storage, read> film: array<vec4u>;
@group(0) @binding(3) var in_d: texture_2d<f32>;
@group(0) @binding(4) var in_s: texture_2d<f32>;
@group(0) @binding(5) var<storage, read> sums: array<vec4f>;
@vertex fn corner(@builtin(vertex_index) i: u32) -> @builtin(position) vec4f { return vec4f(f32(i & 1u) * 4.0 - 1.0, f32(i >> 1u) * 4.0 - 1.0, 0.0, 1.0); }
fn bytes(a: u32, b: u32, c: u32) -> vec4f { return vec4f(vec3f(vec3u(a, b, c) & vec3u(255u)) / 255.0, 1.0); }
/// what gives back the light that smoothing has lost: factors of the two smooth layers, light that belongs to the mirrored one. Smooth window of 4 x 4 blocks
fn give_back(p: vec2i) -> array<vec3f, 3> {
  let count = block_count(); let x = (vec2f(p + T.origin) + 0.5) / f32(BLOCK) - vec2f(first_block()) - 0.5; let c = vec2i(floor(x)); var a: array<vec3f, 6>; for (var k = 0; k < 6; k++) { a[k] = vec3f(0.0); }
  for (var j = -1; j < 3; j++) { for (var i = -1; i < 3; i++) {
    let g = c + vec2i(i, j); if (any(g < vec2i(0)) || any(g >= count)) { continue; }
    let e = max(1.0 - abs(vec2f(g) - x) * 0.5, vec2f(0.0)); let w = e.x * e.y; let at = u32(g.y * count.x + g.x) * SUMS; for (var k = 0u; k < SUMS; k++) { a[k] += w * sums[at + k].xyz; }
  } }
  let few = vec3f(1e-4); return array<vec3f, 3>(clamp((a[0] + few) / (a[1] + few), vec3f(0.5), vec3f(2.5)), clamp((a[2] + few) / (a[3] + few), vec3f(0.5), vec3f(2.5)), a[4] / max(a[5], vec3f(1.0)));
}
@fragment fn compose(@builtin(position) at: vec4f) -> @location(0) vec4f {
  let t = vec2i(at.xy); let p = vec2i(t.x / 2, t.y / 2); let part = vec2i(t.x & 1, t.y & 1); if (any(p >= T.inner)) { return vec4f(0.0, 0.0, 0.0, 1.0); }
  let q = p + T.border + T.origin; let P = S.width * S.height; let i = u32(q.y) * S.width + u32(q.x); let b = film[i + 3u * P]; let b1 = half4(b.zw);
  if (part.y == 0) {
    let f = bitcast<vec4f>(film[i]); var c = f.xyz / max(f.w, 1.0);
    if (b1.w >= 0.02) {
      let l = film[i + P]; let w = film[i + 2u * P]; let d = textureLoad(in_d, p + T.border, 0); let s = textureLoad(in_s, p + T.border, 0); let sp = white_s(w); let k = give_back(p + T.border);
      c += (white_d(w) * d.rgb * k[0] - half4(l.xy).xyz + sp * (s.rgb * k[1] + k[2]) - half4(l.zw).xyz - mirrored(i) * (1.0 - d.a)) / S.gain;
    }
    c = clamp(c, vec3f(0.0), vec3f(60000.0)); let h = pack2x16float(c.xy); let k = pack2x16float(vec2f(c.z, 0.0)); if (part.x == 0) { return bytes(h, h >> 8u, h >> 16u); } return bytes(h >> 24u, k, k >> 8u);
  }
  if (part.x == 0) { let r = f32(hash2(i, 0x2c1b3c6du) >> 8u) / 16777216.0; let e = vec3u(clamp(half4(b.xy).xyz, vec3f(0.0), vec3f(1.0)) * 255.0 + r); return bytes(min(e.x, 255u), min(e.y, 255u), min(e.z, 255u)); }
  let z = pack2x16float(vec2f(min(b1.z / max(b1.w, 1e-6), 60000.0), 0.0)); return bytes(z, z >> 8u, u32(round(clamp(half4(film[i + 2u * P].zw).z, 0.0, 1.0) * 255.0)));
}
`;
