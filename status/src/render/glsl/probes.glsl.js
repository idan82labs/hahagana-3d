// Phones: what stands in a room, seen from its pictures (render/probes.js): walls, columns, doors, furniture in the mirror images of polished floors, tables, metals and glass.
// The pictures were taken from one or a few places in every room (rt-bake probes). A mirrored ray starts somewhere else: it is followed to the walls of the room first, then twice to the plane on which, seen from the place of the
// picture, the thing in this direction lies ("distance impostors", Szirmay-Kalos and others 2005, with the box of the room instead of their sphere: walls stay straight). So everything stands where it belongs, also what is in front of the walls.
import { direct } from '../../core/quality.js';

const HEAD = /* glsl */`uniform sampler2DArray uProbeTex; /** the numbers of the storeys that have pictures: the ground floor and the one that is visited */ uniform vec4 uProbeSet[2]; uniform highp usampler2DArray uPlanRoom;
`;
const OCTA = /* glsl */`vec2 octa(vec3 d) { d /= abs(d.x) + abs(d.y) + abs(d.z); if (d.y < 0.) d.xz = (1. - abs(d.zx)) * vec2(d.x < 0. ? -1. : 1., d.z < 0. ? -1. : 1.); return d.xz * .5 + .5; }
/** room at a place of a storey: its line in the table, the nearest picture and the one after it */
bool roomAt(int lv, vec2 xz, out int at, out int k, out int k2) {
  at = k = k2 = 0; float l = float(max(lv, 0)); int s = uProbeSet[0].x == l ? 0 : 1; if (uProbeSet[s].x != l) return false; ivec2 q = ivec2(floor(xz * uPlanXf.xy + uPlanXf.zw)); uint e = texelFetch(uPlanRoom, ivec3(clamp(q, ivec2(0), textureSize(uPlanRoom, 0).xy - 1), s), 0).r;
  at = int(e & 1023u); k = int(e >> 10 & 1023u); k2 = int(e >> 20 & 1023u); return e != 0u;
}
`;

/** needs uMatTex, uOfficeCount and OFF_ROW. Three look-ups per glossy pixel: two distances, one colour; a fourth where something is close, twice as many in a narrow band between two pictures of the same room */
export const ROOM_SEEN = direct ? /* glsl */`
${HEAD}vec4 probeData(int i) { return texelFetch(uMatTex, ivec2(i & 7, OFF_ROW + 4 * (uOfficeCount + 12) + (i >> 3)), 0); }
/** direction → place in the picture, up in the middle */
${OCTA}/** what the picture k shows to a ray from p towards R, times how sure that is; b, h: box and height of its room */
vec4 probeSeen(int k, vec4 b, float h, vec3 p, vec3 R, float rough, vec3 lamps, out float open) { open = 0.;
  vec4 P = probeData(k), T = probeData(k + 1), F = probeData(k + 2), D = probeData(k + 3); vec3 o = p - P.xyz, q; int f = int(F.x);
  vec3 way = 1. / (R + vec3(lessThan(abs(R), vec3(1e-5))) * 2e-5), lo = vec3(b.x, 0., b.y) - P.xyz, hi = vec3(b.z, h, b.w) - P.xyz, w0, w1; w1 = max((lo - o) * way, (hi - o) * way); float t = max(min(w1.x, min(w1.y, w1.z)), .05), end = t, apart = 0.;
  // The distances are a share of the way to the box: what is seen there stands on this box, made smaller around the place of the picture. Where the ray hardly touches the small box or misses it: as far back along the ray as the thing
  // stands before the box. Both change without jumps. A clear mirror (a screen) keeps to the box itself: a little out of place, but every line stays straight
  float side = 256. * abs(F.w), base = 2. * log2(rough) + P.w, blur = clamp(2. * log2(max(rough, .2)) + P.w - 1., 0., 3.); bool clear = rough < .06;
  for (int i = clear ? 1 : 0; i < 2; i++) { q = o + R * t; float l = length(q); if (i > 0) blur = clamp(base + log2(t / max(l, .05)) - 1., 0., log2(side) - 2.);
    float edge = .5 * exp2(ceil(blur)) / side; vec4 c = textureLod(uProbeTex, vec3(F.yz + clamp(octa(q), edge, 1. - edge) * abs(F.w), float(f >> 2)), blur); float s = c[f & 3] * 1.25, was = t; if (F.w > 0.) open = c[(f & 3) + 1]; if (clear) break;
    w0 = (lo * s - o) * way; w1 = (hi * s - o) * way; vec3 in_ = min(w0, w1), out_ = max(w0, w1), k = 1. / (q + vec3(lessThan(abs(q), vec3(1e-5))) * 2e-5); k = max(lo * k, hi * k);
    float near = max(max(in_.x, in_.y), max(in_.z, 0.)), far = min(out_.x, min(out_.y, out_.z)); t = clamp(mix(t + l * (s * min(k.x, min(k.y, k.z)) - 1.), min(far, end), smoothstep(0., .25 * end, far - near)), .02, end); apart = abs(t - was) / max(t, was); }
  // Something stands between p and the place of the picture (behind a desk, in a niche): what is close to p was not seen from there. Only asked where it matters
  float sure = 1.; if (!clear && (t < 4. || apart > .15)) { vec3 k = 1. / (o + vec3(lessThan(abs(o), vec3(1e-5))) * 2e-5); k = max(lo * k, hi * k); float edge = 4. / side; vec4 c = textureLod(uProbeTex, vec3(F.yz + clamp(octa(o), edge, 1. - edge) * abs(F.w), float(f >> 2)), 2.5);
    sure -= (1. - smoothstep(.7, .95, c[f & 3] * 1.25 * min(k.x, min(k.y, k.z)))) * max(1. - smoothstep(2., 4., t), smoothstep(.15, .4, apart)); open *= sure; }
  // where the two steps do not agree a ray passes close to an edge: soft instead of torn
  q = o + R * t; float lod = clamp(base + log2(t / max(length(q), .05)) + 5. * apart, 0., log2(256. * T.w) - 2.), edge = .5 * exp2(ceil(lod)) / (256. * T.w); vec4 l = textureLod(uProbeTex, vec3(T.yz + clamp(octa(q), edge, 1. - edge) * T.w, T.x), lod);
  return vec4(l.rgb * l.rgb * (D.rgb * l.a + lamps * (D.w * (1. - l.a))), 1.) * sure;
}
/** light that reaches the place p (from the floor of the storey) from the direction R; id: number of the office (0 none) and of the storey, n the side it faces, rough the surface that mirrors it, lamps the light of the lamps here;
 * open: share of windows in it, without their light; a: how sure this is, 0: no picture of this room. Which room and which two pictures: a table with cells of 16 cm (render/plans.js) */
vec4 roomSeen(ivec2 id, vec3 p, vec3 n, vec3 R, float rough, vec3 lamps, out float open) { open = 0.; int at, k, k2; if (!roomAt(id.y, p.xz + n.xz * .1, at, k, k2)) return vec4(0.);
  vec4 b = probeData(at); float h = probeData(at + 1).z, w = 0.; if (k2 != k) { float near = distance(probeData(k).xz, p.xz), next = distance(probeData(k2).xz, p.xz); if (next < near) { int j = k; k = k2; k2 = j; float f = near; near = next; next = f; } w = .5 - .5 * smoothstep(0., .2, (next - near) / (next + near)); }
  vec4 L = probeSeen(k, b, h, p, R, rough, lamps, open); if (w > .01) { float o; L = mix(L, probeSeen(k2, b, h, p, R, rough, lamps, o), w); open = mix(open, o, w); } // half-way between two pictures: both
  return vec4(L.rgb / max(L.a, 1e-3), L.a);
}` : '';
/** the same for the moving view (render/quick.js): the nearest picture alone, one look at the distance and one at the colour; and one more where something is close, whether this place was seen from there at all (without it the top of an air duct
 *  mirrored its own dark underside), as long as the phone keeps up. open < 0: this picture says nothing about windows, they are in the table */
export const ROOM_QUICK = direct ? /* glsl */`
${HEAD}vec4 probeData(int i) { return texelFetch(uMatTex, ivec2(i & 7, OFF_ROW + 4 * (uOfficeCount + 12) + (i >> 3)), 0); }
${OCTA}vec4 roomSeen(ivec2 id, vec3 p, vec3 n, vec3 R, float rough, vec3 lamps, out float open) { open = -1.; int at, k, k2; if (!roomAt(id.y, p.xz + n.xz * .1, at, k, k2)) return vec4(0.);
  vec4 b = probeData(at), P = probeData(k); float h = probeData(at + 1).z; if (k2 != k) { vec4 P2 = probeData(k2); if (distance(P2.xz, p.xz) < distance(P.xz, p.xz)) { k = k2; P = P2; } }
  vec4 T = probeData(k + 1), F = probeData(k + 2), D = probeData(k + 3); vec3 o = p - P.xyz; int f = int(F.x); vec3 way = 1. / (R + vec3(lessThan(abs(R), vec3(1e-5))) * 2e-5), lo = vec3(b.x, 0., b.y) - P.xyz, hi = vec3(b.z, h, b.w) - P.xyz, w0, w1 = max((lo - o) * way, (hi - o) * way);
  float t = max(min(w1.x, min(w1.y, w1.z)), .05), end = t, side = 256. * abs(F.w), base = 2. * log2(rough) + P.w; vec3 q = o + R * t; float l = length(q), blur = clamp(base + log2(t / max(l, .05)) - 1., 0., log2(side) - 2.), edge = .5 * exp2(ceil(blur)) / side;
  vec4 c = textureLod(uProbeTex, vec3(F.yz + clamp(octa(q), edge, 1. - edge) * abs(F.w), float(f >> 2)), blur); if (F.w > 0.) open = c[(f & 3) + 1];
  if (rough >= .06) { float s = c[f & 3] * 1.25; w0 = (lo * s - o) * way; w1 = (hi * s - o) * way; vec3 in_ = min(w0, w1), out_ = max(w0, w1), k_ = 1. / (q + vec3(lessThan(abs(q), vec3(1e-5))) * 2e-5); k_ = max(lo * k_, hi * k_);
    float near = max(max(in_.x, in_.y), max(in_.z, 0.)), far = min(out_.x, min(out_.y, out_.z)); t = clamp(mix(t + l * (s * min(k_.x, min(k_.y, k_.z)) - 1.), min(far, end), smoothstep(0., .25 * end, far - near)), .02, end); }
  float sure = 1.; if (uEase < .5 && t < 4. && rough >= .06) { vec3 k_ = 1. / (o + vec3(lessThan(abs(o), vec3(1e-5))) * 2e-5); k_ = max(lo * k_, hi * k_); float e_ = 4. / side; vec4 s_ = textureLod(uProbeTex, vec3(F.yz + clamp(octa(o), e_, 1. - e_) * abs(F.w), float(f >> 2)), 2.5); sure -= (1. - smoothstep(.7, .95, s_[f & 3] * 1.25 * min(k_.x, min(k_.y, k_.z)))) * (1. - smoothstep(2., 4., t)); if (open > 0.) open *= sure; }
  q = o + R * t; float lod = clamp(base + log2(t / max(length(q), .05)), 0., log2(256. * T.w) - 2.); edge = .5 * exp2(ceil(lod)) / (256. * T.w); c = textureLod(uProbeTex, vec3(T.yz + clamp(octa(q), edge, 1. - edge) * T.w, T.x), lod);
  return vec4(c.rgb * c.rgb * (D.rgb * c.a + lamps * (D.w * (1. - c.a))), sure);
}` : '';
