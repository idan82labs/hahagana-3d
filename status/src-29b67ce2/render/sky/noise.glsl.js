// Tileable noise for the clouds, rendered into textures once at start-up.
//   uN3  RGBA8 volume : r Perlin-Worley billows, g Worley fbm (medium), b Worley fbm (fine), a Perlin fbm
//   uWx  RGBA8 map    : r altocumulus cells, g stretched stratiform streaks, b cirrus fibres (advected along a swirling flow), a large patches
const LIB = /* glsl */`
uvec3 pcg(uvec3 v) { v = v * 1664525u + 1013904223u; v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y; v ^= v >> 16u; v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y; return v; }
vec3 rnd(ivec3 c, ivec3 n, uint seed) { c -= n * (c / n); c += n * ivec3(lessThan(c, ivec3(0))); return vec3(pcg(uvec3(c) + seed * 7919u) >> 8u) * (1. / 16777216.); }
float perlin(vec3 x, ivec3 n, uint s) { // gradient noise, period n, about [-1, 1]
  ivec3 i = ivec3(floor(x)); vec3 f = x - vec3(i), u = f * f * f * (f * (f * 6. - 15.) + 10.); float r[8];
  for (int k = 0; k < 8; k++) { ivec3 o = ivec3(k & 1, (k >> 1) & 1, k >> 2); vec3 g = rnd(i + o, n, s) * 2. - 1.; g /= max(length(g), .25); r[k] = dot(g, f - vec3(o)); }
  vec4 a = mix(vec4(r[0], r[1], r[2], r[3]), vec4(r[4], r[5], r[6], r[7]), u.z); vec2 b = mix(a.xy, a.zw, u.y); return mix(b.x, b.y, u.x) * 1.45;
}
float worley(vec3 x, ivec3 n, uint s) { // 1 at the feature points, 0 far away
  ivec3 i = ivec3(floor(x)); vec3 f = x - vec3(i); float d = 1.; for (int z = -1; z <= 1; z++) for (int y = -1; y <= 1; y++) for (int w = -1; w <= 1; w++) { ivec3 o = ivec3(w, y, z); vec3 q = vec3(o) + rnd(i + o, n, s) - f; d = min(d, dot(q, q)); } return 1. - sqrt(d);
}
float fbmP(vec3 p, ivec3 n, int oct, uint s) { float a = .5, v = 0., w = 0.; for (int i = 0; i < oct; i++) { v += a * perlin(p * vec3(n), n, s + uint(i)); w += a; a *= .5; n *= 2; } return v / w; }
float fbmW(vec3 p, ivec3 n, uint s) { return worley(p * vec3(n), n, s) * .625 + worley(p * vec3(n * 2), n * 2, s + 1u) * .25 + worley(p * vec3(n * 4), n * 4, s + 2u) * .125; }
float remap(float x, float a, float b, float c, float d) { return c + (x - a) * (d - c) / (b - a); }
`;
export const NOISE3_FS = /* glsl */`${LIB} layout(location=0) out vec4 o; in vec2 vUv; uniform float uZ;
void main() {
  vec3 p = vec3(vUv, uZ); float w[4]; ivec3 n = ivec3(4); for (int i = 0; i < 4; i++) { w[i] = worley(p * vec3(n), n, 21u + uint(i)); n *= 2; }
  float pf = fbmP(p, ivec3(4), 4, 1u) * .5 + .5, w0 = w[0] * .625 + w[1] * .25 + w[2] * .125, w1 = w[1] * .625 + w[2] * .25 + w[3] * .125, w2 = w[2] * .68 + w[3] * .32;
  o = vec4(clamp(remap(clamp(pf * 1.15 - .05, 0., 1.), 0., 1., w0 * .55, 1.), 0., 1.), w1, w2, pf);
}`;
// 2D map, pass 1: r cells, g streaks, b cirrus seed, a large areas (half float target)
export const MAP_A_FS = /* glsl */`${LIB} layout(location=0) out vec4 o; in vec2 vUv;
void main() {
  vec3 p = vec3(vUv, .37); vec3 w = vec3(fbmP(p, ivec3(5), 3, 61u), fbmP(p + .31, ivec3(5), 3, 71u), 0.);
  // cells: two sizes of Worley, warped so that no lattice shows
  vec3 q = p + w * .022; float c1 = worley(q * vec3(44., 60., 1.), ivec3(44, 60, 1), 81u), c2 = worley(q * vec3(96., 122., 1.) + .5, ivec3(96, 122, 1), 91u), n = fbmP(p + w * .01, ivec3(40), 3, 101u);
  // streaks: noise stretched along x
  vec3 s = p + w * vec3(.05, .035, 0.); float r1 = fbmP(s, ivec3(4, 22, 1), 4, 111u), r2 = fbmP(s + .17, ivec3(9, 60, 1), 3, 121u);
  float seed = .5 + .5 * fbmP(p, ivec3(70, 70, 1), 3, 131u) + .55 * fbmP(p, ivec3(24, 24, 1), 2, 141u);
  o = vec4(c1 * .62 + c2 * .26 + n * .16 + .06, .5 + r1 * .62 + r2 * .26, seed, .5 + .75 * fbmP(p + w * .06, ivec3(3), 4, 151u));
}`;
// flow field of the ice crystals: a general drift plus swirls (small half float map)
export const FLOW_FS = /* glsl */`${LIB} layout(location=0) out vec4 o; in vec2 vUv; float s(vec2 p) { return fbmP(vec3(p, .71), ivec3(3, 3, 1), 3, 161u); }
void main() { float e = .004; o = vec4(normalize(vec2(1., .15) + 9. * vec2(s(vUv + vec2(0., e)) - s(vUv - vec2(0., e)), s(vUv - vec2(e, 0.)) - s(vUv + vec2(e, 0.)))), 0., 1.); }`;
// smear b along the flow; run with uStep doubling each time (a line integral of 2^n samples in n passes), upstream weighted for hooked tails
export const SMEAR_FS = /* glsl */`layout(location=0) out vec4 o; in vec2 vUv; uniform sampler2D uSrc, uFlow; uniform float uStep, uLast;
void main() {
  vec4 c = textureLod(uSrc, vUv, 0.); vec2 a = textureLod(uFlow, vUv, 0.).xy, b = textureLod(uFlow, vUv + a * uStep * .5, 0.).xy; c.b = .5 * c.b + .36 * textureLod(uSrc, vUv + b * uStep, 0.).b + .14 * textureLod(uSrc, vUv - a * uStep * .5, 0.).b;
  if (uLast > .5) c.b = (c.b - .5) * 3.6 + .5; o = c;
}`;
