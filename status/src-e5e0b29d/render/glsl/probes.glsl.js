// Phones: what stands in a room, seen from its pictures (render/probes.js): walls, columns, doors, furniture in the mirror images of polished floors, tables, metals and glass.
// The pictures were taken from one or a few places in every room (rt-bake probes). A mirrored ray starts somewhere else: it is followed to the walls of the room first, then twice to the plane on which, seen from the place of the
// picture, the thing in this direction lies ("distance impostors", Szirmay-Kalos and others 2005, with the box of the room instead of their sphere: walls stay straight). So everything stands where it belongs, also what is in front of the walls.
import { direct } from '../../core/quality.js';

/** needs uMatTex, uOfficeCount and OFF_ROW. Three look-ups per glossy pixel: two distances, one colour; a fourth where something is close, twice as many in a narrow band between two pictures of the same room */
export const ROOM_SEEN = direct ? /* glsl */`
uniform sampler2DArray uProbeTex; /** per storey: its number, first box, how many boxes, texel of its first room */ uniform vec4 uProbeSet[2], /** rooms beside the offices, the smallest first: min.xz max.xz */ uProbeBox[48];
vec4 probeData(int i) { return texelFetch(uMatTex, ivec2(i & 7, OFF_ROW + 4 * (uOfficeCount + 12) + (i >> 3)), 0); }
/** direction → place in the picture, up in the middle */
vec2 octa(vec3 d) { d /= abs(d.x) + abs(d.y) + abs(d.z); if (d.y < 0.) d.xz = (1. - abs(d.zx)) * vec2(d.x < 0. ? -1. : 1., d.z < 0. ? -1. : 1.); return d.xz * .5 + .5; }
/** what the picture k shows to a ray from p towards R, times how sure that is; b, h: box and height of its room */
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
 * open: share of windows in it, without their light; a: how sure this is, 0: no picture of this room */
vec4 roomSeen(ivec2 id, vec3 p, vec3 n, vec3 R, float rough, vec3 lamps, out float open) { open = 0.;
  int s = int(uProbeSet[0].x) == max(id.y, 0) ? 0 : 1, at = -1; vec4 S = uProbeSet[s]; vec2 c = p.xz + n.xz * .1; if (int(S.x) != max(id.y, 0)) return vec4(0.);
  if (id.x > 0) { // the rooms of an office: the one that holds the place, or the nearest
    vec4 o = probeData(s); int i = id.x - int(o.x); float best = 1e9; if (i >= 0 && i < int(o.y)) { o = probeData(int(o.z) + i); for (int j = 0; j < 24; j++) { if (j >= int(o.y)) break; vec4 b = probeData(int(o.x) + 2 * j); vec2 d = max(max(b.xy - c, c - b.zw), 0.); float m = d.x + d.y; if (m < best) { best = m; at = int(o.x) + 2 * j; if (m <= 0.) break; } } } }
  else { int first = int(S.y), many = int(S.z); for (int i = 0; i < 32; i++) { if (i >= many) break; vec4 b = uProbeBox[first + i]; if (all(greaterThan(vec4(c, b.zw), vec4(b.xy, c)))) { at = int(S.w) + 2 * i; break; } } }
  if (at < 0) return vec4(0.); vec4 b = probeData(at), r = probeData(at + 1); int k = int(r.x), k2 = k, many = int(r.y); if (many < 1) return vec4(0.);
  float near = 1e9, next = 1e9; if (many > 1) for (int i = 0; i < 12; i++) { if (i >= many) break; int j = int(r.x) + 4 * i; float d = distance(probeData(j).xz, p.xz); if (d < near) { next = near; k2 = k; near = d; k = j; } else if (d < next) { next = d; k2 = j; } }
  vec4 L = probeSeen(k, b, r.z, p, R, rough, lamps, open); float w = many > 1 ? .5 - .5 * smoothstep(0., .2, (next - near) / (next + near)) : 0.;
  if (w > .01) { float o; L = mix(L, probeSeen(k2, b, r.z, p, R, rough, lamps, o), w); open = mix(open, o, w); } // half-way between two pictures: both
  return vec4(L.rgb / max(L.a, 1e-3), L.a);
}` : '';
