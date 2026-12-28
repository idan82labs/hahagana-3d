// Phones with WebGPU: what a surface or a pane has to do with the live rays (src/wg/rays, contract: src/wg/README.md). The main pass writes which ray a pixel asks for, a compute shader follows the rays,
// and the next frame reads what they have brought back, where it belongs. Where nothing has come back yet the shader keeps the mirror image that it knows without rays.
/** part of the shaders with the define MIRROR; needs uPrevViewProj and gl_FragCoord */
export const MIRRORED = /* glsl */`#ifdef MIRROR
layout(location=1) out uvec2 oMirror; uniform highp sampler2D uRays; uniform vec4 uRaysAt; // uRays: rgb radiance along the mirrored ray (kilonits), a: distance of the surface along the view axis, 0 where no ray was asked for; uRaysAt: size of the main pass of that frame / pixels per ray, how much of it is taken
/** the order for a ray: direction r (unit), share w of the light of this pixel that it decides, roughness, kind 1 solid thing, 2 pane seen from outside, 3 pane seen from a room, 4 coloured metal */
uvec2 rayFor(vec3 r, float w, float rough, uint kind) {
  if (!(w >= .02)) return uvec2(0u); vec2 o = r.xy / (abs(r.x) + abs(r.y) + abs(r.z)); if (r.z < 0.) o = (1. - abs(o.yx)) * vec2(o.x >= 0. ? 1. : -1., o.y >= 0. ? 1. : -1.);
  uvec2 q = uvec2(clamp(o * .5 + .5, 0., 1.) * 8191. + .5); uint grade = rough < .028 ? 0u : uint(clamp(6. * log2(rough / .03) + 1.5, 1., 31.)); // 12 % per step
  return uvec2(q.x | q.y << 13 | uint(sqrt(min(w, 1.)) * 63. + .5) << 26, (floatBitsToUint(1. / gl_FragCoord.w) & 0xffffff00u) | grade << 3 | kind);
}
/** how much further away a place is one pixel beside it, before the division; dx, dy: how the place changes from pixel to pixel */
float slip(vec3 dx, vec3 dy) { vec3 row = vec3(uPrevViewProj[0].w, uPrevViewProj[1].w, uPrevViewProj[2].w); return abs(dot(row, dx)) + abs(dot(row, dy)); }
/** what the rays of the last frame have brought back for the place w: radiance, and how far it can be relied upon (0: nothing there). slips: slip() there */
vec4 rayed(vec3 w, float slips) {
  vec4 p = uPrevViewProj * vec4(w, 1.); if (uRaysAt.z <= 0. || p.w < .05) return vec4(0.); float loose = .04 + 1.5 * slips / p.w;
  vec2 q = (p.xy / p.w * .5 + .5) * uRaysAt.xy - .5, f = fract(q); ivec2 b = ivec2(floor(q)), m = ivec2(ceil(uRaysAt.xy)) - 1; if (any(lessThan(b, ivec2(-1))) || any(greaterThan(b, m))) return vec4(0.); vec4 s = vec4(0.);
  for (int i = 0; i < 4; i++) { ivec2 o = ivec2(i & 1, i >> 1); vec4 t = texelFetch(uRays, clamp(b + o, ivec2(0), m), 0); vec2 g = mix(1. - f, f, vec2(o)); if (t.a > 0.) s += vec4(t.rgb, 1.) * ((g.x * g.y + .02) * max(1. - abs(t.a / p.w - 1.) / loose, 0.)); }
  return s.a > 1e-4 ? vec4(s.rgb / s.a, min(s.a * 3., 1.) * uRaysAt.z) : vec4(0.);
}
#endif
`;
