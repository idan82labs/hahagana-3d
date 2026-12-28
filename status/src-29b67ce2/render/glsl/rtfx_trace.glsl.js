// Ray passes of rtfx.js: which tiles mirror at all -> one ray per cell (direction + short march through the depth buffer) -> what it meets in the ray tracing hierarchy.
import { SKY_LIGHT } from '../sky.js';
import { BEYOND } from '../exposure.js';
import { COMMON } from './common.glsl.js';
import { RTFX_LAYERS } from './rtfx_layers.glsl.js'; import { HOUSE, WELLS } from './house.glsl.js';

export const HEAD = /* glsl */`${COMMON}${HOUSE}${RTFX_LAYERS}
#define SMOOTH .055                 // below: a plain mirror. The uber shader never goes below .045 (MIN_ROUGH, for its analytic highlights), so whatever is polished arrives here as .04 or .05
/** width of the lobe (alpha of GGX) for the rays and their filters: grows from nothing, so that a surface whose polish varies a little does not break up into sharp and soft patches */
float lobeOf(float rough) { return rough * rough * smoothstep(.05, .09, rough); }
uniform ivec4 uGrid;                 // cells of rays: x y shift from pixel to cell, z phase of this frame, w 0 = a ray per pixel, 1 = one in two (checkerboard), 2 = one in four, 3 = eight, 4 = sixteen
ivec2 quarter(int k) { return ivec2(((k + 1) >> 1) & 1, k & 1); }
/** the pixel a cell traces in this frame */
ivec2 cellPixel(ivec2 c) { int k = uGrid.z; return uGrid.w == 0 ? c : uGrid.w == 1 ? ivec2(c.x * 2 + ((c.y + k) & 1), c.y) : uGrid.w == 2 ? c * 2 + quarter(k) : uGrid.w == 3 ? c * ivec2(4, 2) + ivec2(quarter(k).x * 2 + (k >> 2), quarter(k).y) : c * 4 + quarter(k) * 2 + quarter(k >> 2); }
uniform vec4 uHouseStairs[${WELLS}];   // the stairwells of the storey the camera is on (house.glsl.js, climb()): x0, y0, x1, y1 on the plan, up to 5 cm into the walls, with small lobbies in front of them where a border would show as a step
/** in a stairwell? The flights and walls above and below the floor are not in the hierarchy, the baked light knows them; and a gather on one floor only would leave a step at both slabs */
bool stairs(vec3 X) { for (int i = 0; i < ${WELLS}; i++) { vec4 b = uHouseStairs[i]; if (X.x > b.x && X.x < b.z && -X.z > b.y && -X.z < b.w) return true; } return false; }
uniform vec4 uPlane;                 // luminaires in the ceiling of the floor the camera is on: x 1 = they are in the lamp map (uCeil), y height of the ceiling (world), z level
/** share of these luminaires that a lobe takes from the lamp map and not from its rays, up = how steeply the mirror direction rises. Whether a ray meets a lamp or just misses it is the strongest noise there is, and the map is fine enough for everything but polish */
float steady(float rough, float up, vec3 P) { return stairs(P) ? 0. : uPlane.x * smoothstep(.1, .16, rough) * smoothstep(.08, .2, up); } // the map knows one height of a floor, stairs have lamps at two
/** weight of a ray (0 .. 2) as a number 0 .. 1 and back: fine where it is small, a lamp may be a thousand times as bright as the wall */
float rayCode(float w) { return sqrt(sqrt(w * .5)); } float rayWeight(float c) { c *= c; return 2. * c * c; }
vec3 surfaceAt(ivec2 p) { return worldFromDepth((vec2(p) + .5) / uResolution, texelFetch(uSceneDepth, p, 0).r); }
`;

/** full-screen passes are drawn as 16 x 16 pixel tiles; tiles without a mirroring pixel collapse here, so they cost nothing */
export const TILE_VERT = /* glsl */`
uniform sampler2D uTiles; uniform ivec2 uTileN; uniform vec2 uTileUv; out vec2 vUv;
void main() { int t = gl_VertexID / 6, c = gl_VertexID % 6; ivec2 p = ivec2(t % uTileN.x, t / uTileN.x); vec2 k = vec2(c == 1 || c == 2 || c == 4 ? 1. : 0., c == 2 || c > 3 ? 1. : 0.);
  vUv = min((vec2(p) + k) * uTileUv, 1.); gl_Position = texelFetch(uTiles, p, 0).r > 0. ? vec4(vUv * 2. - 1., 0., 1.) : vec4(2., 2., 2., 1.); }`;

/** one texel per tile: x does anything in it mirror (64 bilinear reads of 4 pixels each); y share that mirrors, z share that gathers light, for the count of the rays */
export const tilePass = () => /* glsl */`${COMMON}
layout(location=0) out vec4 o;
void main() { vec2 p = floor(gl_FragCoord.xy) * 16. + 1., n = vec2(0.); for (int y = 0; y < 8; y++) for (int x = 0; x < 8; x++) { vec4 g = textureLod(uSceneGloss, min(p + vec2(x, y) * 2., uResolution - .5) / uResolution, 0.); n += step(vec2(1e-3, .5), vec2(g.w, max(g.w, g.z))); } o = vec4(n.x > 0. ? 1. : 0., n / 64., 1.); }`;

const SAMPLING = /* glsl */`
/** visible GGX normals (spherical caps, Dupuy and Benyoub 2023), bounded so that hardly any ray points into the surface (Eto and Tokuyoshi 2023). v = view direction in tangent space, a = roughness squared along x and y */
vec3 visibleNormal(vec3 v, vec2 a, vec2 u) {
  vec3 w = normalize(vec3(v.xy * a, v.z)); float am = min(a.x, a.y), s = 1. + length(v.xy), a2 = am * am, s2 = s * s, k = (1. - a2) * s2 / (s2 + a2 * v.z * v.z), b = k * w.z, z = (1. - u.y) * (1. + b) - b, r = sqrt(clamp(1. - z * z, 0., 1.)), f = TAU * u.x;
  vec3 h = vec3(r * cos(f), r * sin(f), z) + w; return normalize(vec3(h.xy * a, max(h.z, 1e-5)));
}
/** the lobe of the layer g at roughness r, seen from V: normal, axes, view direction and width along them */
struct Lobe { vec3 n, a, b, v; vec2 al; };
Lobe lobeAt(Gloss g, vec3 V, float r) {
  vec3 N = g.n, a, b; float nv = dot(N, V); if (nv < .02) N = normalize(N + V * (.03 - nv)); glBasis(N, a, b); vec2 al = vec2(g.brushed ? r * r : lobeOf(r)); if (g.brushed) { vec3 t = a * cos(g.angle) + b * sin(g.angle); b = cross(N, t); a = t; al *= vec2(1.7, .3); }
  return Lobe(N, a, b, vec3(dot(V, a), dot(V, b), dot(V, N)), al);
}
/** a direction into which the layer g mirrors, seen from V; rough = roughness of the chosen layer */
vec3 mirrorRay(Gloss g, vec3 V, vec2 u, float pick, out float rough) {
  rough = pick < g.share ? g.base : g.coat; Lobe k = lobeAt(g, V, rough); if (rough < SMOOTH && !g.brushed) return reflect(-V, k.n);
  vec3 h = visibleNormal(k.v, k.al, u), R = reflect(-V, k.a * h.x + k.b * h.y + k.n * h.z); float l = dot(R, k.n); return l < .001 ? normalize(R + k.n * (.002 - 2. * min(l, 0.))) : R;
}
`;

/** Lamps in the lobe of satin metal: few rays meet them, and each of these brings a hundred times the light of the walls, so the metal would glitter. Therefore a part of the rays goes to the lamps, to one of the 16 of this
 *  square of the floor (trace.glsl.js, lights), drawn by what it should give in this lobe. Every ray counts by the chance of its direction in the lobe over the chance that it was sent there one way or the other: nothing is added or lost */
const LAMPS = /* glsl */`
uniform float uWhite;                // radiance that the exposure turns into white (kilonits)
/** how likely per steradian mirrorRay() goes in direction d (Eto and Tokuyoshi 2023) */
float lobeChance(Lobe k, vec3 d) {
  vec3 l = vec3(dot(d, k.a), dot(d, k.b), dot(d, k.n)), v = k.v, h = normalize(v + l), e = vec3(h.xy / k.al, h.z); if (l.z <= .0005 || h.z <= 0.) return 0.;
  float am = min(k.al.x, k.al.y), s = 1. + length(v.xy), a2 = am * am, s2 = s * s, b = (1. - a2) * s2 / (s2 + a2 * v.z * v.z), q = dot(e, e); return 1. / (PI * k.al.x * k.al.y * q * q * 2. * (b * v.z + length(vec3(v.xy * k.al, v.z))));
}
/** a lamp as a flat shape that turns to q: middle, half axes, normal, area */
struct Flat { vec3 c, a, b, m; bool disc; float area; };
Flat flatLamp(RtLight l, vec3 q) {
  Flat f; vec3 w = normalize(l.p - q); f.c = l.p; f.m = l.n; f.disc = l.shape == 1 || l.shape == 2; f.a = l.u * l.h.x; f.b = cross(l.n, l.u) * l.h.y;
  if (l.shape == 2) { f.m = -w; glBasis(w, f.a, f.b); f.a *= l.h.x; f.b *= l.h.x; } else if (l.shape == 3) { vec3 v = cross(l.u, w); float s = length(v); v = s > 1e-4 ? v / s : l.n; f.b = v * l.h.y; f.m = cross(l.u, v); if (dot(f.m, w) > 0.) f.m = -f.m; }
  f.area = length(f.a) * length(f.b) * (f.disc ? PI : 4.); return f;
}
/** place on it in units of its half axes where a ray from q meets its plane */
vec2 placeOn(Flat f, vec3 x) { return vec2(dot(x, f.a) / dot(f.a, f.a), dot(x, f.b) / dot(f.b, f.b)); }
/** x: random numbers, first the choice, then the place. R comes in as a ray of the lobe and may leave as one to a lamp; returns what the ray counts, 1 = no lamp of the list matters here. map: share of the luminaires in the ceiling that steady() takes over */
float aimRay(Gloss g, vec3 P, vec3 V, float r, float map, vec3 x, inout vec3 R) {
  Lobe k = lobeAt(g, V, r); vec3 R0 = reflect(-V, k.n); float w[16], sum = 0.; int n = 0; RtLight l; Flat f;
  for (int i = 0; i < 16; i++) {
    int j = rtLightNear(P, i); if (j < 0) break; rtLight(j, l); f = flatLamp(l, P); n = i + 1; w[i] = 0.; vec3 c = f.c - P; float h = -dot(c, f.m), t = -dot(R0, f.m), y = luma(l.L) * (l.n.y < -.5 && abs(l.p.y - uPlane.y) < .7 ? 1. - map : 1.); if (h < .002 || !(y > 0.)) continue;
    vec2 z = placeOn(f, R0 * (h / max(t, 1e-3)) - c); z = f.disc ? z / max(length(z), 1.) : clamp(z, -1., 1.); vec3 d = c + f.a * z.x + f.b * z.y; float s = length(d), o = h / s; d /= s; // the place that is nearest to the middle of the lobe
    float s1 = length(c), o1 = f.area * h / (s1 * s1 * s1); Lobe wide = k; wide.al = sqrt(k.al * k.al + .25 * o1 / PI); // seen from the metal the lamp is as large as this, and the lobe may be a narrow streak that goes over another part of it than its nearest point
    w[i] = y * (l.beam > 1. ? .5 * (l.beam + 1.) * pow(o, l.beam - 1.) : 1.) * max(min(1., lobeChance(k, d) * f.area * o / (s * s)), .15 * min(1., lobeChance(wide, c / s1) * o1)); sum += w[i];
  }
  if (!(sum > 0.)) return 1.; float a = .5 * sum / (sum + .05 * uWhite), q = 0.;
  if (x.x < a) { float y = x.x / a * sum; for (int i = 0; i < n; i++) { y -= w[i]; if (w[i] > 0. && y <= 0.) { rtLight(rtLightNear(P, i), l); f = flatLamp(l, P); vec2 z = f.disc ? sqrt(x.y) * vec2(cos(TAU * x.z), sin(TAU * x.z)) : x.yz * 2. - 1.; R = normalize(f.c + f.a * z.x + f.b * z.y - P); break; } } }
  float p = lobeChance(k, R); if (p <= 0.) return 0.;
  for (int i = 0; i < n; i++) if (w[i] > 0.) { rtLight(rtLightNear(P, i), l); f = flatLamp(l, P); vec3 c = f.c - P; float o = -dot(R, f.m), t = -dot(c, f.m) / o; if (o < 1e-3 || t <= 0.) continue; vec2 z = placeOn(f, R * t - c); if (f.disc ? dot(z, z) < 1. : max(abs(z.x), abs(z.y)) < 1.) q += w[i] * t * t / (o * f.area); }
  return p / ((1. - a) * p + a * q / sum);
}
`;

/** does the thing that a march has met at X drive about? */
const MOVES = /* glsl */`bool movesAt(vec3 X) { vec4 q = uViewProj * vec4(X, 1.); return glMoves(texelFetch(uSceneGloss, clamp(ivec2((q.xy / q.w * .5 + .5) * uResolution), ivec2(0), ivec2(uResolution) - 1), 0)); }`;
export const MARCH = /* glsl */`
/** short march through the depth buffer in even steps of the picture that grow outwards. Returns the way to the first visible surface or -1. A crossing counts only if the ray really goes through the front of
 *  what is drawn there; if it passes behind a thin thing the bisection ends at its outline, far from its surface, and the march goes on */
float marchDepth(vec3 p, vec3 d, float len, int n, float jit) {
  vec4 a = uViewProj * vec4(p, 1.), b = uViewProj * vec4(p + d * len, 1.); if (a.w < .06) return -1.; if (b.w < .06) { len *= (a.w - .06) / (a.w - b.w); b = uViewProj * vec4(p + d * len, 1.); }
  float qa = 1. / a.w, qb = 1. / b.w; vec2 s0 = a.xy * qa * .5 + .5, ds = b.xy * qb * .5 + .5 - s0; ds += vec2(equal(ds, vec2(0.))) * 1e-7;
  float px = length(ds * uResolution); if (px < 2.) return -1.; vec2 lim = (step(vec2(0.), ds) - s0) / ds; float far = min(1., min(lim.x, lim.y)), near = min(1.3 / px, far), was = near, z0 = a.w;
  for (int i = 0; i < n; i++) {
    float f = (float(i) + jit) / float(n), s = near + (far - near) * f * f, z = 1. / mix(qa, qb, s), over = z - linearDepth(texelFetch(uSceneDepth, ivec2((s0 + ds * s) * uResolution), 0).r), tol = .0015 * z + .001;
    if (over > tol && over < .6 + abs(z - z0)) {
      float lo = was, hi = s, e = over; for (int k = 0; k < 5; k++) { float m = .5 * (lo + hi), zm = 1. / mix(qa, qb, m), o = zm - linearDepth(texelFetch(uSceneDepth, ivec2((s0 + ds * m) * uResolution), 0).r); if (o > tol) { hi = m; e = o; } else lo = m; }
      if (e < tol * 2. + .012 + abs(z - z0) * .06) return len * hi * qb / mix(qa, qb, hi);
    }
    was = s; z0 = z;
  }
  return -1.;
}
`;

/** out: xy direction (glFine of the octahedral one, world), z way to the first surface in the depth buffer or -1 .. -2 (minus the share of satin metal), inside of a floor -3 .. -4, inside and with a weight -8 .. -16 (satin metal) or -16 .. -32,
 *  w 1 = traced, 2 = traced, and what the march has met moves, 0 = no ray; plus the weight where the march has met something, else half the share of the luminaires that steady() takes over. RT: for its list of lamps */
export const rayPass = RT => /* glsl */`
#define RT_NO_VOLUME
#define RT_NO_CEILING
${HEAD}${RT}${SAMPLING}${LAMPS}${MOVES}${MARCH}
uniform vec4 uMarch;                 // x steps, y length as share of the distance, z shortest, w longest (m); x 0 = no last picture, nothing to look up
layout(location=0) out vec4 o;
void main() {
  ivec2 p = cellPixel(ivec2(gl_FragCoord.xy)); o = vec4(0.); vec4 t = texelFetch(uSceneGloss, p, 0); if (t.w < 1.) return;
  Gloss g = glRead(t); vec3 P = surfaceAt(p), V = uCamPos - P; float D = length(V), r; V /= D; vec2 u = blueNoise2(vec2(p)); vec3 R = mirrorRay(g, V, u, blueNoise(vec2(p), 3), r); float map = g.inside && !g.brushed ? steady(r, reflect(-V, g.n).y, P) : 0.;
  float W = g.inside && r > .1 && map < .99 && uRtRoom.z > .5 ? aimRay(g, P, V, r, map, vec3(fract(blueNoise(vec2(p), 5) + float(uFrame & 1023) * .9296), u), R) : 1.;
  float z = uMarch.x > .5 ? marchDepth(P + g.n * (.001 + .3 * uPixelAngle * D), R, clamp(D * uMarch.y, uMarch.z, uMarch.w), int(uMarch.x), blueNoise(vec2(p), 4)) : -1.; bool met = z > 0.;
  if (!met) { float satin = smoothstep(.15, .28, r) * smoothstep(.15, .4, g.f); z = W != 1. ? (satin > .5 ? -8. : -16.) * (1. + .98 * rayCode(W)) : (g.inside ? -3. : -1.) - satin; } o = vec4(glFine(glOct(R)), z, met ? (movesAt(P + R * z) ? 2. : 1.) + .998 * rayCode(W) : 1. + .499 * map);
}`;

/** the last picture and the depth buffer as help for rays; after the ray tracing library */
export const LAST = /* glsl */`
uniform sampler2D uLast; ${BEYOND}
/** the last picture at a point of the world; what lies outside of the room is held back there (exposure.js) */
vec3 lastAt(vec3 X) { vec4 q = uPrevViewProj * vec4(X, 1.); vec3 c = textureLod(uLast, clamp(q.xy / q.w * .5 + .5, vec2(.001), vec2(.999)), 0.).rgb; return here(X) ? c : c / uPull; }
/** The copies of things in the hierarchy are coarser than what is drawn: where the camera sees that the first centimetres of a ray are free, hits there do not count (rtNear) */
float freeWay(vec3 q, vec3 d) {
  float len = .03 + .004 * distance(q, uCamPos); vec4 c = uViewProj * vec4(q + d * len, 1.); if (c.w < .06) return 0.; vec2 uv = c.xy / c.w * .5 + .5; if (uv != clamp(uv, vec2(0.), vec2(1.))) return 0.;
  return linearDepth(texelFetch(uSceneDepth, ivec2(uv * uResolution), 0).r) > c.w * .999 - .001 ? len : 0.;
}
/** 1 = the camera sees the place that the ray has hit, so the last picture knows its colour with all details; fades out towards the edge of the picture */
float seen(vec3 X, RtHit h) {
  if (dot(h.n, X - uCamPos) > 0.) return 0.; vec4 q = uViewProj * vec4(X, 1.); if (q.w < .06) return 0.; vec2 uv = q.xy / q.w * .5 + .5, e = min(uv, 1. - uv); float k = min(e.x, e.y); if (k <= 0.) return 0.;
  float z = linearDepth(texelFetch(uSceneDepth, ivec2(uv * uResolution), 0).r), off = z - q.w; bool pane = false; if (h.mat >= 0) { uvec4 A, B; rtRead(uint(h.mat), 0, A, B); pane = (A.w & 32u) != 0u; }
  float tol = (h.mat < 0 ? .1 : .04) + .015 * q.w; if (off < -tol || (!pane && off > tol)) return 0.; return smoothstep(0., .05, k); // behind a pane the depth buffer holds what one sees through it
}
`;

/** out, two halves in every number (Direct3D translates a program with two outputs again in its first draw, for seconds): xy rgb radiance in kilonits, a way in metres (0 = no ray, negative: to a thing that moves). z how much of the luminaires that steady() leaves out gets through to this ray: their dimmer where it meets the ceiling, else 0. RT = the ray tracing library, 12 samplers with the textures of the materials; here 4 more: depth, rays, last picture, far view */
export const tracePass = (RT, FAR) => /* glsl */`
#define RT_TEXTURES
${HEAD}${RT}${SKY_LIGHT}${FAR || 'vec4 farPano(vec3 d) { return vec4(0.); }'}${LAST}
uniform sampler2D uRays; uniform vec4 uTrace; // x brightest radiance a ray may bring home (kilonits), y 1 = there is a last picture, z use it for hits of the hierarchy too, w 1 = a second ray where a smooth thing is hit that the camera does not see
uniform vec3 uTintShop, uTintFacade; uniform float uWhite; // what the panes let through; radiance that the exposure turns into white (kilonits)
layout(location=0) out highp uvec4 o;
void main() {
  ivec2 c = ivec2(gl_FragCoord.xy), p = cellPixel(c); o = uvec4(0u); vec4 ray = texelFetch(uRays, c, 0); if (ray.w < .5) return;
  vec3 d = glNormal(ray), P = surfaceAt(p), L = vec3(0.); float t = ray.z, share = fract(ray.w), k8 = t < -15.9 ? 16. : 8., weight = t > 0. ? rayWeight(share / .998) : t < -7.5 ? rayWeight((-t / k8 - 1.) / .98) : 1., satin = t < -7.5 ? (k8 < 9. ? 1. : 0.) : clamp((t < -2.5 ? -3. : -1.) - t, 0., 1.), lamps = 0.; bool goes = ray.w > 1.9995, in_ = t < -2.5; share /= .499;
  if (weight < 1e-7) { o.y = packHalf2x16(vec2(0., 3.)); return; } // sent to a lamp behind the horizon
  if (t > 0.) L = lastAt(P + d * t);
  else {
    vec3 V = normalize(uCamPos - P), q = rtStart(P, normalize(V + d)), W = vec3(1.), guess = vec3(0.); t = 6e4;
    for (int i = 0; i < 2; i++) { // the second time around: what a smooth thing in the mirror image mirrors itself
      RtHit h; rtNear = i == 0 ? freeWay(q, d) : 0.; bool hit = rtTrace(q, d, 900., h); float e = in_ ? rtExit(q, d, h.t) : RT_FAR; if (e < RT_FAR) { if (i == 0) t = max(e, .02); L += W * (rtBeyond(q + d * e, d) - guess); break; } // through a stairwell to another floor
      vec3 tint = rtPane < h.t ? (q.y < uHouseRise.x ? uTintShop : uTintFacade) : vec3(1.), l; float more = 0.;
      if (hit) {
        vec3 X = q + d * h.t; float k = uTrace.y * uTrace.z < .5 ? 0. : seen(X, h); if (k > 0.) k *= rtAlike(h, X - uCamPos, d, distance(P, uCamPos) + (i > 0 ? t : 0.) + h.t); bool top = i == 0 && share > .002 && h.mat >= 0 && (h.office & 32768) != 0 && h.n.y < -.5 && abs(X.y - uPlane.y) < .7; if (i == 0) { t = max(h.t, .02); if (h.inst >= 0) { uvec4 I, J; rtRead(uint(h.inst), int(uRtPar.y), I, J); goes = (I.z & 65536u) != 0u; } } // a car that drives (goes() in rt/index.js)
        if (top) { lamps = luma(rtDim(h.office & 32767, int(uPlane.z)) * tint); rtNoLamps = hash12(gl_FragCoord.xy + float(uFrame & 63) * 17.) < share; }
        l = k < 1. || top ? rtShade(h, q, d) * tint : vec3(0.); rtNoLamps = false; more = k < 1. && rtPane > h.t ? 1. - k : 0.; if (k > 0.) { vec3 e = lastAt(X); if (!top || (abs(h.ao * 255. - 254.) > .5 && luma(e) < 2.5 * luma(l))) l = mix(l, e, k); } // the last picture shows the lamps, too, and everything that things mirror
        if (weight > 1. && i == 0 && h.mat >= 0 && abs(h.ao * 255. - 254.) < .5) l *= min(1., 12. * uWhite / max(luma(l), 1e-9)); // satin, and a lamp that is not among those nearby: a stray ray
        q = X + h.n * .003; }
      else { vec4 e = farPano(d); vec3 s = skyRadianceHD(d); if (satin > 0.) { vec3 c = skyLit(d, textureLod(uEnv, d, 0.)); s = mix(s, c * (luma(s) / max(luma(c), 1e-9)), satin); } /* the filter in the sky is for its picture (SKY_LOOK): brushed steel shows no picture, with that colour it would be as blue as a screen. Its brightness stays, else the metal would outshine the sky beside it */ l = (s * (1. - e.a) + e.rgb) * tint; } // the disc of the sun is the business of the highlight in the uber shader
      L += W * (l - guess); if (i > 0 || uTrace.w < .5 || rtGlossR > .13 || max3(rtGlossF) * more < .02) break;
      W = rtGlossF * more; guess = rtGlossL; d = reflect(d, h.n); // without the width of the lobe: its noise would show in a screen, where nothing is averaged
    }
  }
  if (!(L.x + L.y + L.z >= 0.)) L = vec3(0.); L = min(L, vec3(6e4)); L *= weight * min(1., uTrace.x / max(luma(L), 1e-9)); o = uvec4(packHalf2x16(L.rg), packHalf2x16(vec2(L.b, goes ? -t : t)), packHalf2x16(vec2(lamps * weight, 0.)), 0u);
}`;
