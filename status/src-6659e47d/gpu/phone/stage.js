// The traced picture on a phone. Light is traced and smoothed at half the size of the screen; haze and far view are added there, and then the fine detail that the drawn picture has at full size is put back:
// final = traced (enlarged) x (drawn / drawn (made small and enlarged again)) ^ slope. The slope is the local relation of the two small pictures: 1 where the drawn detail is also in the traced light (textures, joints, bars), near 0 where
// the traced picture shows something else than the drawn one (mirror images, shadows) - there it stays as it is.
// Few paths leave noise, and the drawn picture has none, so the relation of the two is what gets smoothed:
//   edges and thin things (leaves, legs of chairs, `edge`): one path hits the leaf, the next one misses it, and the drawn picture knows both better. There it stays, as much brighter or darker as the surfaces around have become
//   coarse (`ratio`, `fill`, `even`): over some 60 pixels on the same plane, only where the difference is no more than chance explains; how much that is, every place says itself: by how much it has changed since the sweep before
//   fine (`noise`, `keep`, `calm`): so much of what differs from the coarse relation is taken away as that change explains (Wiener's filter); what is certain stays: shadows, mirror images, light that the drawn picture does not know
// With every sweep more of the traced picture is let through, in the end nearly all of it.
//   createStageLite(ctx) -> { size, capture, far, compose, show, meter, hand, passes, release, dispose }
import * as THREE from 'three';
import { G } from '../../render/globals.js';
import { COMMON } from '../../render/glsl/common.glsl.js';
import { SKY } from '../../render/sky.js';
import { pass, draw, guard, target2D } from '../../render/sky/gpu.js';

const HEAD = 'precision highp float; precision highp sampler2D; in vec2 vUv; layout(location=0) out vec4 o;', TENT = 'vec2 sum_(vec2 t) { t = clamp(t, -1., 1.); return mix(.5 * (1. + t) * (1. + t), 1. - .5 * (1. - t) * (1. - t), step(0., t)); } float tent(ivec2 p, vec2 x, vec2 s) { vec2 a = vec2(p) - x, w = sum_((a + 1.) / (.8 * s)) - sum_(a / (.8 * s)); return w.x * w.y; }'; // the filter of the traced picture, 1.6 of its pixels wide: its share that falls into pixel p of a larger one. x: middle, s: pixels per pixel
const METER = /* wgsl */ `
@group(0) @binding(0) var drawn: texture_2d<f32>;
@group(0) @binding(1) var traced: texture_2d<f32>;
@group(0) @binding(2) var<storage, read_write> o: array<vec4f>;
@group(0) @binding(3) var<uniform> U: vec4f; // exposure, stops from one trial to the next
fn shown(c: vec3f, k: f32) -> vec3f { return pow(1.0 - exp(-1.2 * k * max(c, vec3f(0.0))), vec3f(0.4545)); }
@compute @workgroup_size(4, 4) fn meter(@builtin(global_invocation_id) id: vec3u) { // 16 x 16 tiles: how bright they look, drawn, then traced with nine exposures
  if (id.x >= 16u || id.y >= 16u) { return; } let n = vec2f(textureDimensions(drawn)); var a = vec4f(0.0); var b: array<vec3f, 9>;
  for (var i = 0u; i < 144u; i++) {
    let p = vec2i((vec2f(id.xy) + (vec2f(f32(i % 12u), f32(i / 12u)) + 0.5) / 12.0) / 16.0 * n); let t = textureLoad(traced, p, 0).rgb; a += vec4f(shown(textureLoad(drawn, p, 0).rgb, U.x), select(0.0, 1.0, all(abs(t) < vec3f(1e30))));
    for (var j = 0u; j < 9u; j++) { b[j] += shown(t, U.x * exp2((f32(j) - 4.0) * U.y)); }
  }
  let at = (id.y * 16u + id.x) * 10u; o[at] = a / 144.0; for (var j = 0u; j < 9u; j++) { o[at + 1u + j] = vec4f(b[j] / 144.0, 0.0); }
}`;

export function createStageLite(ctx) {
  const { renderer, wg } = ctx, u = v => ({ value: v }), V4 = () => u(new THREE.Vector4()), size = V4(); // size: full width and height, those of the small pictures
  /** 1 / depth of a pixel of the screen (along the view axis: linear on every plane), 0 = sky */ const DEPTH = 'float depth(ivec2 p) { return max(texelFetch(uSceneDepth, ivec2((vec2(p) + .5) / uSize.xy * vec2(textureSize(uSceneDepth, 0))), 0).r * uZ.z + uZ.w, 0.); }';
  const small = pass('pt:small', `${COMMON} uniform sampler2D uTex; uniform vec4 uSize; layout(location=0) out vec4 o; ${TENT} ${DEPTH} // drawn picture -> half; a: 1 / depth of what covers most of the pixel, 0 = sky
void main() {
  vec2 s = uSize.xy / uSize.zw, x = gl_FragCoord.xy * s; ivec2 q = ivec2(floor(x - .5)) - 1, m = ivec2(uSize.xy) - 1; vec4 a = vec4(0.); float near = 0., n = 0., far = 0.;
  for (int j = 0; j < 4; j++) for (int i = 0; i < 4; i++) { ivec2 p = q + ivec2(i, j); float w = tent(p, x, s); p = clamp(p, ivec2(0), m); a += vec4(min(texelFetch(uTex, p, 0).rgb, vec3(6e4)), 1.) * w; if (w > .02) near = max(near, depth(p)); }
  for (int j = 0; j < 4; j++) for (int i = 0; i < 4; i++) { ivec2 p = q + ivec2(i, j); float w = tent(p, x, s), z = depth(clamp(p, ivec2(0), m)); if (w <= .02) continue; if (z >= .97 * near) n += w; else far = max(far, z); }
  o = vec4(a.rgb / max(a.a, 1e-6), n >= .5 * a.a ? near : far);
}`, { ...G, uTex: u(null), uSize: size });
  const far = pass('pt:afar', `${HEAD} uniform sampler2D uTex; uniform vec4 uSize, uJit; ${TENT} // one shifted picture of the far view, sums; a: weights
void main() {
  vec2 n = vec2(textureSize(uTex, 0)), s = n / uSize.zw, x = gl_FragCoord.xy * s + uJit.xy; ivec2 q = ivec2(floor(x - .5)) - 1, m = ivec2(n) - 1; o = vec4(0.); for (int j = 0; j < 4; j++) for (int i = 0; i < 4; i++) { ivec2 p = q + ivec2(i, j); float w = tent(p, x, s); o += vec4(min(texelFetch(uTex, clamp(p, ivec2(0), m), 0).rgb, vec3(2e3)), 1.) * w; }
}`, { uTex: u(null), uSize: size, uJit: V4() }, { blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor, blendEquation: THREE.AddEquation });
  const base = pass('pt:base', `${COMMON}${SKY} uniform sampler2D uPic, uFar, uSmall; uniform vec4 uSize, uHave; layout(location=0) out vec4 o; // traced light with haze, far view behind it. uHave: is there a far view, gain
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy); vec4 t = texelFetch(uPic, p, 0); float inv = texelFetch(uSmall, p, 0).a, k = 1. - clamp(t.a, 0., 1.); vec3 c = t.rgb;
  if (inv > 0. && inv < .05) { vec3 w = uCamPos + (worldFromDepth(gl_FragCoord.xy / uSize.zw, .5) - uCamPos) * ((.5 * uZ.z + uZ.w) / inv), h = applyAerial(vec3(0.), w); c = c * (applyAerial(vec3(1.), w) - h) + h * k; }
  if (uHave.x > .5) { vec4 f = texelFetch(uFar, p, 0); c += t.a * f.rgb / max(f.a, 1e-6); } o = vec4(min(max(c * uHave.y, vec3(0.)), vec3(6e4)), 1.);
}`, { ...G, uPic: u(null), uFar: u(null), uSmall: u(null), uSize: size, uHave: V4() });
  const slope = pass('pt:slope', `${HEAD} uniform sampler2D uBase, uSmall; uniform vec4 uHave; // how far does the traced light follow the drawn one around here? Straight line through 5 x 5 pixels, in stops; without contrast: 1
float L(vec3 c) { return log2(dot(max(c, vec3(0.)), vec3(.2126, .7152, .0722)) + uHave.z); }
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy), m = textureSize(uBase, 0) - 1; float n = 0.; vec2 a = vec2(0.); vec3 b = vec3(0.);
  for (int j = -2; j <= 2; j++) for (int i = -2; i <= 2; i++) { ivec2 q = clamp(p + ivec2(i, j), ivec2(0), m); float w = exp(-.35 * float(i * i + j * j)); vec2 v = vec2(L(texelFetch(uSmall, q, 0).rgb), L(texelFetch(uBase, q, 0).rgb)); n += w; a += v * w; b += vec3(v.x * v.x, v.x * v.y, v.y * v.y) * w; }
  a /= n; b /= n; float vx = max(b.x - a.x * a.x, 0.), xy = b.y - a.x * a.y; o = vec4(clamp((xy + .01) / (vx + .01), 0., 1.2), 0., 0., 1.);
}`, { uBase: u(null), uSmall: u(null), uHave: V4() });
  /** is something with this 1 / depth on the same side of an edge? */ const NEAR = 'float side(float z, float c) { return z > 0. ? exp(-60. * abs(z - c) / c) : 0.; }';
  const edge = pass('pt:edge', `${COMMON} uniform sampler2D uSmall; uniform vec4 uSize; layout(location=0) out vec4 o; ${DEPTH} // once per picture: 1 where a surface goes on in all directions for three pixels, near 0 at edges, on thin things and where a pixel shows two things. On a plane 1 / depth is linear
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy), m = textureSize(uSmall, 0) - 1, M = ivec2(uSize.xy) - 1; float c = texelFetch(uSmall, p, 0).a, a = 0.; if (c <= 0.) { o = vec4(0.); return; }
  for (int k = 1; k <= 3; k++) for (int j = 0; j < 4; j++) { ivec2 d = k * (j == 0 ? ivec2(1, 0) : j == 1 ? ivec2(0, 1) : j == 2 ? ivec2(1, 1) : ivec2(1, -1)), l = p - d, r = p + d; if (any(lessThan(min(l, r), ivec2(0))) || any(greaterThan(max(l, r), m))) continue; a = max(a, abs(texelFetch(uSmall, l, 0).a + texelFetch(uSmall, r, 0).a - 2. * c) / (c * float(k))); }
  ivec2 q = ivec2(floor(gl_FragCoord.xy * uSize.xy / uSize.zw - .5)) - 1; vec4 r1 = vec4(0.), r2 = r1; // the four by four pixels of the screen behind this one
  for (int j = 0; j < 4; j++) { vec4 r = vec4(depth(clamp(q + ivec2(0, j), ivec2(0), M)), depth(clamp(q + ivec2(1, j), ivec2(0), M)), depth(clamp(q + ivec2(2, j), ivec2(0), M)), depth(clamp(q + ivec2(3, j), ivec2(0), M))), v = abs(r1 - 2. * r2 + r); if (j > 1) a = max(a, max(max(v.x, v.y), max(v.z, v.w)) / c); if (j == 1 || j == 2) a = max(a, max(abs(r.x - 2. * r.y + r.z), abs(r.y - 2. * r.z + r.w)) / c); r1 = r2; r2 = r; }
  a /= .03; a *= a; o = vec4(1. / (1. + a * a), 0., 0., 1.);
}`, { ...G, uSmall: u(null), uSize: size });
  const place = pass('pt:place', `${HEAD} uniform sampler2D uSmall, uEdge; ${NEAR} // once per picture, a quarter of the size: 1 / depth of the pixel that can be trusted most; how much the pixels on its side can be trusted
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy) * 2, m = textureSize(uSmall, 0) - 1; vec4 z, s; for (int k = 0; k < 4; k++) { ivec2 q = min(p + ivec2(k & 1, k >> 1), m); z[k] = texelFetch(uSmall, q, 0).a; s[k] = texelFetch(uEdge, q, 0).r; }
  float c = 0., b = -1.; for (int k = 0; k < 4; k++) { float v = z[k] > 0. ? s[k] + 1e-3 + 1e-6 * z[k] : -1.; if (v > b) { b = v; c = z[k]; } } float t = 0.; if (c > 0.) for (int k = 0; k < 4; k++) t += .25 * side(z[k], c) * max(s[k], .002); o = vec4(c, t, 0., 1.);
}`, { uSmall: u(null), uEdge: u(null) });
  /** traced against drawn, in stops */ const LUM = 'float R(ivec2 q) { return dot(log2((max(texelFetch(uBase, q, 0).rgb, vec3(0.)) + uHave.z) / (max(texelFetch(uSmall, q, 0).rgb, vec3(0.)) + uHave.z)), vec3(.3, .5, .2)); }';
  const ratio = pass('pt:ratio', `${HEAD} uniform sampler2D uBase, uSmall, uEdge, uPlace, uLast; uniform vec4 uHave; ${NEAR} ${LUM} // a quarter of the size: traced / drawn in stops; a: how much it has changed since the last sweep, square (uHave.w: what the exposure has changed). Means are linear ones: those of logarithms of noisy numbers are too small
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy), m = textureSize(uBase, 0) - 1; float c = texelFetch(uPlace, p, 0).r, n = 0., e = 0., t = 0.; if (c <= 0.) { o = vec4(0.); return; } vec3 s = vec3(0.);
  for (int k = 0; k < 4; k++) { ivec2 q = min(p * 2 + ivec2(k & 1, k >> 1), m); vec4 d = texelFetch(uSmall, q, 0); float w = side(d.a, c) * max(texelFetch(uEdge, q, 0).r, .002); t += w; e += w * (R(q) - texelFetch(uLast, q, 0).r - uHave.w);
    w *= dot(d.rgb, vec3(.2126, .7152, .0722)) + uHave.z; n += w; s += min((max(texelFetch(uBase, q, 0).rgb, vec3(0.)) + uHave.z) / (max(d.rgb, vec3(0.)) + uHave.z), vec3(64.)) * w; }
  e /= t; o = vec4(log2(max(s / n, vec3(1e-3))), min(e * e, 100.));
}`, { uBase: u(null), uSmall: u(null), uEdge: u(null), uPlace: u(null), uLast: u(null), uHave: V4() });
  const PLANE = `vec2 plane(ivec2 p, ivec2 m, int e, float c) { // how 1 / depth changes on the plane that is seen here: the flatter of both sides
  vec4 l = vec4(texelFetch(uPlace, max(p - ivec2(e, 0), ivec2(0)), 0).r, texelFetch(uPlace, min(p + ivec2(e, 0), m), 0).r, texelFetch(uPlace, max(p - ivec2(0, e), ivec2(0)), 0).r, texelFetch(uPlace, min(p + ivec2(0, e), m), 0).r) - c;
  vec2 g = vec2(abs(l.x) < abs(l.y) ? -l.x : l.y, abs(l.z) < abs(l.w) ? -l.z : l.w); if (p.x < e) g.x = l.y; if (p.y < e) g.y = l.w; if (p.x > m.x - e) g.x = -l.x; if (p.y > m.y - e) g.y = -l.z; return g; }`;
  const fill = pass('pt:fill', `${HEAD} uniform sampler2D uTex, uPlace; uniform vec4 uHow; // edges and thin things get the relation from what can be trusted around them (nothing there: as drawn); a: variance of the coarse relation. uHow.x: variance of this picture against that of its difference from the last one
${PLANE}
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy), m = textureSize(uTex, 0) - 1; vec2 c = texelFetch(uPlace, p, 0).rg; if (c.r <= 0.) { o = vec4(0.); return; } vec2 g = plane(p, m, 1, c.r); vec4 s = vec4(0.); float n = 0.;
  for (int j = -2; j <= 2; j++) for (int i = -2; i <= 2; i++) { ivec2 d = ivec2(i, j), q = p + d; if (any(lessThan(q, ivec2(0))) || any(greaterThan(q, m))) continue; vec2 z = texelFetch(uPlace, q, 0).rg; if (z.r <= 0.) continue; float w = exp(-.2 * float(i * i + j * j)) * (exp(-60. * abs(z.r - c.r - dot(g, vec2(d))) / c.r) + .01) * z.g; s += texelFetch(uTex, q, 0) * w; n += w; }
  s /= max(n, 1e-9); o = vec4(c.g > .5 ? texelFetch(uTex, p, 0).rgb : s.rgb * min(1., n * 20.), uHow.x * s.a);
}`, { uTex: u(null), uPlace: u(null), uHow: V4() });
  const even = pass('pt:even', `${HEAD} uniform sampler2D uTex, uPlace; uniform vec4 uHow; // one step of a wide filter for both. uHow: distance of the taps, how many times what chance explains is still smoothed, 1 = the last step: what remains uncertain is drawn towards 0 (as drawn)
${PLANE}
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy), m = textureSize(uTex, 0) - 1; int e = int(uHow.x); float c = texelFetch(uPlace, p, 0).r; if (c <= 0.) { o = vec4(0.); return; } vec2 g = plane(p, m, e, c); vec4 a = texelFetch(uTex, p, 0), s = vec4(exp2(a.rgb), a.a); float n = 1.;
  for (int j = -2; j <= 2; j++) for (int i = -2; i <= 2; i++) {
    ivec2 d = ivec2(i, j), q = p + d * e; if ((i == 0 && j == 0) || any(lessThan(q, ivec2(0))) || any(greaterThan(q, m))) continue; float z = texelFetch(uPlace, q, 0).r; if (z <= 0.) continue; vec4 t = texelFetch(uTex, q, 0);
    float x = dot(t.rgb - a.rgb, vec3(.3, .5, .2)); x = x * x / (uHow.y * uHow.y * (a.a + t.a) + 9e-4); float w = exp(-.4 * float(i * i + j * j) - 60. * abs(z - c - dot(g, vec2(d))) / c) / (1. + x * x); s += vec4(exp2(t.rgb) * w, t.a * w * w); n += w; }
  o = vec4(log2(s.rgb / n), min(a.a, 1.5 * s.a / (n * n))); if (uHow.z > .5) o.rgb *= .25 / (.25 + o.a); // noise of neighbours is related: it falls more slowly than that of independent numbers
}`, { uTex: u(null), uPlace: u(null), uHow: V4() });
  const last = pass('pt:last', `${HEAD} uniform sampler2D uBase, uSmall; uniform vec4 uHave; ${LUM}
void main() { o = vec4(clamp(R(ivec2(gl_FragCoord.xy)), -9., 9.), 0., 0., 1.); }`, { uBase: u(null), uSmall: u(null), uHave: V4() });
  const noise = pass('pt:noise', `${HEAD} uniform sampler2D uBase, uSmall, uEdge, uPlace, uLast, uEven; uniform vec4 uHave; ${NEAR} ${LUM} // a quarter of the size: squares of what differs from the coarse relation, and of how much it has changed since the last sweep
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy), m = textureSize(uBase, 0) - 1; float c = texelFetch(uPlace, p, 0).r, f = dot(texelFetch(uEven, p, 0).rgb, vec3(.3, .5, .2)), n = 0.; o = vec4(0.); if (c <= 0.) return; vec2 s = vec2(0.);
  for (int k = 0; k < 4; k++) { ivec2 q = min(p * 2 + ivec2(k & 1, k >> 1), m); float w = side(texelFetch(uSmall, q, 0).a, c) * max(texelFetch(uEdge, q, 0).r, .002), r = R(q); vec2 v = vec2(r - f, r - texelFetch(uLast, q, 0).r - uHave.w); s += min(v * v, vec2(100.)) * w; n += w; } o = vec4(s / n, 0., 1.);
}`, { uBase: u(null), uSmall: u(null), uEdge: u(null), uPlace: u(null), uLast: u(null), uEven: u(null), uHave: V4() });
  const keep = pass('pt:keep', `${HEAD} uniform sampler2D uTex, uEven, uPlace; uniform vec4 uHow; // coarse relation, and in a the share of the fine differences that stays. uHow.x: as in fill, y: how much is taken for noise
${PLANE}
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy), m = textureSize(uTex, 0) - 1; float c = texelFetch(uPlace, p, 0).r; if (c <= 0.) { o = vec4(0., 0., 0., 1.); return; } vec2 g = plane(p, m, 1, c), s = vec2(0.); float n = 0.;
  for (int j = -2; j <= 2; j++) for (int i = -2; i <= 2; i++) { ivec2 d = ivec2(i, j), q = p + d; if (any(lessThan(q, ivec2(0))) || any(greaterThan(q, m))) continue; vec2 z = texelFetch(uPlace, q, 0).rg; if (z.r <= 0.) continue; float w = exp(-.3 * float(i * i + j * j)) * (exp(-60. * abs(z.r - c - dot(g, vec2(d))) / c) + .02) * z.g; s += texelFetch(uTex, q, 0).rg * w; n += w; }
  s /= max(n, 1e-9); o = vec4(texelFetch(uEven, p, 0).rgb, pow(clamp(1. - uHow.y * uHow.x * s.y / (s.x + 1e-4), 0., 1.), 1.5));
}`, { uTex: u(null), uEven: u(null), uPlace: u(null), uHow: V4() });
  const calm = pass('pt:calm', `${HEAD} uniform sampler2D uBase, uSmall, uEdge, uKeep, uPlace; uniform vec4 uHave; // the traced picture without what is chance
vec3 D(ivec2 q) { return log2(max(texelFetch(uSmall, q, 0).rgb, vec3(0.)) + uHave.z); }
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy), m = textureSize(uPlace, 0) - 1; vec4 b = texelFetch(uBase, p, 0); float z = texelFetch(uSmall, p, 0).a, e = texelFetch(uEdge, p, 0).r; if (z <= 0.) { o = b; return; }
  vec2 x = (vec2(p) + .5) * .5 - .5, f = fract(x); ivec2 q = ivec2(floor(x)); vec4 t = vec4(0.); float n = 0.; // the coarse relation is looked up on this side of an edge alone; where the four around are all on the other side, from sixteen
  for (int k = 0; k < 4; k++) { ivec2 c = ivec2(k & 1, k >> 1), a = clamp(q + c, ivec2(0), m); float h = texelFetch(uPlace, a, 0).r, w = (c.x == 1 ? f.x : 1. - f.x) * (c.y == 1 ? f.y : 1. - f.y) * (h > 0. ? exp(-40. * abs(h - z) / z) : 0.); t += texelFetch(uKeep, a, 0) * w; n += w; }
  if (n < .1) { t = vec4(0.); n = 1e-6; for (int j = -1; j < 3; j++) for (int i = -1; i < 3; i++) { ivec2 a = q + ivec2(i, j); if (any(lessThan(a, ivec2(0))) || any(greaterThan(a, m))) continue; float h = texelFetch(uPlace, a, 0).r; vec2 d = vec2(i, j) - f; float w = exp(-.5 * dot(d, d) - (h > 0. ? 40. * abs(h - z) / z : 9.)); t += texelFetch(uKeep, a, 0) * w; n += w; } }
  t /= n; vec3 d = D(p), r = log2(max(b.rgb, vec3(0.)) + uHave.z) - d, v = d + t.rgb + (r - t.rgb) * t.a * e;
  if (e < .9) { // a pixel at an edge stays between what the surfaces around it have become, as far as it was between them before: no bright seams
    vec3 lo = vec3(1e3), hi = -lo, l = lo, h = hi; m = textureSize(uSmall, 0) - 1;
    for (int k = 0; k < 16; k++) { float a = float(k & 7) * .785398163, y = k < 8 ? 3. : 4.24; ivec2 g = p + ivec2(round(vec2(cos(a), sin(a)) * y)); if (any(lessThan(g, ivec2(0))) || any(greaterThan(g, m)) || texelFetch(uEdge, g, 0).r < .5 || abs(texelFetch(uPlace, g / 2, 0).r / texelFetch(uSmall, g, 0).a - 1.) > .03) continue; vec3 w = D(g), k2 = w + texelFetch(uKeep, g / 2, 0).rgb; l = min(l, w); h = max(h, w); lo = min(lo, k2); hi = max(hi, k2); }
    if (hi.x > -999.) v = mix(clamp(v, lo + min(d - l, vec3(0.)), hi + max(d - h, vec3(0.))), v, e);
  }
  o = vec4(max(exp2(v) - uHave.z, vec3(0.)), 1.);
}`, { uBase: u(null), uSmall: u(null), uEdge: u(null), uKeep: u(null), uPlace: u(null), uHave: V4() });
  const full = pass('pt:full', `${HEAD} uniform sampler2D uTex, uBase, uSmall, uSlope; uniform vec4 uSize, uHave; // the picture on the screen, laid over the one before. uHave: x with this share, y most stops of detail, z what counts as dark, w detail
vec3 P(vec3 c) { return log2(max(c, vec3(0.)) + uHave.z); }
/** cubic between 12 texels, in stops, never outside of what the four around it have */
vec3 big(sampler2D t, vec2 x) {
  vec2 p = x - .5, f = fract(p), g = 1. - f; ivec2 q = ivec2(floor(p)), m = textureSize(t, 0) - 1; const float A = -.5; vec2 w0 = A * f * g * g, w1 = ((A + 2.) * f - (A + 3.)) * f * f + 1., w2 = ((A + 2.) * g - (A + 3.)) * g * g + 1., w3 = A * g * f * f;
  #define F(i, j) P(texelFetch(t, clamp(q + ivec2(i, j), ivec2(0), m), 0).rgb)
  vec3 a = F(0, 0), b = F(1, 0), c = F(0, 1), d = F(1, 1), s = (a * w1.x + b * w2.x) * w1.y + (c * w1.x + d * w2.x) * w2.y;
  s += (F(0, -1) * w1.x + F(1, -1) * w2.x) * w0.y + (F(0, 2) * w1.x + F(1, 2) * w2.x) * w3.y + (F(-1, 0) * w1.y + F(-1, 1) * w2.y) * w0.x + (F(2, 0) * w1.y + F(2, 1) * w2.y) * w3.x;
  s /= 1. - (w0.x + w3.x) * (w0.y + w3.y); vec3 lo = min(min(a, b), min(c, d)), hi = max(max(a, b), max(c, d)), r = (hi - lo) * .2; return clamp(s, lo - r, hi + r);
}
void main() {
  vec3 r = texelFetch(uTex, ivec2(gl_FragCoord.xy), 0).rgb; vec2 x = gl_FragCoord.xy * uSize.zw / uSize.xy; vec3 b = big(uBase, x); if (uHave.w > 0.) b += clamp(P(r) - big(uSmall, x), -uHave.y, uHave.y) * textureLod(uSlope, x / uSize.zw, 0.).r * uHave.w;
  o = vec4(max(exp2(b) - uHave.z, vec3(0.)), uHave.x);
}`, { uTex: u(null), uBase: u(null), uSmall: u(null), uSlope: u(null), uSize: size, uHave: V4() }, { blending: THREE.CustomBlending, blendSrc: THREE.SrcAlphaFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendEquation: THREE.AddEquation });
  const hand = pass('pt:hand', `${HEAD} uniform sampler2D uTex; uniform float uN; void main() { o = vec4(texelFetch(uTex, ivec2(gl_FragCoord.xy), 0).rgb, uN); } // the traced picture as what the resolve remembers, for so many frames`, { uTex: u(null), uN: u(6) });
  let W = 0, H = 0, w = 0, h = 0, T = null, shots = 0, meters = null, known = 0 /* the gain with which the sweep before this one has been seen, 0: there is none */, seenAs = 1; const seen = new THREE.ExternalTexture(null), run = (m, to) => { m.uniformsNeedUpdate = true; guard(renderer, () => draw(renderer, m, to)); }; seen.name = 'traced';
  const self = { /** to be compiled ahead */ passes: [small, edge, place, far, base, ratio, fill, even, last, noise, keep, calm, slope, full, hand], get bytes() { return T ? w * h * 38 + T.even.width * T.even.height * 28 : 0; }, get small() { return T?.small; }, get base() { return T?.base; }, get slope() { return T?.slope; }, get kept() { return T?.keep; }, /** for tests */ get all() { return T; }, get calm() { return T?.calm; }, get shots() { return shots; },
    /** full: size of the screen, part: that of the traced picture */
    size(fw, fh, pw, ph) { if (T && W === fw && H === fh && w === pw && h === ph) return; self.release(); W = fw; H = fh; w = pw; h = ph; size.value.set(W, H, w, h); const one = { format: THREE.RedFormat }; T = { small: target2D(w, h), far: target2D(w, h), base: target2D(w, h), calm: target2D(w, h), slope: target2D(w, h, one), last: target2D(w, h, one), edge: target2D(w, h, one), place: target2D(Math.ceil(w / 2), Math.ceil(h / 2), { format: THREE.RGFormat }), ...Object.fromEntries(['part', 'even', 'keep'].map(k => [k, target2D(Math.ceil(w / 2), Math.ceil(h / 2))])) }; for (const k in T) T[k].texture.name = 'pt ' + k; },
    /** the drawn picture at rest; its depth has to be still there */
    capture(drawn) { small.uniforms.uTex.value = drawn; run(small, T.small); self.places(); shots = 0; known = 0; guard(renderer, () => { renderer.setRenderTarget(T.far); renderer.setClearColor(0, 0); renderer.clear(true, false, false); }); },
    /** what the depths say about edges and thin things */ places() { edge.uniforms.uSmall.value = place.uniforms.uSmall.value = T.small.texture; run(edge, T.edge); place.uniforms.uEdge.value = T.edge.texture; run(place, T.place); },
    /** one more picture of the far view, shifted by x, y pixels (pipeline.far) */
    far(tex, x, y) { far.uniforms.uTex.value = tex; far.uniforms.uJit.value.set(x, y, 0, 0); run(far, T.far); shots++; },
    /** a sweep is finished: one step after the other (a few per frame). traced: GPUTexture, first row at the bottom; dark: radiance that counts as black (kilonits), gain: how the camera exposes it, against the drawn one, paths: per pixel so
     *  far, change: variance of this picture against that of its difference from the last one (noiseOf), again: the same sweep once more, only: it is not going to be shown */
    *compose(traced, { gain = 1, dark, paths = 16, change = .5, firm = 1.4, again = false, only = false }) {
      const from = (m, o) => { for (const k in o) m.uniforms[k].value = o[k]; return m; }, B = T.base.texture, D = T.small.texture, E = T.edge.texture, Z = T.place.texture; for (const m of [ratio, last, noise, calm, slope]) m.uniforms.uHave.value.z = dark;
      const before = () => { run(from(last, { uBase: B, uSmall: D }), T.last); known = seenAs; }; if (!again && known) before(); // what stands there is the sweep before
      seen.sourceTexture = wg.layer.adopt(traced); base.uniforms.uHave.value.set(shots ? 1 : 0, gain, 0, 0); run(from(base, { uPic: seen, uFar: T.far.texture, uSmall: D }), T.base); seenAs = gain; if (!only && !again && !known) before(); /* nothing to compare with: everything is let through */ known ||= gain; ratio.uniforms.uHave.value.w = noise.uniforms.uHave.value.w = Math.log2(gain / known); yield; if (only) return;
      const step = (a, b, n, z = 0) => { even.uniforms.uTex.value = a.texture; even.uniforms.uPlace.value = Z; even.uniforms.uHow.value.set(n, 2, z, 0); run(even, b); };
      run(from(ratio, { uBase: B, uSmall: D, uEdge: E, uPlace: Z, uLast: T.last.texture }), T.part); fill.uniforms.uHow.value.x = change; run(from(fill, { uTex: T.part.texture, uPlace: Z }), T.keep); yield; step(T.keep, T.part, 1); step(T.part, T.even, 2); yield; step(T.even, T.part, 4); step(T.part, T.even, 8); yield; step(T.even, T.part, 16, 1);
      run(from(noise, { uBase: B, uSmall: D, uEdge: E, uPlace: Z, uLast: T.last.texture, uEven: T.part.texture }), T.even); keep.uniforms.uHow.value.set(change, firm, 0, 0); run(from(keep, { uTex: T.even.texture, uEven: T.part.texture, uPlace: Z }), T.keep); yield;
      run(from(calm, { uBase: B, uSmall: D, uEdge: E, uKeep: T.keep.texture, uPlace: Z }), T.calm); yield; run(from(slope, { uBase: T.calm.texture, uSmall: D }), T.slope);
    },
    /** lays the picture with the share a over what is in `to` */
    show(drawn, to, { a = 1, dark, detail = 1, most = 3 }) { const f = full.uniforms; f.uTex.value = drawn; f.uBase.value = T.calm.texture; f.uSmall.value = T.small.texture; f.uSlope.value = T.slope.texture; f.uHave.value.set(a, most, dark, detail); run(full, to); return to; },
    /** what is on the screen becomes the history of the resolve: the drawn picture takes over from it within some frames */
    hand(from, to, frames = 6) { hand.uniforms.uTex.value = from; hand.uniforms.uN.value = frames; run(hand, to); },
    /** compares the two small pictures -> Promise { gain that makes them equally bright, mean, tiles, worst: what then still differs (parts of white), broken: share of pixels without a number } */
    async meter(exposure, most = .35) {
      const { device } = wg, U = GPUBufferUsage, n = 256 * 160, step = most / 4; meters ||= device.createComputePipelineAsync({ label: 'meter', layout: 'auto', compute: { module: device.createShaderModule({ label: 'meter', code: METER }), entryPoint: 'meter' } }); const pipe = await meters; if (!T) return null;
      const o = device.createBuffer({ size: n, usage: U.STORAGE | U.COPY_SRC }), r = device.createBuffer({ size: n, usage: U.COPY_DST | U.MAP_READ }), p = device.createBuffer({ size: 16, usage: U.UNIFORM | U.COPY_DST }), e = device.createCommandEncoder(), c = e.beginComputePass(); device.queue.writeBuffer(p, 0, new Float32Array([exposure, step, 0, 0])); wg.submit(); // what has been drawn into them goes first
      c.setPipeline(pipe); c.setBindGroup(0, device.createBindGroup({ layout: pipe.getBindGroupLayout(0), entries: [wg.texture(T.small.texture).createView(), wg.texture(T.base.texture).createView(), { buffer: o }, { buffer: p }].map((resource, binding) => ({ binding, resource })) })); c.dispatchWorkgroups(4, 4); c.end(); e.copyBufferToBuffer(o, 0, r, 0, n); device.queue.submit([e.finish()]);
      try { await r.mapAsync(GPUMapMode.READ); return judge(new Float32Array(r.getMappedRange().slice(0)), step); } finally { o.destroy(); r.destroy(); p.destroy(); }
    },
    release() { for (const k in T || {}) T[k].dispose(); T = null; W = H = w = h = 0; }, dispose() { self.release(); for (const m of self.passes) m.dispose(); } };
  return self;
}
/** a: numbers of `meter`; the exposure is chosen that brings the means together */
export function judge(a, step) {
  const sum = (j, c) => { let s = 0; for (let t = 0; t < 256; t++) s += a[(t * 10 + j) * 4 + c]; return s / 256; }, all = j => (sum(j, 0) + sum(j, 1) + sum(j, 2)) / 3, drawn = all(0), l = Array.from({ length: 9 }, (_, j) => all(1 + j)); let x = 4; if (drawn > 0) { x = l[0] >= drawn ? 0 : 8; for (let j = 0; j < 8; j++) if (l[j] < drawn && l[j + 1] >= drawn) x = j + (drawn - l[j]) / (l[j + 1] - l[j]); }
  const i = Math.min(7, Math.floor(x)), f = x - i; let off = 0, worst = 0, sound = 0; for (let t = 0; t < 256; t++) { let d = 0; for (let c = 0; c < 3; c++) { const b = a[(t * 10 + 1 + i) * 4 + c] * (1 - f) + a[(t * 10 + 2 + i) * 4 + c] * f; d = Math.max(d, Math.abs(b - a[t * 40 + c])); } off += d / 256; worst = Math.max(worst, d); sound += a[t * 40 + 3] / 256; }
  const tint = [0, 1, 2].map(c => (sum(1 + i, c) * (1 - f) + sum(2 + i, c) * f) / Math.max(sum(0, c), 1e-6) - 1); return { gain: 2 ** ((x - 4) * step), stops: (x - 4) * step, /** brightness without a change of the exposure, and with it for red, green, blue: share more than drawn */ plain: l[4] / Math.max(drawn, 1e-6) - 1, tint, mean: (tint[0] + tint[1] + tint[2]) / 3, drawn, tiles: off, worst, broken: 1 - sound };
}
/** counts: paths of the sweeps, j: number of the last one -> variance of the picture (weights n ** 1.5, engine.js) against that of its difference from the one before */
export function noiseOf(counts, j) { let v = 1 / counts[0], all = counts[0] ** 1.5, r = 1; for (let i = 1; i <= j; i++) { const n = counts[i], w = n ** 1.5 / (all += n ** 1.5), d = w * w * (v + 1 / n); v = (1 - w) ** 2 * v + w * w / n; r = v / d; } return r; }
