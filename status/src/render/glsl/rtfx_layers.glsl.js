// The layer of a surface that mirrors: written by the prepass, read by the ray passes (rtfx.js), and how the traced light enters the shading of the uber shader.
export const RTFX_LAYERS = /* glsl */`
#ifndef RTFX_LAYERS
#define RTFX_LAYERS
// uSceneGloss is RGBA16F, whole numbers up to 2048 are exact in it:
//   xy  world normal of the mirroring layer, octahedral with y as pole: level floors and walls along the axes are exact
//   z   roughness of the base (6 bits, steps of .01) and of the coat (6 bits), minus 2048. Brushed metal has no coat: there it is the angle of the brushing
//   w   reflectance (6 bits, 0 = nothing to trace), 1 bit: inside the building, share of the base in the reflectance (4 bits, 15 = brushed metal, 14 = a thing that moves: both layers alike)
// Pixels that mirror nothing: w = 0 and z = 0 (sky, leaves, far view, floors that are not in the hierarchy), 1 (outside) or 2 (inside of the floor the camera is on), + 4 for things that move; xy is the plain normal then
struct Gloss { vec3 n; float base, coat, share, f, angle; bool brushed, inside, moves; };
vec2 glOct(vec3 n) { n /= abs(n.x) + abs(n.y) + abs(n.z); vec2 p = n.xz; return n.y >= 0. ? p : (1. - abs(p.yx)) * vec2(p.x >= 0. ? 1. : -1., p.y >= 0. ? 1. : -1.); }
vec3 glDir(vec2 e) { vec3 v = vec3(e.x, 1. - abs(e.x) - abs(e.y), e.y); float t = max(-v.y, 0.); v.x += v.x >= 0. ? -t : t; v.z += v.z >= 0. ? -t : t; return normalize(v); }
/** any two directions across n; the same for the prepass (angle of the brushing) and for the rays */
void glBasis(vec3 n, out vec3 a, out vec3 b) { float s = n.y >= 0. ? 1. : -1., k = -1. / (s + n.y), q = n.z * n.x * k; a = vec3(s * q, -s * n.z, 1. + s * n.z * n.z * k); b = vec3(s + n.x * n.x * k, -n.x, q); }
/** share of the traced picture at this roughness, the rest stays analytic */
float glValid(float r) { return 1. - smoothstep(.4, .55, r); }
float gl6(float r) { return floor(clamp(r, 0., .63) * 100. + .5); }
/** n, rough, f = normal, roughness and reflectance of the base (b) and the coat (c, rough 1 = none); T = direction of the brushing, aniso > .3 = brushed */
vec4 glPack(vec3 nb, vec3 nc, float rb, float rc, float fb, float fc, vec3 T, float aniso, bool inside, bool moves) {
  fb *= glValid(rb); fc *= glValid(rc); float f = fb + fc; if (f < .006) return vec4(0.); float s = fb / f, lo = gl6(rc), sh = moves ? 14. : floor(s * 13. + .5);
  if (aniso > .3 && fc <= 0. && !moves) { vec3 a, b; glBasis(nb, a, b); lo = mod(floor(atan(dot(T, b), dot(T, a)) / 3.14159265 * 64. + 64.5), 64.); sh = 15.; }
  return vec4(glOct(s > .5 ? nb : nc), gl6(rb) * 64. + lo - 2048., clamp(floor(sqrt(f) * 63. + .5), 1., 63.) * 32. + (inside ? 16. : 0.) + sh);
}
vec4 glPlain(vec3 n, bool inside, bool moves) { return vec4(glOct(n), (inside ? 2. : 1.) + (moves ? 4. : 0.), 0.); }
/** cars that drive and the like: nothing that is averaged over time may trust them */
bool glMoves(vec4 g) { return g.w > 0. ? (int(g.w + .5) & 15) == 14 : g.z > 3.5; }
Gloss glRead(vec4 g) {
  float z = g.z + 2048., b = floor(z / 64.), c = z - b * 64., f = floor(g.w / 32.), s = g.w - f * 32.; bool in_ = s > 15.5; if (in_) s -= 16.; bool br = s > 14.5, mv = !br && s > 13.5;
  return Gloss(glDir(g.xy), b * .01, br ? 1. : c * .01, br ? 1. : mv ? .5 : s / 13., f * f / 3969., br ? c * (3.14159265 / 64.) : 0., br, in_, mv);
}
/** one roughness for both layers: guides the filters */
float glRough(Gloss g) { return mix(g.coat, g.base, g.share); }
#endif
`;
