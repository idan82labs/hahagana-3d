// Ray passes of rtfx.js: which tiles mirror at all -> one ray per cell (direction + short march through the depth buffer) -> what it meets in the ray tracing hierarchy.
import { SKY_LIGHT } from '../sky.js';
import { BEYOND } from '../exposure.js';
import { COMMON } from './common.glsl.js';
import { RTFX_LAYERS } from './rtfx_layers.glsl.js';

export const HEAD = /* glsl */`${COMMON}${RTFX_LAYERS}
#define SMOOTH .055                 // below: a plain mirror. The uber shader never goes below .045 (MIN_ROUGH, for its analytic highlights), so whatever is polished arrives here as .04 or .05
/** width of the lobe (alpha of GGX) for the rays and their filters: grows from nothing, so that a surface whose polish varies a little does not break up into sharp and soft patches */
float lobeOf(float rough) { return rough * rough * smoothstep(.05, .09, rough); }
uniform ivec4 uGrid;                 // cells of rays: x y shift from pixel to cell, z phase of this frame, w 0 = a ray per pixel, 1 = one in two (checkerboard), 2 = one in four, 3 = eight, 4 = sixteen
ivec2 quarter(int k) { return ivec2(((k + 1) >> 1) & 1, k & 1); }
/** the pixel a cell traces in this frame */
ivec2 cellPixel(ivec2 c) { int k = uGrid.z; return uGrid.w == 0 ? c : uGrid.w == 1 ? ivec2(c.x * 2 + ((c.y + k) & 1), c.y) : uGrid.w == 2 ? c * 2 + quarter(k) : uGrid.w == 3 ? c * ivec2(4, 2) + ivec2(quarter(k).x * 2 + (k >> 2), quarter(k).y) : c * 4 + quarter(k) * 2 + quarter(k >> 2); }
uniform vec4 uPlane;                 // luminaires in the ceiling of the floor the camera is on: x 1 = they are in the lamp map (uCeil), y height of the ceiling (world), z level
/** share of these luminaires that a lobe takes from the lamp map and not from its rays, up = how steeply the mirror direction rises. Whether a ray meets a lamp or just misses it is the strongest noise there is, and the map is fine enough for everything but polish */
float steady(float rough, float up) { return uPlane.x * smoothstep(.1, .16, rough) * smoothstep(.08, .2, up); }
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
/** a direction into which the layer g mirrors, seen from V; rough = roughness of the chosen layer */
vec3 mirrorRay(Gloss g, vec3 V, vec2 u, float pick, out float rough) {
  vec3 N = g.n; float nv = dot(N, V); if (nv < .02) N = normalize(N + V * (.03 - nv)); rough = pick < g.share ? g.base : g.coat;
  if (rough < SMOOTH && !g.brushed) return reflect(-V, N);
  vec3 a, b; glBasis(N, a, b); vec2 al = vec2(g.brushed ? rough * rough : lobeOf(rough)); if (g.brushed) { vec3 t = a * cos(g.angle) + b * sin(g.angle); b = cross(N, t); a = t; al *= vec2(1.7, .3); }
  vec3 h = visibleNormal(vec3(dot(V, a), dot(V, b), dot(V, N)), al, u), R = reflect(-V, a * h.x + b * h.y + N * h.z); float l = dot(R, N); return l < .001 ? normalize(R + N * (.002 - 2. * min(l, 0.))) : R;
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

/** out: xy direction (glFine of the octahedral one, world), z way to the first surface in the depth buffer or -1 .. -2 (minus the share of satin metal), inside of a floor -3 .. -4, w 1 = traced, 2 = traced, and what the march has met moves, 0 = no ray; plus half the share of the luminaires that steady() takes over */
export const rayPass = () => /* glsl */`${HEAD}${SAMPLING}${MOVES}${MARCH}
uniform vec4 uMarch;                 // x steps, y length as share of the distance, z shortest, w longest (m); x 0 = no last picture, nothing to look up
layout(location=0) out vec4 o;
void main() {
  ivec2 p = cellPixel(ivec2(gl_FragCoord.xy)); o = vec4(0.); vec4 t = texelFetch(uSceneGloss, p, 0); if (t.w < 1.) return;
  Gloss g = glRead(t); vec3 P = surfaceAt(p), V = uCamPos - P; float D = length(V), r; V /= D; vec3 R = mirrorRay(g, V, blueNoise2(vec2(p)), blueNoise(vec2(p), 3), r);
  float z = uMarch.x > .5 ? marchDepth(P + g.n * (.001 + .3 * uPixelAngle * D), R, clamp(D * uMarch.y, uMarch.z, uMarch.w), int(uMarch.x), blueNoise(vec2(p), 4)) : -1.; if (z < 0.) z = (g.inside ? -3. : -1.) - smoothstep(.15, .28, r) * smoothstep(.15, .4, g.f); o = vec4(glFine(glOct(R)), z, (z > 0. && movesAt(P + R * z) ? 2. : 1.) + (g.inside && !g.brushed ? .499 * steady(r, reflect(-V, g.n).y) : 0.));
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

/** out 0: rgb radiance in kilonits, a way in metres (0 = no ray, negative: to a thing that moves). Out 1: how much of the luminaires that steady() leaves out gets through to this ray: their dimmer where it meets the ceiling, else 0. RT = the ray tracing library, 12 samplers with the textures of the materials; here 4 more: depth, rays, last picture, far view */
export const tracePass = (RT, FAR) => /* glsl */`
#define RT_TEXTURES
${HEAD}${RT}${SKY_LIGHT}${FAR || 'vec4 farPano(vec3 d) { return vec4(0.); }'}${LAST}
uniform sampler2D uRays; uniform vec4 uTrace; // x brightest radiance a ray may bring home (kilonits), y 1 = there is a last picture, z use it for hits of the hierarchy too, w 1 = a second ray where a smooth thing is hit that the camera does not see
uniform vec3 uTintShop, uTintFacade; // what the panes let through
layout(location=0) out vec4 o; layout(location=1) out vec4 oTop;
void main() {
  ivec2 c = ivec2(gl_FragCoord.xy), p = cellPixel(c); o = oTop = vec4(0.); vec4 ray = texelFetch(uRays, c, 0); if (ray.w < .5) return;
  vec3 d = glNormal(ray), P = surfaceAt(p), L = vec3(0.); float t = ray.z, satin = clamp((t < -2.5 ? -3. : -1.) - t, 0., 1.), share = fract(ray.w) / .499, lamps = 0.; bool goes = ray.w > 1.9995, in_ = t < -2.5;
  if (t > 0.) L = lastAt(P + d * t);
  else {
    vec3 V = normalize(uCamPos - P), q = rtStart(P, normalize(V + d)), W = vec3(1.), guess = vec3(0.); t = 6e4;
    for (int i = 0; i < 2; i++) { // the second time around: what a smooth thing in the mirror image mirrors itself
      RtHit h; rtNear = i == 0 ? freeWay(q, d) : 0.; bool hit = rtTrace(q, d, 900., h); float e = in_ ? rtExit(q, d, h.t) : RT_FAR; if (e < RT_FAR) { if (i == 0) t = max(e, .02); L += W * (rtBeyond(q + d * e, d) - guess); break; } // through a stairwell to another floor
      vec3 tint = rtPane < h.t ? (q.y < 6.9 ? uTintShop : uTintFacade) : vec3(1.), l; float more = 0.;
      if (hit) {
        vec3 X = q + d * h.t; float k = uTrace.y * uTrace.z < .5 ? 0. : seen(X, h); if (k > 0.) k *= rtAlike(h, X - uCamPos, d, distance(P, uCamPos) + (i > 0 ? t : 0.) + h.t); bool top = i == 0 && share > .002 && h.mat >= 0 && (h.office & 32768) != 0 && h.n.y < -.5 && abs(X.y - uPlane.y) < .7; if (i == 0) { t = max(h.t, .02); if (h.inst >= 0) { uvec4 I, J; rtRead(uint(h.inst), int(uRtPar.y), I, J); goes = (I.z & 65536u) != 0u; } } // a car that drives (goes() in rt/index.js)
        if (top) { lamps = luma(rtDim(h.office & 32767, int(uPlane.z)) * tint); rtNoLamps = hash12(gl_FragCoord.xy + float(uFrame & 63) * 17.) < share; }
        l = k < 1. || top ? rtShade(h, q, d) * tint : vec3(0.); rtNoLamps = false; more = k < 1. && rtPane > h.t ? 1. - k : 0.; if (k > 0.) { vec3 e = lastAt(X); if (!top || (abs(h.ao * 255. - 254.) > .5 && luma(e) < 2.5 * luma(l))) l = mix(l, e, k); } // the last picture shows the lamps, too, and everything that things mirror
        q = X + h.n * .003; }
      else { vec4 e = farPano(d); vec3 s = skyRadianceHD(d); if (satin > 0.) { vec3 c = skyLit(d, textureLod(uEnv, d, 0.)); s = mix(s, c * (luma(s) / max(luma(c), 1e-9)), satin); } /* the filter in the sky is for its picture (SKY_LOOK): brushed steel shows no picture, with that colour it would be as blue as a screen. Its brightness stays, else the metal would outshine the sky beside it */ l = (s * (1. - e.a) + e.rgb) * tint; } // the disc of the sun is the business of the highlight in the uber shader
      L += W * (l - guess); if (i > 0 || uTrace.w < .5 || rtGlossR > .13 || max3(rtGlossF) * more < .02) break;
      W = rtGlossF * more; guess = rtGlossL; d = reflect(d, h.n); // without the width of the lobe: its noise would show in a screen, where nothing is averaged
    }
  }
  if (!(L.x + L.y + L.z >= 0.)) L = vec3(0.); L = min(L, vec3(6e4)); o = vec4(L * min(1., uTrace.x / max(luma(L), 1e-9)), goes ? -t : t); oTop = vec4(lamps);
}`;
