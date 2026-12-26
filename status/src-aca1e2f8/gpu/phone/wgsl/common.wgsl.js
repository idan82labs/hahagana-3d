// Path tracer in WGSL, a port of engine/crates/rt-core: same formulas, same numbers, same order of random numbers, so that both can be compared path by path.
// This part: constants, small mathematics, random numbers.
export const common = /* wgsl */ `
const PI = 3.14159265358979;
const TAU = 6.28318530717959;
const INV_PI = 0.31830988618379;
const ONE_MINUS_EPS = 0.99999994;
const NONE = 0xffffffffu;
const FAR = 1e30;

fn sq(x: f32) -> f32 { return x * x; }
fn max3(v: vec3f) -> f32 { return max(v.x, max(v.y, v.z)); }
fn lum(c: vec3f) -> f32 { return dot(c, vec3f(0.2126, 0.7152, 0.0722)); }
fn sgn(x: f32) -> f32 { return select(-1.0, 1.0, x >= 0.0); }
fn mirror(wo: vec3f, n: vec3f) -> vec3f { return n * (2.0 * dot(wo, n)) - wo; }
fn unit(v: vec3f, or: vec3f) -> vec3f { let l = dot(v, v); return select(or, v * inverseSqrt(max(l, 1e-37)), l > 1e-37); }

/// orthonormal basis (Duff et al. 2017)
struct Frame { t: vec3f, b: vec3f, n: vec3f }
fn frame(n: vec3f) -> Frame {
  let s = sgn(n.z); let a = -1.0 / (s + n.z); let b = n.x * n.y * a;
  return Frame(vec3f(1.0 + s * n.x * n.x * a, s * b, -s * n.x), vec3f(b, s + n.y * n.y * a, -n.y), n);
}
fn to_local(f: Frame, v: vec3f) -> vec3f { return vec3f(dot(v, f.t), dot(v, f.b), dot(v, f.n)); }
fn to_world(f: Frame, v: vec3f) -> vec3f { return f.t * v.x + f.b * v.y + f.n * v.z; }

fn oct_unfold(v: vec2f) -> vec3f { let z = 1.0 - abs(v.x) - abs(v.y); let t = max(-z, 0.0); return normalize(vec3f(v.x - t * sgn(v.x), v.y - t * sgn(v.y), z)); }
fn oct_decode(e: u32) -> vec3f { return oct_unfold(unpack2x16snorm(e)); }
fn oct_encode(n: vec3f) -> u32 {
  let v = n.xy / (abs(n.x) + abs(n.y) + abs(n.z));
  return pack2x16snorm(select((1.0 - abs(v.yx)) * vec2f(sgn(v.x), sgn(v.y)), v, n.z >= 0.0));
}
fn pack10(v: vec3f) -> u32 { let q = vec3u(round(clamp(v, vec3f(0.0), vec3f(1.0)) * 1023.0)); return q.x | (q.y << 10u) | (q.z << 20u); }
fn unpack10(e: u32) -> vec3f { return vec3f(f32(e & 1023u), f32((e >> 10u) & 1023u), f32((e >> 20u) & 1023u)) / 1023.0; }
fn pack9(v: vec3f) -> u32 { let q = vec3u(round(clamp(v, vec3f(0.0), vec3f(1.0)) * 511.0)); return q.x | (q.y << 9u) | (q.z << 18u); }
fn unpack9(e: u32) -> vec3f { return vec3f(f32(e & 511u), f32((e >> 9u) & 511u), f32((e >> 18u) & 511u)) / 511.0; }

fn half4(e: vec2u) -> vec4f { return vec4f(unpack2x16float(e.x), unpack2x16float(e.y)); }
fn to_half4(v: vec4f) -> vec2u { return vec2u(pack2x16float(v.xy), pack2x16float(v.zw)); }
/// three positive numbers with a common exponent
fn pack9e5(v: vec3f) -> u32 {
  let c = clamp(v, vec3f(0.0), vec3f(65408.0)); let m = max(max3(c), 1.53e-5); var e = i32(bitcast<u32>(m) >> 23u) - 111; if (m * scale2(24 - e) >= 511.5) { e++; }
  let q = vec3u(round(c * scale2(24 - e))); return q.x | (q.y << 9u) | (q.z << 18u) | (u32(e) << 27u);
}
fn unpack9e5(e: u32) -> vec3f { return vec3f(f32(e & 511u), f32((e >> 9u) & 511u), f32((e >> 18u) & 511u)) * scale2(i32(e >> 27u) - 24); }
fn scale2(e: i32) -> f32 { return bitcast<f32>(u32(e + 127) << 23u); }

/// (sin, cos) of TAU * u: the built-in functions may be off by 5e-4
fn sincos_tau(u: f32) -> vec2f {
  let x = u * 4.0; let q = floor(x + 0.5); let r = (x - q) * (TAU / 4.0); let r2 = r * r;
  let s = r * (1.0 + r2 * (-1.6666667e-1 + r2 * (8.333329e-3 + r2 * (-1.9839203e-4 + r2 * 2.7173494e-6))));
  let c = 1.0 + r2 * (-0.5 + r2 * (4.1666667e-2 + r2 * (-1.388888e-3 + r2 * (2.4798929e-5 - r2 * 2.7173416e-7))));
  let k = u32(i32(q)); let v = select(vec2f(s, c), vec2f(c, -s), (k & 1u) != 0u); return select(v, -v, (k & 2u) != 0u); // without a switch: that costs twenty times as much in Safari
}
fn fast_atan2(y: f32, x: f32) -> f32 {
  let ax = abs(x); let ay = abs(y); let mx = max(ax, ay);
  if (mx == 0.0) { return 0.0; }
  let a = min(ax, ay) / mx; let s = a * a;
  var r = 2.458071e-3;
  r = r * s - 1.4407275e-2; r = r * s + 3.9792006e-2; r = r * s - 7.23591e-2; r = r * s + 1.0499539e-1; r = r * s - 1.4161423e-1; r = r * s + 1.9985941e-1; r = r * s - 3.33326e-1; r = r * s + 9.999999e-1;
  r *= a;
  if (ay > ax) { r = PI / 2.0 - r; }
  if (x < 0.0) { r = PI - r; }
  return select(-r, r, y >= 0.0);
}
fn to_disc(u: vec2f) -> vec2f {
  let a = 2.0 * u.x - 1.0; let b = 2.0 * u.y - 1.0;
  if (a == 0.0 && b == 0.0) { return vec2f(0.0); }
  var r: f32; var phi: f32;
  if (abs(a) > abs(b)) { r = a; phi = 0.125 * (b / a); } else { r = b; phi = 0.25 - 0.125 * (a / b); }
  let sc = sincos_tau(select(phi, phi + 1.0, phi < 0.0));
  return vec2f(r * sc.y, r * sc.x);
}
fn cosine_hemisphere(u: vec2f) -> vec3f { let d = to_disc(u); return vec3f(d, sqrt(max(1.0 - dot(d, d), 0.0))); }
/// power heuristic
fn mis(a: f32, b: f32) -> f32 { let r = b / a; return 1.0 / (1.0 + r * r); }
fn hash22(v: vec2f) -> vec2f {
  var q = bitcast<vec2u>(v) * 1664525u + 1013904223u;
  q.x += q.y * 1664525u; q.y += q.x * 1664525u; q ^= q >> vec2u(16u); q.x += q.y * 1664525u; q.y += q.x * 1664525u; q ^= q >> vec2u(16u);
  return vec2f(q) * 2.3283064e-10;
}

// ---------------------------------------------------------------- Owen-scrambled Sobol' points, blue over the picture (rt-core/src/sampler.rs)
var<private> rnd_index: u32;
var<private> rnd_seed: u32;
var<private> rnd_dim: u32;
fn hash(a: u32) -> u32 { var x = (a ^ (a >> 16u)) * 0x21f0aaadu; x = (x ^ (x >> 15u)) * 0xd35a2d97u; return x ^ (x >> 15u); }
fn hash2(a: u32, b: u32) -> u32 { let h = hash(b); return hash(a ^ (((h << 13u) | (h >> 19u)) + 0x9E3779B9u)); }
fn owen(a: u32, seed: u32) -> u32 {
  var x = a ^ (a * 0x3d20adeau); x += seed; x *= (seed >> 16u) | 1u; x ^= x * 0x05526c56u; return x ^ (x * 0x53a22864u);
}
fn pascal(a: u32) -> u32 {
  var i = a ^ ((a >> 1u) & 0x55555555u); i ^= (i >> 2u) & 0x33333333u; i ^= (i >> 4u) & 0x0f0f0f0fu; i ^= (i >> 8u) & 0x00ff00ffu; return i ^ (i >> 16u);
}
fn to_unit(x: u32) -> f32 { return min(f32(x) * 2.3283064365386963e-10, ONE_MINUS_EPS); }
fn spread_bits(a: u32) -> u32 {
  var x = a & 0xffffu; x = (x | (x << 8u)) & 0x00ff00ffu; x = (x | (x << 4u)) & 0x0f0f0f0fu; x = (x | (x << 2u)) & 0x33333333u; return (x | (x << 1u)) & 0x55555555u;
}
fn rnd_pixel(p: vec2u, s: u32, log2_spp: u32, seed: u32, dim: u32) {
  let l = min(log2_spp, 16u); let k = (32u - l) / 2u; let m = (1u << k) - 1u;
  rnd_index = ((spread_bits(p.x & m) | (spread_bits(p.y & m) << 1u)) << l) | (s & ((1u << l) - 1u));
  rnd_seed = hash2(hash2(seed, (p.x >> k) | ((p.y >> k) << 16u)), s >> l); rnd_dim = dim;
}
fn next_2d() -> vec2f {
  let h = hash2(rnd_seed, rnd_dim); rnd_dim += 1u;
  let i = reverseBits(owen(reverseBits(rnd_index), h));
  return vec2f(to_unit(reverseBits(owen(i, (h * 0x9E3779B9u) ^ 0x51ab5a3du))), to_unit(reverseBits(owen(pascal(i), (h * 0xC2B2AE35u) ^ 0x7f4a7c15u))));
}
fn next_1d() -> f32 {
  let h = hash2(rnd_seed, rnd_dim); rnd_dim += 1u;
  return to_unit(reverseBits(owen(reverseBits(owen(reverseBits(rnd_index), h)), (h * 0x9E3779B9u) ^ 0x51ab5a3du)));
}
`;
