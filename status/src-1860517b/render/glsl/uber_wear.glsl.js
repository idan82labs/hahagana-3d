// Close-up realism of the uber shader: units of tiled sets shuffled so that no picture repeats, rounded edges, dust and grime in creases, smudges and everyday wear.
// Everything fades out with the distance at which a pixel can no longer show it. Strengths come from texel 7 of the material table (README.md "Material table").
import { snug } from '../../core/quality.js';

/** the noise tile of the pipeline, read from the free channel of the maps array: saves a texture unit. Paste after COMMON, before everything that calls blueNoise() */
export const MAP_NOISE = /* glsl */`
const vec2 MAP = vec2(${snug ? '384., 256.' : '768., 512.'}); // texels of a layer
uniform highp sampler2DArray uMapArr; // auxiliary maps (mat_maps.js); layer 0 = tileable noise: r broad fbm, g finer fbm, b puddle field, a cell noise; 6 grain, 7 undulation
float mapNoise(vec2 f, int ch) { ivec2 p = (ivec2(f) + ivec2(ch * 23, ch * 41)) & 63; return fract(texelFetch(uMapArr, ivec3(p, 5), 0).a + float(uFrame & 1023) * .61803398875 + float(ch) * .3819); }
vec2 mapNoise2(vec2 f) { ivec2 p = ivec2(f); return fract(vec2(texelFetch(uMapArr, ivec3(p & 63, 5), 0).a, texelFetch(uMapArr, ivec3((p + ivec2(23, 41)) & 63, 5), 0).a) + float(uFrame & 1023) * vec2(.75487766625, .56984029099)); }
#define blueNoise mapNoise
#define blueNoise2 mapNoise2
`;

/**
 * Texture sets come in two stages (mat_textures.js). Until all levels are there the layer number l in the material table carries a fraction: whole number + .1875 t, t 1 = only the levels from 128 px down .. 0 = everything.
 * The footprint of a pixel (dx, dy in tiles) then grows to at least the texels that are there; close to that limit it also becomes a circle, so that no kind of anisotropic filter reaches for a finer level.
 * What is far enough away does not change at all. A complete set costs one comparison
 */
export const ARRIVED = /* glsl */`
void arrived(float l, inout vec2 dx, inout vec2 dy) {
  float t = fract(l) * 5.3333; if (t < .003) return;
  float m = exp2(3. * t) * (1.06 / 1024.), a = dx.x * dx.x + dy.x * dy.x, b = dx.y * dx.y + dy.y * dy.y, q = dx.x * dx.y + dy.x * dy.y, h = .5 * (a + b), g = .5 * (a - b), s = sqrt(g * g + q * q), P = sqrt(h + s), Q = sqrt(max(h - s, 0.)); if (Q > 4. * m) return; // half axes of the ellipse
  P = max(P, m); Q = max(Q, m); float f = t * (1. - smoothstep(2., 4., Q / m)), i = pow(P, .6) * pow(Q, .4); vec2 v = s < 1e-12 || f > .999 ? vec2(1., 0.) : normalize(g > 0. ? vec2(g + s, q) : vec2(q, s - g));
  dx = v * mix(P, i, f); dy = vec2(-v.y, v.x) * mix(Q, i, f);
}
/** mesh cloth (set mesh_knit: 20 holes in a row of the tile, 32 % of it open): 1 = every hole is drawn, 0 = a mesh is less than 2.5 pixels wide */
float meshOpen(vec2 dx, vec2 dy) { return smoothstep(2.5, 4.5, .05 / sqrt(max(max(dot(dx, dx), dot(dy, dy)), 1e-12))); }
`;

/** the shuffling of equal units on its own, the phones use it too (lite.glsl.js) */
export const UNIT_UV = /* glsl */`
uniform vec4 uWear;
/** Sets that show equal units (tiles, slabs, boards): every unit of the world picks another unit of the picture, half of them turned round. uv in tiles; h = random numbers of the unit, f = position in the unit (-.5 .. .5).
    code = units along u + 64 * units along v + 4096 * mode; mode 0 grid, 1 half bond (odd rows shifted), 2 boards of any length along v, 3 quarter-turned carpet tiles, 4 half bond along v (counts: along, across), 5 half bond (even rows shifted) */
vec2 unitUv(vec2 uv, int code, out vec4 h, out vec2 f, out float turn) {
  int mode = code >> 12; vec2 N = vec2(code & 63, (code >> 6) & 63); if (mode == 4) uv = uv.yx;
  vec2 q = uv * N; float j = floor(q.y), odd = mode == 5 ? 1. : 0., bond = mode == 1 || mode >= 4 ? .5 : 0.; q.x += bond * mod(j + odd, 2.); vec2 id = vec2(floor(q.x), mode == 2 ? 0. : j);
  h = vec4(hash33(vec3(id, 3.7)), hash12(id + 17.3)); turn = h.x < .5 ? -1. : 1.; f = fract(q) - .5;
  vec2 s = floor(h.yz * N); float par = mod(id.x + id.y, 2.); if (N.x > 1.) s.x = floor(h.y * N.x * .5) * 2. + par; else s.y = floor(h.z * N.y * .5) * 2. + par; // counts are even: direct neighbours never show the same unit
  if (mode == 2) { f.y = 0.; return vec2((s.x + .5 + f.x * turn) / N.x, uv.y * turn + h.z * 7.); }
  if (mode == 3) s.y = mod(id.x + id.y + s.x, 2.); // the pile of a quarter-turned tile keeps its direction
  vec2 r = (s + .5 + f * turn - vec2(bond * mod(s.y + odd, 2.), 0.)) / N; return mode == 4 ? r.yx : r;
}
`;

export const UBER_WEAR = /* glsl */`${UNIT_UV}
#if QUALITY >= 2
#define EDGE_TAPS 4
#define CREASE_TAPS 4
#else
#define EDGE_TAPS 3
#define CREASE_TAPS 2
#endif
/** Looks at the prepass normals around this pixel, on discs that lie in the surface: r metres for convex edges, which are rounded (the returned vector is added to the normal, world space), 2 cm for creases, where dirt collects. px, py: world step per pixel */
vec3 edgeBend(vec3 px, vec3 py, vec3 Ng, float r, float pixel, out float edge, out float crease) {
  edge = crease = 0.; vec3 n0 = octDecode(texelFetch(uSceneNormal, ivec2(gl_FragCoord.xy), 0).rg), sum = vec3(0.); mat3 toWorld = transpose(mat3(viewMatrix)), M = basisFromNormal(Ng);
  float A = dot(px, px), B = dot(px, py), C = dot(py, py), D = max(A * C - B * B, 1e-18), a0 = float(uFrame & 1023) * 2.39996323, u0 = fract(float(uFrame & 1023) * .61803399 + .3), k = min(r / pixel, 1.); /* the same for all pixels of a frame: an edge stays a clean line, the average over the frames makes it soft */
  for (int i = 0; i < EDGE_TAPS + CREASE_TAPS; i++) {
    bool wide = i >= EDGE_TAPS; float R = wide ? .02 : r, a = a0 + float(i) * 3.883222, q = R * sqrt(wide ? (float(i - EDGE_TAPS) + u0) / float(CREASE_TAPS) : (float(i) + .7) / float(EDGE_TAPS)); vec3 w = (M[0] * cos(a) + M[1] * sin(a)) * q;
    vec2 g = vec2(dot(px, w), dot(py, w)), o = vec2(C * g.x - B * g.y, A * g.y - B * g.x) / D; float m = length(o); if (m < 1.05) o *= 1.05 / max(m, 1e-3); // from metres on the surface to pixels, at least the next one
    vec3 n = octDecode(texelFetch(uSceneNormal, clamp(ivec2(gl_FragCoord.xy + o), ivec2(0), ivec2(uResolution) - 1), 0).rg), d = n - n0; if (dot(d, d) < .02 || n.z < -.1) continue; // same face, or the empty background
    w = px * o.x + py * o.y; float l = length(w); if (l > R * 1.5 + pixel * 2.) continue; float c = dot(toWorld * d, w); if (wide) { if (c < -.05 * l) crease += 1.; } else if (c > .05 * l) { sum += toWorld * d; edge += 1.; } }
  edge = min(edge * 2. / float(EDGE_TAPS), 1.) * k; crease = min(crease * 2. / float(CREASE_TAPS), 1.) * min(.02 / pixel, 1.); return sum * (k / float(EDGE_TAPS));
}

float hand = 0., polish = 1.; // set by surface(): 1 where a hand takes hold (door handles, switches, call plates) · how far the material is glossy enough to show wipe marks
// uWear (declared above): x layer of the smudge set in uArhArr (-1: not loaded), y strength of all wear, z edge radius, w 1 = shuffle tiles
/** a building in use: uneven polish, wipe marks and hands on gloss, dust in corners and creases, scuffs above the floor, rubbed edges; outside also splashed bases and run-off. uv in metres, loc along the wall, h above the floor (outside above the plaza), in_ 1 = room side, occ = 1 - ambient occlusion */
void wear(inout vec3 alb, inout float rough, inout float coatRough, float coat, float metal, vec3 Ng, vec3 loc, float h, float in_, vec2 uv, vec2 dx, vec2 dy, vec4 mac, vec2 mac2, float occ, float edge, float crease, float k) {
  float up = smoothstep(.5, .85, Ng.y), side = 1. - smoothstep(.25, .6, abs(Ng.y)); bool floor_ = up > .5 && (in_ < .5 || h < .02);
  if (uWear.x > -.5 && polish > 0.) { // the smudge set is a roughness factor (g * 2, 1 = clean): wide mop arcs on floors, the size of hands on everything else
    float z = floor_ ? .37 : 1., blur = floor_ ? 3. * z : z; const mat2 R = mat2(.8829, .4695, -.4695, .8829); vec2 sx = R * dx * blur, sy = R * dy * blur; arrived(uWear.x, sx, sy); float g = min(textureGrad(uArhArr, vec3(R * uv * z, uWear.x), sx, sy).g * 2., 1.2), /* drops look like splashed paint: only their trace; on floors just a breath, sharp marks would pass for puddles */ a = k * polish * (in_ < .5 ? 1. - smoothstep(2., 2.6, h) : 1. - .7 * smoothstep(2., 2.6, h)) /* nobody reaches higher */ * (floor_ ? mix(.15, .3, in_) : mix(mix(.3, .5, smoothstep(.6, .9, h) * (1. - smoothstep(1.4, 1.9, h))), 1.25, hand)) * (1. - .75 * metal * (1. - .5 * hand)); // on metal the edge of every lamp would follow the marks
    rough *= mix(1., g, a); coatRough = min(coatRough * mix(1., g * g, a), 1.); alb += (g - 1.) * .012 * a * (1. - metal) * (1. - smoothstep(.02, .12, max3(alb))); } // grease and dust show as a light film on dark gloss
  if (hand > 0.) { // touched every day: the paint is a little darker and rubbed smooth, finger marks lie close together (four layers of the smudge set, a finger keeps its size). They dull gloss and shine on satin paint
    float f = hand * k * (.5 + mac2.g) * (1. - metal), m = 0.; alb *= 1. - .07 * f * smoothstep(.08, .5, max3(alb)); rough *= 1. - .1 * f;
    if (uWear.x > -.5) { vec2 sx = dx, sy = dy; arrived(uWear.x, sx, sy); for (float i = 0.; i < 4.; i++) m = max(m, smoothstep(1.06, 1.34, textureGrad(uArhArr, vec3(uv.yx * vec2(1., -1.) + vec2(.31, .173) * i, uWear.x), sx.yx * vec2(1., -1.), sy.yx * vec2(1., -1.)).g * 2.)); }
    m *= hand * k; rough = mix(rough, mix(.2, rough * .75, smoothstep(.12, .3, rough)), m * .7); coatRough = mix(coatRough, max(coatRough, .2), m * .7); alb += m * .012 * (1. - metal) * (1. - smoothstep(.02, .12, max3(alb))); }
  rough *= 1. + ((mac.r - .5) * .26 + (mac2.r - .5) * .2) * k * (.35 + .65 * up);
  float n = mac2.g, dirt = smoothstep(mix(.12, .3, in_), mix(.6, .85, in_), occ) * (.25 + .9 * n) * mix(.5, 1., up); vec3 dust = mix(vec3(.15, .128, .105), vec3(.25, .23, .205), in_);
  crease *= smoothstep(.1, .35, occ) * (1. - .85 * metal * in_); /* a silhouette in front of something far away is no crease; steel in rooms is wiped, a brown line on it would pass for rust */ dirt = max(dirt * mix(.55, .14, in_), crease * mix(.8, .3, in_) * (.35 + .9 * n) * mix(1., .35, side * smoothstep(.05, .4, h) * in_)) * step(-.5, Ng.y) * (1. - .9 * in_ * up * smoothstep(.02, .08, h)); /* table tops and shelves are wiped, a film around everything that stands on them would eat its contact shadow */
  #ifndef INSTANCED
  if (side > 0.) { float s = max(dot(loc.xz, normalize(vec2(-Ng.z, Ng.x) + 1e-5)), -1e5); // s runs along the wall
    if (in_ > .5) dirt = max(dirt, side * .11 * (1. - smoothstep(.01, .17, h)) * smoothstep(.35, .8, texture(uMapArr, vec3(s * .55, h * 9., 0.)).g)); // scuffs of shoes and brooms: long and level
    else if (h < .52) { float low = texture(uMapArr, vec3(s * 1.3, h * 1.3 + .4, 0.)).g, mid = texture(uMapArr, vec3(s * 4.7 + .3, h * 4.7, 0.)).g, fall = 1. - smoothstep(0., 1., h / (.22 + .3 * low)); dirt = max(dirt, side * .3 * fall * fall * (.45 + .75 * mid * mid)); } // splashing rain: a film of dust that thins out upwards, higher in some places
    if (in_ < .5) { float run = texture(uMapArr, vec3(s * .9, h * .05 + .3, 0.)).g; alb *= 1. - .1 * k * side * smoothstep(.45, .95, run) * (1. - metal) * (1. - .75 * polish); } }  // water runs down in stripes; smooth coated sheets are washed evenly
  #endif
  dirt = min(dirt * k, .7); alb = mix(alb, mix(alb * .35 + dust * .55, alb * .6 + dust * .16, in_), dirt); /* rooms are cleaned: light surfaces get a little darker in the corners, dark ones hardly lighter */ rough = mix(rough, .92, dirt * .8);
  float rub = edge * k * (.35 + .8 * smoothstep(.3, .75, n)); alb = mix(alb, min(alb * 1.22 + .012, vec3(.9)), rub * .55 * (1. - metal)); rough *= 1. - .18 * rub;
}
`;
