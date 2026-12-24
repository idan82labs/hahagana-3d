// Memory of light: what small patches of all surfaces receive (irradiance / pi), learned by paths of their own while the picture is being traced and kept when the camera moves.
// A path of the picture ends at its second surface if the light there is known: less noise, a third of the rays, and still every bounce, because the patches learn from each other.
// Patches: cubes of S.cell_size near S.cell_mid, twice as large with every doubling of the distance, one for each of six directions a surface can look at. Hash table without deletion, behind the locks of `ctl`.
export const CELL = 8, SHARE = 256; // words per patch; full scale of S.learn
/** needs ctl */
export const cache = /* wgsl */ `
// a patch: key, sums of r, g, b since the last settling in units of S.unit, number of visits since then, value (three half floats in units of 1024 S.unit, then the visits it stands for), all visits so far
const CELL = ${CELL}u; const CELL_NEAR = 4.0; const CELL_SCALE = 1024.0; const CELL_TOP = 1e6; // brightest sample
fn cell_edge(p: vec3f) -> f32 { return S.cell_size * exp2(floor(log2(max(distance(p, S.cell_mid) / CELL_NEAR, 1.0)))); }
/// where the search begins, key (never 0)
fn cell_key(p: vec3f, n: vec3f, edge: f32) -> vec2u {
  let q = bitcast<vec3u>(vec3i(floor(p / edge))); let a = abs(n); var side = select(4u, 5u, n.z < 0.0);
  if (a.x >= a.y && a.x >= a.z) { side = select(0u, 1u, n.x < 0.0); } else if (a.y >= a.z) { side = select(2u, 3u, n.y < 0.0); }
  let k = side | (bitcast<u32>(edge) << 3u); return vec2u(hash2(hash2(q.x, q.y), hash2(q.z, k)), max(hash2(hash2(q.z, q.x), hash2(k, q.y)), 1u));
}
fn cell_at(k: vec2u, i: u32) -> u32 { return S.at_cells + ((k.x & S.cell_mask & 0xfffffff8u) + ((k.y + i) & 7u)) * CELL; }
fn cell_find(p: vec3f, n: vec3f, edge: f32) -> u32 {
  let k = cell_key(p, n, edge);
  for (var i = 0u; i < 8u; i++) { let at = cell_at(k, i); let f = atomicLoad(&ctl.lock[at]); if (f == k.y) { return at; } if (f == 0u) { break; } }
  return NONE;
}
fn cell_claim(p: vec3f, n: vec3f, edge: f32) -> u32 {
  let k = cell_key(p, n, edge);
  for (var i = 0u; i < 8u; i++) {
    let at = cell_at(k, i); var f = atomicLoad(&ctl.lock[at]);
    for (var j = 0u; j < 4u && f == 0u; j++) { let r = atomicCompareExchangeWeak(&ctl.lock[at], 0u, k.y); if (r.exchanged) { return at; } f = r.old_value; }
    if (f == k.y) { return at; }
  }
  return NONE; // eight others here: this patch stays unknown
}
/// light received there and the number of visits behind it
fn recall(p: vec3f, n: vec3f, edge: f32) -> vec4f {
  let at = cell_find(p, n, edge); if (at == NONE) { return vec4f(0.0); }
  let v = half4(vec2u(atomicLoad(&ctl.lock[at + 5u]), atomicLoad(&ctl.lock[at + 6u]))); return vec4f(v.xyz * (CELL_SCALE * S.unit), v.w);
}
fn learn(at: u32, c: vec3f) {
  if (at == NONE) { return; }
  let r = hash2(at, rnd_seed ^ rnd_dim); let q = vec3u(clamp(c / S.unit, vec3f(0.0), vec3f(CELL_TOP)) + vec3f(vec3u(r, r >> 10u, r >> 20u) & vec3u(1023u)) / 1024.0); // rounded up or down by chance
  if (q.x > 0u) { atomicAdd(&ctl.lock[at + 1u], q.x); } if (q.y > 0u) { atomicAdd(&ctl.lock[at + 2u], q.y); } if (q.z > 0u) { atomicAdd(&ctl.lock[at + 3u], q.z); }
}
`;
/** adds what has been learned to the values, now and then */
export const settle = /* wgsl */ `
@compute @workgroup_size(64) fn settle(@builtin(global_invocation_id) id: vec3u) {
  if (id.x > S.cell_mask) { return; }
  let at = S.at_cells + id.x * CELL; if (atomicLoad(&ctl.lock[at]) == 0u) { return; }
  let s = vec3f(vec3u(atomicExchange(&ctl.lock[at + 1u], 0u), atomicExchange(&ctl.lock[at + 2u], 0u), atomicExchange(&ctl.lock[at + 3u], 0u))) / CELL_SCALE; let n = f32(atomicExchange(&ctl.lock[at + 4u], 0u));
  if (n == 0.0 && all(s == vec3f(0.0))) { return; }
  let all_ = f32(atomicAdd(&ctl.lock[at + 7u], u32(n)));
  let old = half4(vec2u(atomicLoad(&ctl.lock[at + 5u]), atomicLoad(&ctl.lock[at + 6u]))); let w = min(old.w, min(S.keep, 0.5 * all_)); // the first visits did not know much about the light of the others: only the later half counts
  let v = rounded4(vec4f((old.xyz * w + s) / max(w + n, 1.0), 0.0), hash2(at, atomicLoad(&ctl.pass_))); atomicStore(&ctl.lock[at + 5u], v.x); atomicStore(&ctl.lock[at + 6u], (v.y & 0xffffu) | (pack2x16float(vec2f(0.0, min(w + n, 2048.0))) & 0xffff0000u));
}
`;
