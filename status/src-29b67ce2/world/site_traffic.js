// Moving traffic and working signals. Behaviour: site_traffic_sim.js. Data: data/site/traffic.json (pipeline/site/dress_traffic.py) and data/vehicles.json. Cars are items of the instancer that are moved once per frame
// (handle.set); what they add to the picture is drawn here: the burning lenses of all signal heads, brake lights and indicators, the light of the headlamps on the road, and the sun shadows of the cars.
import * as THREE from 'three';
import { G, LAYER } from '../render/globals.js';
import { COMMON, VERTEX } from '../render/glsl/common.glsl.js';
import { SHADOWS } from '../render/shadows.js';
import { held } from '../render/exposure.js'; import { shown } from '../render/direct.js'; import { direct } from '../core/quality.js';
import { houseOf } from '../core/house.js'; import { createSim, lights, walk } from './site_traffic_sim.js';

const CARS = { low: 11, medium: 19, high: 27, ultra: 32 }, D = Math.PI / 180, path = id => `assets/vehicles/${id}.glb`;
const DISC = 0, LEFT = 1, AHEAD = 2, RIGHT = 3, STAND = 4, WALK = 5, BAR = 6, SYM = { left: LEFT, ahead: AHEAD, right: RIGHT };

// ================================================================ glowing lenses: one quad each, all in one draw call
const GLOW_V = /* glsl */`${COMMON}${VERTEX}
in vec4 iPos, iDir, iCol; out vec2 vQ; out vec3 vL; flat out vec4 vK;           // iPos: centre, half size · iDir: facing (x, z), kind, width / height · iCol: rgb radiance (kilonits), a 0 = off
void main() {
  vec3 f = vec3(iDir.x, 0., iDir.y), u = vec3(f.z, 0., -f.x), V = uCamPos - iPos.xyz; float r = length(V), d = dot(V, f) / r, wide = iDir.w;
  if (iDir.z > 5.5) wide *= mix(smoothstep(.3, .6, d), 1., smoothstep(6., 11., r)); // a flat strip before a curved lens: from the side and close by its end would stand out past the body, so it gets shorter
  vQ = position.xy; vK = vec4(iDir.z, iPos.w, wide, 0.); vec3 w = iPos.xyz + u * (position.x * iPos.w * wide) + vec3(0., position.y * iPos.w, 0.); vL = iCol.rgb * (iDir.z > 5.5 ? .35 + .65 * d : mix(.22, 1., pow(max(d, 0.), 1.6))); w += f * (.004 + .0006 * distance(uCamPos, w));
  gl_Position = iCol.a < .5 || d < .02 ? vec4(2., 2., 2., 1.) : clipPosition(w);
}`;
const GLOW_F = /* glsl */`${COMMON}
in vec2 vQ; in vec3 vL; flat in vec4 vK; layout(location=0) out vec4 o;
float seg(vec2 p, vec2 a, vec2 b) { vec2 q = p - a, e = b - a; return length(q - e * clamp(dot(q, e) / dot(e, e), 0., 1.)); }
float arrow(vec2 p) { return min(seg(p, vec2(.62, 0.), vec2(-.5, 0.)), min(seg(p, vec2(-.6, 0.), vec2(-.12, .46)), seg(p, vec2(-.6, 0.), vec2(-.12, -.46)))) - .105; } // points left
void main() {
  vec2 p = vQ; float k = vK.x, hot = 1., d;
  if (k < .5) d = length(p) - .97;
  else if (k < 3.5) d = arrow(k < 1.5 ? p : k < 2.5 ? vec2(-p.y, p.x) : vec2(-p.x, p.y));
  else if (k < 5.5) { // a person: standing with arms down, or stepping to the left
    d = length(p - vec2(0., .62)) - .15; if (k < 4.5) d = min(d, min(min(seg(p, vec2(0., .3), vec2(0., -.05)) - .16, min(seg(p, vec2(-.21, .33), vec2(-.24, -.1)), seg(p, vec2(.21, .33), vec2(.24, -.1))) - .06), min(seg(p, vec2(-.08, -.1), vec2(-.09, -.76)), seg(p, vec2(.08, -.1), vec2(.09, -.76))) - .075));
    else d = min(d, min(min(seg(p, vec2(0., .3), vec2(.02, -.05)) - .13, min(seg(p, vec2(-.1, .32), vec2(-.36, .02)), seg(p, vec2(.1, .32), vec2(.34, .06))) - .055), min(min(seg(p, vec2(.02, -.08), vec2(-.2, -.38)), seg(p, vec2(-.2, -.38), vec2(-.3, -.76))), min(seg(p, vec2(.03, -.08), vec2(.2, -.4)), seg(p, vec2(.2, -.4), vec2(.36, -.72)))) - .07)); }
  else { vec2 q = abs(p) * vec2(vK.z, 1.) - vec2(vK.z - .45, .55); d = length(max(q, 0.)) + min(max(q.x, q.y), 0.) - .42; hot = .3 + 1.4 * smoothstep(0., .8, -d); } // light guide of a car: pale in the middle, its colour at the rim. One flat colour looks like tape
  float w = max(fwidth(d), 1e-3), a = clamp(.5 - d / w, 0., 1.); if (a <= .003) discard; hot = mix(hot, 1., smoothstep(.35, 1.2, w)); // a strip of one or two pixels is even, or it would flicker when the car moves
  float mm = fwidth(p.x) * vK.y * 1000., dots = k < 5.5 ? mix(.55 + .9 * smoothstep(.62, .2, length(fract(p * vK.y / .011) - .5) * 1.4), 1., smoothstep(1.2, 4., mm)) : 1.; // single diodes, seen from close by
  o = vec4(vL * dots * hot * (k < .5 ? 1.12 - .3 * dot(p, p) : 1.) * a, a);
}`;
function glowMesh(cap) {
  const g = new THREE.InstancedBufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute([-1, -1, 0, 1, -1, 0, 1, 1, 0, -1, 1, 0], 3)); g.setIndex([0, 1, 2, 0, 2, 3]); const at = {}; for (const k of ['iPos', 'iDir', 'iCol']) { at[k] = new THREE.InstancedBufferAttribute(new Float32Array(cap * 4), 4); at[k].setUsage(THREE.DynamicDrawUsage); g.setAttribute(k, at[k]); }
  const m = new THREE.Mesh(g, shown(new THREE.ShaderMaterial({ name: 'signal-glow', glslVersion: THREE.GLSL3, uniforms: { ...G }, vertexShader: GLOW_V, fragmentShader: held(GLOW_F), transparent: true, depthWrite: true /* keeps the glass behind it off: drawn over it, the red lens of a tail lamp would turn an amber indicator red */, side: THREE.DoubleSide, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.ConstantAlphaFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor, blendAlpha: .25 })));
  m.frustumCulled = false; m.renderOrder = 6; m.layers.set(LAYER.OPAQUE); m.name = 'signals'; m.userData = { depthMaterial: null, shadowMaterial: null, dynamic: true }; m.matrixAutoUpdate = false;
  return { mesh: m, at, put(i, x, y, z, r, fx, fz, kind, wide) { at.iPos.array.set([x, y, z, r], i * 4); at.iDir.array.set([fx, fz, kind, wide], i * 4); }, light(i, c, on) { const a = at.iCol.array; i *= 4; a[i] = c[0]; a[i + 1] = c[1]; a[i + 2] = c[2]; a[i + 3] = on ? 1 : 0; }, flush(n, all) { g.instanceCount = n; at.iCol.needsUpdate = true; if (all) at.iPos.needsUpdate = at.iDir.needsUpdate = true; } };
}

// ================================================================ light of the headlamps on the road: a strip in front of each car, following the height of its lane
const ROWS = 12, REACH = 46; // metres
const BEAM_V = /* glsl */`${COMMON}${VERTEX}
in vec4 iPos, iDir, iZa, iZb, iZc; out vec2 vB; flat out float vI; // iPos: front of the car (x, y, z), strength · iDir: driving direction (x, z), rise of the road towards the right side at the car and at the far end · iZ: height of the lane at 12 distances
void main() {
  int r = int(position.y + .5); float t = position.y / ${(ROWS - 1).toFixed(1)}, d = .4 + ${REACH.toFixed(1)} * t * t, h = r < 4 ? iZa[r] : r < 8 ? iZb[r - 4] : iZc[r - 8], w = 1.7 + d * .3; vec2 f = iDir.xy; vB = vec2(position.x * w, d); vI = iPos.w;
  vec3 p = vec3(iPos.x + f.x * d - f.y * position.x * w, h + .025 + position.x * w * mix(iDir.z, iDir.w, t * t), iPos.z + f.y * d + f.x * position.x * w); // level across, it would hang up to .3 m over the next lane and light the wheels there
  p += (uCamPos - p) * .003; gl_Position = iPos.w <= 0. ? vec4(2., 2., 2., 1.) : clipPosition(p);
}`;
const BEAM_F = /* glsl */`${COMMON}
uniform vec3 uBeam; in vec2 vB; flat in float vI; layout(location=0) out vec4 o;
void main() { // dipped beam: two cones, flat upper edge about 40 m ahead, wider and weaker to the sides. Lux on the road
  float x = vB.x, d = vB.y, E = 0.; for (int i = -1; i < 2; i += 2) { float u = (x - float(i) * .6) / (d + 1.2); E += exp(-u * u * 13.) * (1. + .5 * exp(-sq(u - .05) * 90.)); }
  E *= 30. * smoothstep(1.2, 6., d) * (1. - smoothstep(16., ${(REACH - 3).toFixed(1)}, d)) / (1. + d * d * .004); float edge = 1. - smoothstep(.72, 1., abs(x) / (1.7 + d * .3));
  float l = E * edge * vI * .001 * .1 * INV_PI; o = vec4(uBeam * l, .75 * saturate(l * uExposure * 40.)); // kilolux * albedo of asphalt / pi; a: how much of hdr.a goes, this light must not stay behind on the road (render/taa.js)
}`;
/** head = colour of the lens (row `headlight` of the material table) */
function beamMesh(cap, head) {
  const g = new THREE.InstancedBufferGeometry(), P = [], I = []; for (let r = 0; r < ROWS; r++) for (const s of [-1, 1]) P.push(s, r, 0); for (let r = 0; r + 1 < ROWS; r++) { const a = r * 2; I.push(a, a + 1, a + 3, a, a + 3, a + 2); } g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setIndex(I);
  const at = {}; for (const k of ['iPos', 'iDir', 'iZa', 'iZb', 'iZc']) { at[k] = new THREE.InstancedBufferAttribute(new Float32Array(cap * 4), 4); at[k].setUsage(THREE.DynamicDrawUsage); g.setAttribute(k, at[k]); }
  const m = new THREE.Mesh(g, shown(new THREE.ShaderMaterial({ name: 'headlight-beams', glslVersion: THREE.GLSL3, uniforms: { ...G, uBeam: { value: new THREE.Vector3(...head).divideScalar(.2126 * head[0] + .7152 * head[1] + .0722 * head[2]) } }, vertexShader: BEAM_V, fragmentShader: held(BEAM_F), transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor, blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor })));
  m.frustumCulled = false; m.renderOrder = 4; m.layers.set(LAYER.OPAQUE); m.name = 'headlight-beams'; m.userData = { depthMaterial: null, shadowMaterial: null, dynamic: true }; m.matrixAutoUpdate = false; m.visible = false; return { mesh: m, at, g };
}

// ================================================================ shade of the cars, and of the people in the street. Red = share of the light without the sun that is left on the road under and beside the car (the occlusion found in the picture
// cannot know the underside, a car in the shade would float), without what it hides of the two street lamps that are strongest there; green = its sun shadow, which sunShadow() reads. Written into the occlusion picture between depth and light (render/README.md, stage afterPrepass);
// on the low tier, which has no such picture, a patch on the road is multiplied with it
const ROW = ['iPos', 'iBox', 'iTop', 'iLie', 'iNear', 'iNext'];
const SHADE_V = /* glsl */`${COMMON}${VERTEX}
in vec4 iPos, iBox, iTop, iLie, iNear, iNext; flat out vec4 vP, vB, vT, vL, vNear, vNext; // iPos: middle on the road (x, y, z), heading · iBox: half width, half length, waist, roof · iTop: cabin half width, half length, its middle along the car, 1 = a person (iBox.w tall), 2 = a parked car, whose sun shadow the cascades know, 3 = a table (iBox.z high) · iLie: rise of the road towards the front and towards the right side, 1 = the car drives · iNear, iNext: street lamps (x, y, z, light at 1 m; mat_light.js, posts)
/** the way the shadow of a lamp goes, at most 5 m */
void reach(vec4 l, float R, inout vec2 lo, inout vec2 hi) { if (l.w <= 0. || uLampB.x < .01) return; vec2 d = iPos.xz - l.xz; float H = l.y - iPos.y, t = iTop.w > 2.5 ? iBox.z : iBox.w; d *= min(t / max(H - t, .05), 5. / max(length(d), .1)); lo = min(lo, d - R); hi = max(hi, d + R); }
void bounds(out vec2 lo, out vec2 hi) { vP = iPos; vB = iBox; vT = iTop; vL = iLie; vec3 s = uSunDir; float far = iTop.w == 0. && s.y > .02 && uSunE.y > .5 ? iBox.w / max(s.y, .07) : 0.; vec2 off = -s.xz * min(far, 13.); float R = length(iBox.xy) + .45; lo = min(vec2(-R), off - R); hi = max(vec2(R), off + R); vNear = iNear; vNext = iNext; reach(iNear, R, lo, hi); reach(iNext, R, lo, hi); }
`;
const CAST_V = /* glsl */`${SHADE_V}
void main() { vec2 lo, hi; bounds(lo, hi); vec3 p = iPos.xyz + vec3(mix(lo.x, hi.x, position.x), mix(-.9, iTop.w == 1. || iTop.w == 3. ? .6 : iBox.w + .4, position.y), mix(lo.y, hi.y, position.z)); gl_Position = clipPosition(p); }`;
const PATCH_V = /* glsl */`${SHADE_V} out vec3 vW;
void main() { // lies on the plane of the road; only its depth is drawn closer to the eye, the road is not quite flat
  vec2 lo, hi; bounds(lo, hi); vec2 a = mix(lo, hi, position.xz); float c = cos(iPos.w), s = sin(iPos.w); vW = iPos.xyz + vec3(a.x, (c * a.x - s * a.y) * iLie.y - (s * a.x + c * a.y) * iLie.x, a.y);
  vec3 v = uCamPos - vW; float l = length(v); gl_Position = clipPosition(vW); vec4 q = clipPosition(vW + v * min(.5, (.05 + .06 / max(abs(v.y) / l, .08)) / l)); gl_Position.z = q.z / q.w * gl_Position.w;
}`;
const SHADE = /* glsl */`flat in vec4 vP, vB, vT, vL, vNear, vNext; uniform sampler2D uOutTex; uniform vec4 uOutXf; uniform vec3 uOutCol[3]; layout(location=0) out vec4 o; const float UNDER = .24, FLOOR = .19; // underside as the sun and as the sky see it
#define SUNNY (uSunE.y > .5 && uSunDir.y > .02)
mat3 frame() { float c = cos(vP.w), s = sin(vP.w); return mat3(c, 0., s, 0., 1., 0., -s, 0., c); } // world -> car (x right, y up, z back)
/** length of the way through a box whose four upright edges are cut off (c along either side), negative = missed */
float through(vec3 p, vec3 d, vec3 lo, vec3 hi, float c) {
  vec3 a = (lo - p) / d, b = (hi - p) / d, n = min(a, b), f = max(a, b); vec2 q = p.xz - .5 * (lo.xz + hi.xz), s = vec2(q.x + q.y, q.x - q.y), w = vec2(d.x + d.z, d.x - d.z), L = vec2(.5 * (hi.x - lo.x + hi.z - lo.z) - c);
  w = mix(w, vec2(1e-5), lessThan(abs(w), vec2(1e-5))); vec2 u = (-L - s) / w, v = (L - s) / w, g = min(u, v), k = max(u, v);
  return min(min(f.x, min(f.y, f.z)), min(k.x, k.y)) - max(max(max3(n), max(g.x, g.y)), 0.);
}
#define CUT (vB.w < 1.95 ? .32 : .12) // a car has round corners, a van hardly any
/** share of the open sky that a plate one unit above the point hides, from straight above it to its corner q; odd in both */
float corner(vec2 q) { vec2 r = 1. / sqrt(1. + q * q); return (q.x * r.x * atan(q.y * r.x) + q.y * r.y * atan(q.x * r.y)) * .1591549; }
/** share of a lamp at the way d from the origin that an upright round post hides: from a to b, r thick */
float post(vec3 d, vec3 a, float b, float r) {
  float c = b - a.y, A = dot(d, d), B = d.y * c, D = -dot(d, a), E = -a.y * c, C = c * c, t = clamp((B * E - C * D) / max(A * C - B * B, 1e-6), 0., 1.), s = clamp((B * t + E) / C, 0., 1.); t = clamp((B * s - D) / A, 0., 1.);
  float g = length(d * t - a - vec3(0., c * s, 0.)), w = .015 + .11 * t / max(1. - t, .05); return (1. - smoothstep(r - w, r + w, g)) * min(1., 1.2 * r / w);
}
/** the same for a level plate y high above the origin, m = where the origin lies above it */
float plate(vec3 d, vec2 m, float y, vec2 size) { float t = y / d.y; if (t < .004 || t > .98) return 0.; vec2 q = abs(m + d.xz * t) - size; float w = .012 + .11 * t / (1. - t); return (1. - smoothstep(-w, w, q.x)) * (1. - smoothstep(-w, w, q.y)); }
/** light left at the point p (in the frame of the thing), W = the same point in the world, when it hides a part of the lamp l; m = lamps on the ground there (mat_light.js) */
float lampLeft(vec4 l, vec3 p, vec3 W, mat3 R, vec4 m, float all) {
  if (l.w <= 0.) return 1.; vec3 d = l.xyz - W; float T = dot(d, d), e = min(l.w / (T * T), m.r), hid; vec2 from = W.xz - vP.xz; d = R * d; d.y += d.z * vL.x - d.x * vL.y;
  if (vT.w == 1.) { float y = p.y; hid = max(post(d, vec3(-p.x, .06 - y, -p.z), .5 * vB.w - y, .12), post(d, vec3(-p.x, .5 * vB.w - y, -p.z), vB.w - .17 - y, .19)); }
  else if (vT.w == 3.) hid = plate(d, p.xz, vB.z - p.y, vB.xy);
  else { vec3 u = normalize(d + vec3(1e-4)); float a = max(through(p, u, vec3(-vB.x, UNDER, -vB.y), vB.xzy, CUT), through(p, u, vec3(-vT.x, vB.z - .02, -vT.z - vT.y), vec3(vT.x, vB.w, -vT.z + vT.y), CUT) * .85); hid = smoothstep(0., .12 + .03 * length(p), a); }
  return 1. - hid * (1. - smoothstep(3.5, 5., length(from) - length(vB.xy))) * e * luma(uOutCol[0]) * uLampB.x / all;
}
/** x: light without the sun left at p, y: sun left. p, d = way to the sun: in the frame of the car (made level first), up = how far the surface looks up */
vec2 shade(vec3 p, vec3 W, mat3 R, vec3 d, float up, out bool body) {
  p.y += p.z * vL.x - p.x * vL.y; d.y += d.z * vL.x - d.x * vL.y; float h = FLOOR - p.y, lamps = 1.; vec2 r = vec2(1.); body = false;
  if (uLampB.x > .01 && vNear.w > 0. && up > .3 && uSunE.y < .5) { // what the lamps throw on the ground: sky, shop fronts and light lines come from everywhere
    vec4 m = textureLod(uOutTex, W.xz * uOutXf.xy + uOutXf.zw, 0.); float all = luma(uSkySH[0] + uSkySH[1] - uSkySH[6] - uSkySH[8]) * m.a + luma(uOutCol[0]) * m.r * uLampB.x + luma(uOutCol[1]) * m.g * uLampB.y + luma(uOutCol[2]) * m.b * uLampA.z + 1e-6;
    lamps = mix(1., lampLeft(vNear, p, W, R, m, all) + lampLeft(vNext, p, W, R, m, all) - 1., smoothstep(.3, .7, up)); }
  if (vT.w == 3.) { r.x = lamps * (1. - .35 * saturate(up) * plate(vec3(0., 9., 0.), p.xz, max(vB.z - p.y, .05), vB.xy)); return r; } // a table hides about a third of the sky from the floor below it
  if (vT.w == 1.) { h = length(p.xz); r.x = lamps * (1. - saturate(up) * (.72 * exp(-sq(h / .28)) + .15 * exp(-sq(h / .75))) * (1. - smoothstep(.03, .14, abs(p.y))) * (1. - smoothstep(.7, 1., h))); return r; } // legs and body over the pavement; what the sun does, the cascades know
  vec3 q = abs(vec3(p.x, p.y - (UNDER + vB.w) * .5, p.z)) - vec3(vB.x, (vB.w - UNDER) * .5, vB.y); body = max3(q) < .06; float e = max(q.x, q.z);
  if (h > .02 && e < .6) { vec2 u = vec2(vB.x - p.x, vB.x + p.x) / h, v = vec2(vB.y - p.z, vB.y + p.z) / h; r.x = 1. - .96 * saturate(up) * (corner(vec2(u.x, v.x)) + corner(vec2(u.y, v.x)) + corner(vec2(u.x, v.y)) + corner(vec2(u.y, v.y))) * (1. - smoothstep(.3, .6, e)); }
  if (!body) r.x = max(r.x * lamps, .045); // the lit road beside it sends some light under the car and back
  if (SUNNY && vT.w == 0.) { float a = max(through(p, d, vec3(-vB.x, UNDER, -vB.y), vB.xzy, CUT), through(p, d, vec3(-vT.x, vB.z - .02, -vT.z - vT.y), vec3(vT.x, vB.w, -vT.z + vT.y), CUT) * .85), soft = .05 + .012 * length(p); r.y = 1. - smoothstep(0., soft * 2.5, a) * smoothstep(.02, .09, uSunDir.y); }
  return r;
}`;
const CAST_F = /* glsl */`${COMMON}${SHADE}
void main() {
  ivec2 i = ivec2(gl_FragCoord.xy); vec2 uv = gl_FragCoord.xy / vec2(textureSize(uSceneDepth, 0)); float z = texelFetch(uSceneDepth, i, 0).r; if (isSkyDepth(z)) discard; bool body; mat3 R = frame();
  vec3 W = worldFromDepth(uv, z); vec2 r = shade(R * (W - vP.xyz), W, R, normalize(R * uSunDir + vec3(1e-5)), dot(mat3(viewMatrix)[1], octDecode(texelFetch(uSceneNormal, i, 0).rg)), body); if (body || min(r.x, r.y) > .996) discard;
  o = vec4(r.x, (2. * floor(r.y * 127.5) + (1. - vL.z)) / 255., 1., 1.); // an even number in green: this shade moves, it must not stay behind on the road (render/taa.js)
}`;
const PATCH_F = /* glsl */`${COMMON}${SHADOWS}${SHADE} in vec3 vW;
void main() {
  ${direct ? '' : 'vec4 g = texelFetch(uSceneNormal, ivec2(gl_FragCoord.xy), 0); if (g.a > .002) discard;'} bool body; mat3 R = frame(); // not on what can move: the car itself, people, leaves
  vec2 r = shade(R * (vW - vP.xyz), vW, R, normalize(R * uSunDir + vec3(1e-5)), 1., body); if (min(r.x, r.y) > .996) discard;
  float sky = max(luma(uSkySH[0] + uSkySH[1] - uSkySH[6] - uSkySH[8]), 1e-6), sun = SUNNY ? luma(uSunE) * uSunDir.y * cascadeShadow(vW, vec3(0., 1., 0.)) : 0., k = (sky * r.x + sun * r.y) / (sky + sun); o = vec4(vec3(k), 1. - .7 * vL.z * saturate(4. - 4. * k)); // a: how much of hdr.a stays
}`;
const CROWD = 40, STILL = 130; // people, parked cars and tables at most
/** tables and benches outside: half width, half depth, height of the plate */
const PLATES = { plaza_table_round: [.44, .44, .74], cafe_table_wood: [.7, .375, .73], cafe_table_sq: [.35, .35, .73], plaza_bench: [.9, .22, .44], plaza_block: [1.3, .26, .43] };
function shadeMeshes(cap, U) {
  const at = {}, make = (g, name, vertexShader, fragmentShader, extra) => { for (const k of ROW) { at[k] ??= new THREE.InstancedBufferAttribute(new Float32Array(cap * 4), 4).setUsage(THREE.DynamicDrawUsage); g.setAttribute(k, at[k]); } const m = new THREE.Mesh(g, new THREE.ShaderMaterial({ name, glslVersion: THREE.GLSL3, uniforms: { ...G, uOutTex: U.uOutTex, uOutXf: U.uOutXf, uOutCol: U.uOutCol }, vertexShader, fragmentShader, transparent: true, depthWrite: false, blending: THREE.CustomBlending, ...extra })); m.name = name; m.frustumCulled = false; return m; };
  const b = new THREE.BoxGeometry(1, 1, 1).translate(.5, .5, .5), g = new THREE.InstancedBufferGeometry(), q = new THREE.InstancedBufferGeometry(); g.setAttribute('position', b.attributes.position); g.setIndex(b.index); q.setAttribute('position', new THREE.Float32BufferAttribute([0, 0, 0, 1, 0, 0, 1, 0, 1, 0, 0, 1], 3)); q.setIndex([0, 2, 1, 0, 3, 2]);
  const mesh = make(g, 'car-shadows', CAST_V, CAST_F, { depthTest: false, side: THREE.BackSide, blendEquation: THREE.MinEquation, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor }); // the darker one counts: nothing is counted twice
  const patch = make(q, 'car-patch', PATCH_V, PATCH_F, { side: THREE.DoubleSide, blendSrc: THREE.ZeroFactor, blendDst: THREE.SrcColorFactor, blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.SrcAlphaFactor }); shown(patch.material); patch.renderOrder = 3; patch.layers.set(LAYER.OPAQUE); patch.userData = { depthMaterial: null, shadowMaterial: null, dynamic: true }; patch.matrixAutoUpdate = false; patch.visible = false;
  return { mesh, patch, at, /** false = without the shadows of the street lamps */ lamps: true, set count(n) { g.instanceCount = q.instanceCount = n; }, get count() { return g.instanceCount; } };
}

/** Phones: a lamp that is off, a beam without a car and a shade under the ground. The real ones come with the cars and the signal heads, some time after the loading screen, and the first draw with a new program is a picture that comes 0.1 to 0.2 s late.
 *  These three have theirs behind the loading screen, like the batches in render/instancer.js */
export function ahead({ materials }) {
  const g = glowMesh(1), b = beamMesh(1, [1, 1, 1]), c = shadeMeshes(1, materials.uniforms); g.flush(1, true); b.g.instanceCount = c.count = 1; c.at.iPos.array[1] = -900; return [g.mesh, b.mesh, c.patch].map(m => { m.name = `ahead:${m.name}`; m.visible = true; return m; });
}

// ================================================================ module
export async function createTraffic(ctx, { centre } = {}) {
  const { assets, scene, instancer, pipeline, renderer } = ctx, [data, cat] = await Promise.all([assets.jsonOpt('data/site/traffic.json'), assets.jsonOpt('data/vehicles.json', {})]); if (!data?.paths?.length) return null;
  const sim = createSim(data, { count: CARS[(ctx.quality.once || ctx.quality).name] ?? 24 }), V = sim.vehicles, N = V.length, opening = V.map(w => ({ ...w })), defs = ctx.matDefs?.materials || ctx.matDefs || {};
  const light = (k, hex, knits) => { const e = defs[k]?.emit || {}, c = new THREE.Color(e.color || hex), q = e.knits || knits; return [c.r * q, c.g * q, c.b * q]; }, RED = light('signal_red', '#ff2413', 9), AMBER = light('signal_amber', '#ff9d14', 9), GREEN = light('signal_green', '#17e08a', 8), BRAKE = [7, .1, .04], TURN = [6.5, 2.1, .12], HEAD = light('headlight', '#ffcb91', 30);

  // ---- the vehicles: one item each, the bus in two halves which bend at the joint
  const items = []; for (const w of V) {
    const c = w.cat = cat[w.id] || {}, b = c.bbox || [[-w.wid / 2, -w.len / 2, 0], [w.wid / 2, w.len / 2, 1.5]], two = w.bus && c.parts?.length === 2, ax = c.axles || [w.wb / 2, -w.wb / 2]; w.at = items.length; w.joint = two ? -c.joint[1] : 0; w.rear = two ? -ax[ax.length - 1] : 0; w.high = b[1][2]; w.body = [w.joint ? -w.joint : b[0][1], b[1][1]]; w.tail = two ? [b[0][1] + w.joint, 0] : null;
    for (const id of two ? c.parts.map(q => q.glb) : [path(w.id)]) items.push({ id, p: [0, 0], z: -900, rot: 0, v: w.paint });
  }
  const P = {}, T = {}, A = [0, 0, 0, 0, 0], F = {}, R = {}, frameOf = (o, a) => { const h = (a.rot + 90) * D; o.x = a.x; o.y = a.y; o.z = a.z; o.c = Math.cos(h); o.s = Math.sin(h); o.u = Math.tan(a.up * D); o.r = Math.tan(a.side * D); o.rot = a.rot; return o; };
  const pose = w => sim.pose(w.path, w.s + w.v * sim.rest - w.mid, w.wb, P); // the simulation runs in steps of 1/30 s, the picture shows what lies between
  /** second half of the bus: hangs at the joint, its own axle follows the same lane */
  function trailer(w, f) { const x = f.x - f.c * w.joint, y = f.y - f.s * w.joint, z = f.z - f.u * w.joint; sim.paths[w.path].at(w.s + w.v * sim.rest - w.mid - w.rear, A); const dx = x - A[0], dy = y - A[1], l = Math.hypot(dx, dy) || 1; T.x = x; T.y = y; T.z = z; T.rot = Math.atan2(dy, dx) / D - 90; T.up = Math.atan2(z - A[2], l) / D; T.side = A[3]; return T; }
  for (const w of V) if (w.on) { const put = (i, a) => Object.assign(items[i], { p: [a.x, a.y], z: a.z, rot: a.rot, tilt: [a.up, a.side] }), a = pose(w); put(w.at, a); if (w.joint) put(w.at + 1, trailer(w, frameOf(F, a))); }
  const cars = instancer.add({ asset: null, items, dynamic: true, cast: false }), moves = typeof cars.set === 'function', proxies = []; // without moving items the street stands still, like a photograph

  // ---- lenses: three (vehicles) or two (people) places per signal head, then eight per vehicle: two brake lights, four indicators, two headlamps
  const S = data.signals || [], first = []; let nSig = 0; for (const s of S) { first.push(nSig); nSig += s.ped ? 2 : 3; } const glow = glowMesh(nSig + N * 8);
  S.forEach((s, i) => { const f = [-Math.sin(s.rot * D), -Math.cos(s.rot * D)]; for (let j = 0; j < (s.ped ? 2 : 3); j++) glow.put(first[i] + j, s.p[0], s.p[2] - j * s.dz, -s.p[1], s.r, f[0], f[1], s.ped ? (j ? WALK : STAND) : SYM[s.sym] ?? DISC, 1); });
  function signals(t, k) { const c = [RED, AMBER, GREEN].map(q => q.map(v => v * k)); S.forEach((s, i) => { const j = first[i]; if (s.ped) { const w = walk(sim.cycles, s.ped, t); glow.light(j, c[0], w.red); glow.light(j + 1, c[2], w.green); } else { const l = lights(sim.cycles[s.g], t); glow.light(j, c[0], l.red); glow.light(j + 1, c[1], l.amber); glow.light(j + 2, c[2], l.green); } }); }
  const beams = beamMesh(N, HEAD), cast = shadeMeshes(N + 2 + CROWD + STILL, ctx.materials.uniforms), posts = ctx.materials.light?.posts; scene.add(glow.mesh, beams.mesh, cast.patch); pipeline?.ahead?.([glow.mesh, beams.mesh, cast.mesh]); pipeline?.collect?.(); // the pipeline draws only what is in its lists: without this lenses, beams and patches wait for the next thing that somebody else adds

  // ---- what stands still and hides the road or the pavement from sky and lamps: parked cars and tables near the building; written once, the lamps again when some are added
  const calm = Object.fromEntries(ROW.map(k => [k, new Float32Array(STILL * 4)])); let quiet = 0, told = -1; const lampsOn = () => cast.lamps && !ctx.quality.lean /* phones: one more read of the lamp map per pixel would be too much */ && G.uLampB.value.x > .01;
  /** the two street lamps that give most light at the place of row i */ const lampsAt = (o, i) => { if (!posts) return; posts.strongest(o.iPos[i], o.iPos[i + 1], o.iPos[i + 2], two, 0); o.iNear.set(two.subarray(0, 4), i); o.iNext.set(two.subarray(4, 8), i); }, two = new Float32Array(8);
  async function parked() {
    const rows = [], [cars, seats] = await Promise.all(['site_parked', 'plaza_furniture'].map(n => assets.jsonOpt(`data/instances/${n}.json`))), [mx, my] = centre || houseOf(ctx).extent.c, M = [mx, -my] /* middle of the building in three.js, x and z */;
    for (const q of cars?.items || []) { const c = cat[(q.id || cars.asset || '').replace(/^.*\/|\.glb$/g, '')], b = c?.bbox, far = Math.hypot(q.p[0] - M[0], -q.p[1] - M[1]); if (!b || b[1][0] - b[0][0] < .8 /* bicycles and scooters are open, a box would be too dark */ || far > 130) continue; const o = frameOf({}, { x: q.p[0], y: q.p[1], z: q.z || 0, rot: q.rot || 0, up: q.tilt?.[0] || 0, side: q.tilt?.[1] || 0 }), m = (b[0][1] + b[1][1]) / 2, l = (b[1][1] - b[0][1]) / 2, w = b[1][0] - b[0][0], H = b[1][2], tall = H > 1.9; rows.push([far, [o.x + o.c * m, o.z + o.u * m, -(o.y + o.s * m), o.rot * D], [w / 2, l, H * (tall ? .7 : .62), H], tall ? [w * .485, l * .97, 0, 2] : [w * .4, l * .5, -l * .12, 2], [o.u, o.r, 0, 0]]); }
    for (const q of seats?.items || []) { const p = PLATES[(q.id || seats.asset || '').replace(/^.*\/|\.glb$/g, '')]; if (p) rows.push([Math.hypot(q.p[0] - M[0], -q.p[1] - M[1]) * .5 /* people sit there */, [q.p[0], q.z || 0, -q.p[1], (q.rot || 0) * D], [p[0], p[1], p[2], p[2]], [0, 0, 0, 3], [0, 0, 0, 0]]); }
    rows.sort((a, b) => a[0] - b[0]); quiet = Math.min(rows.length, STILL); for (let i = 0; i < quiet; i++) ['iPos', 'iBox', 'iTop', 'iLie'].forEach((k, j) => calm[k].set(rows[i][j + 1], i * 4)); told = -1; ran = false;
  }
  parked().catch(e => ctx.report?.('parked cars, shade', e));

  // ---- the shade of the cars, drawn between depth and light
  const lone = new THREE.Scene(); lone.add(cast.mesh); lone.matrixWorldAutoUpdate = false;
  let dead = false, /** all cars stand still in this frame */ halted = null; pipeline?.addPass?.('afterPrepass', ({ targets, camera }) => {
    if (dead || !targets.ao || !cast.count) return; const old = renderer.getRenderTarget(), auto = renderer.autoClear; renderer.autoClear = false; renderer.setRenderTarget(targets.ao); renderer.render(lone, camera); renderer.autoClear = auto; renderer.setRenderTarget(old);
  });

  function place() {
    const lamps = G.uLampB.value.w, cam = ctx.camera.position, blink = (sim.time * 1.45) % 1 < .5, B = beams.at, C = cast.at; let k = nSig, nb = 0, nc = 0, size = .05, wide = 1.7; beams.mesh.visible = lamps > .02; cast.patch.visible = !(ctx.quality.gtao > 0);
    /** a lamp x to the right, y ahead, z above the origin of the car o. On a slope the car turns about that origin, like its model (instancer.js, tilt): what sits high also moves along and across */
    const put = (j, o, x, y, z, r, fx, fz, kind, wide) => { const a = 1 / Math.sqrt(1 + o.u * o.u), b = 1 / Math.sqrt(1 + o.r * o.r), X = b * (x - o.r * z), h = b * (z + o.r * x), Y = a * (y - o.u * h); glow.put(j, o.x + o.c * Y + o.s * X, o.z + a * (h + o.u * y), -(o.y + o.s * Y - o.c * X), r, fx, fz, kind, wide); };
    const spot = (j, o, x, y, z, back, col, on, kind = BAR) => { if (on) put(j, o, x, y, z, kind === BAR ? size : size * 1.25, back ? -o.c : o.c, back ? o.s : -o.s, kind, kind === BAR ? wide : 1.35); glow.light(j, col, on); }, head = HEAD.map(v => v * lamps), brake = BRAKE.map(v => v * (2 + lamps)), turn = TURN.map(v => v * (2.5 + .5 * lamps)); // both must stand out from the sunlit lens by day and from the light guides of the tail lamp at dusk
    /** lamp measured on the model (data/vehicles.json, lights.turn | turn_rear | brake): e = [x, y, z in front of its lens, half height, width / height, radians by which it looks to the right], o = frame of the car, dy = metres to add along it, least = a strip of less half height grows upwards to it, over the light guide behind it */
    const strip = (j, o, e, dy, back, col, on, least = 0) => { if (on) { const y = e[1] + dy + (back ? -.005 : .005), h = Math.max(e[3], least), a = e[5] || 0, p = back ? -Math.cos(a) : Math.cos(a), n = Math.sin(a); put(j, o, e[0], y, e[2] + h - e[3], h, p * o.c + n * o.s, n * o.c - p * o.s, BAR, e[3] * e[4] / h); } glow.light(j, col, on); }, pair = q => q?.length > 1 && q[0].length > 4 ? q : null;
    const move = (i, a, show, w) => { if (moves) cars.set(i, a.x, a.y, show ? a.z : -900, a.rot, a.up, a.side, w.paint); const q = proxies[i]; if (q) { q.show(show); if (show) q.set(a.x, a.z, -a.y, a.rot, 1); } };
    /** outline for the shadow: lower body and cabin; vans, lorries and buses are one box */
    const rows = { iPos: C.iPos.array, iBox: C.iBox.array, iTop: C.iTop.array, iLie: C.iLie.array, iNear: C.iNear.array, iNext: C.iNext.array }, lit = lampsOn(), shade = (o, [y0, y1], w) => { const m = (y0 + y1) / 2, l = (y1 - y0) / 2, H = w.high, tall = H > 1.9, i = nc++ * 4; C.iPos.array.set([o.x + o.c * m, o.z + o.u * m, -(o.y + o.s * m), o.rot * D], i); C.iBox.array.set([w.wid / 2, l, H * (tall ? .7 : .62), H], i); C.iTop.array.set(tall ? [w.wid * .485, l * .97, 0, 0] : [w.wid * .4, l * .5, -l * .12, 0], i); C.iLie.array.set([o.u, o.r, w.v > .02 && !halted ? 1 : 0, 0], i); if (lit) lampsAt(rows, i); else { rows.iNear[i + 3] = rows.iNext[i + 3] = 0; } };
    for (const w of V) {
      const j = k; k += 8; if (!w.on) { move(w.at, { x: 0, y: 0, z: 0, rot: 0, up: 0, side: 0 }, false, w); if (w.joint) move(w.at + 1, { x: 0, y: 0, z: 0, rot: 0, up: 0, side: 0 }, false, w); for (let i = 0; i < 8; i++) glow.light(j + i, BRAKE, false); continue; }
      const a = pose(w), f = frameOf(F, a), dx = cam.x - f.x, dy = -cam.z - f.y, show = !(Math.abs(dx * f.c + dy * f.s - w.mid) < w.len / 2 + 1.1 && Math.abs(dx * f.s - dy * f.c) < w.wid / 2 + .9 && cam.y - f.z < w.high + 1.6); move(w.at, a, show, w); // nobody drives through the camera
      let r = f; if (w.joint) { const b = trailer(w, f); move(w.at + 1, b, show, w); r = frameOf(R, b); } size = w.bus ? .075 : .05; wide = w.bus ? 2.2 : 1.7;
      const L = w.cat.lights || {}, t = L.tail?.length > 1 ? L.tail : null, h = L.head?.length > 1 ? L.head : null, o = w.joint, left = blink && w.blink > 0 && show, right = blink && w.blink < 0 && show; // [left, right]
      const m = pair(L.brake), q = pair(L.turn_rear), g = pair(L.turn);
      if (m) { strip(j, r, m[0], o, true, brake, w.brake && show); strip(j + 1, r, m[1], o, true, brake, w.brake && show); } else { spot(j, r, t?.[0][0] + .05, t?.[0][1] + o - .012, t?.[0][2], true, brake, !!t && w.brake && show); spot(j + 1, r, t?.[1][0] - .05, t?.[1][1] + o - .012, t?.[1][2], true, brake, !!t && w.brake && show); }
      if (q) { strip(j + 2, r, q[0], o, true, turn, left, .011); strip(j + 3, r, q[1], o, true, turn, right, .011); } else { spot(j + 2, r, t?.[0][0] - .08, t?.[0][1] + o - .006, t?.[0][2] - .02, true, turn, !!t && left); spot(j + 3, r, t?.[1][0] + .08, t?.[1][1] + o - .006, t?.[1][2] - .02, true, turn, !!t && right); }
      if (g) { strip(j + 4, f, g[0], 0, false, turn, left); strip(j + 5, f, g[1], 0, false, turn, right); } else { spot(j + 4, f, h?.[0][0] - .13, h?.[0][1] + .02, h?.[0][2] - .02, false, turn, !!h && left); spot(j + 5, f, h?.[1][0] + .13, h?.[1][1] + .02, h?.[1][2] - .02, false, turn, !!h && right); }
      const lit = !!h && show && lamps > .02; spot(j + 6, f, h?.[0][0], h?.[0][1] + .03, h?.[0][2], false, head, lit, DISC); spot(j + 7, f, h?.[1][0], h?.[1][1] + .03, h?.[1][2], false, head, lit, DISC);
      if (!show) continue; shade(f, w.body, w); if (w.tail) shade(r, w.tail, w);
      if (lamps > .02) { const p = sim.paths[w.path], s = w.s + w.v * sim.rest + w.len / 2, y = w.body[1], z = i => { const u = i / (ROWS - 1); return p.at(Math.min(s + .4 + REACH * u * u, p.L), A)[2]; }, across = i => { z(i); return Math.tan(A[3] * D); }; B.iPos.array.set([f.x + f.c * y, 0, -(f.y + f.s * y), lamps], nb * 4); B.iDir.array.set([f.c, -f.s, across(0), across(ROWS - 1)], nb * 4); for (let i = 0; i < 4; i++) { B.iZa.array[nb * 4 + i] = z(i); B.iZb.array[nb * 4 + i] = z(i + 4); B.iZc.array[nb * 4 + i] = z(i + 8); } nb++; }
    }
    glow.flush(k, true); beams.g.instanceCount = nb; for (const q of Object.values(B)) q.needsUpdate = true; for (const s of ctx.people?.sets || []) if (s.zone === 'site' && s.handle?.visible) for (const a of s.items) if (nc < N + 2 + CROWD) { const i = nc++ * 4; C.iPos.array.set([a.p[0], a.z, -a.p[1], a.rot * D], i); C.iBox.array.set([.4, .4, 0, 1.72], i); C.iTop.array.set([0, 0, 0, 1], i); C.iLie.array.fill(0, i, i + 4); if (lit) lampsAt(rows, i); else rows.iNear[i + 3] = rows.iNext[i + 3] = 0; }
    if (lit && posts && told !== posts.turn) { told = posts.turn; for (let i = 0; i < quiet; i++) lampsAt(calm, i * 4); }
    for (const k of ROW) C[k].array.set(quiet < STILL ? calm[k].subarray(0, quiet * 4) : calm[k], nc * 4); if (!lit) for (let i = nc; i < nc + quiet; i++) rows.iNear[i * 4 + 3] = rows.iNext[i * 4 + 3] = 0; nc += quiet;
    cast.count = nc; for (const q of Object.values(C)) q.needsUpdate = true;
  }

  const seenAt = new THREE.Vector3(1e6, 0, 0); let beat = -1, level = -1, wasOn = false, ran = false, met = false, lampAt = -1; const self = {
    sim, cars, glow, beams, cast, proxies, /** light of a headlamp, kilonits */ head: HEAD, /** true: everything stands still. Pictures with a fixed number of frames show the opening moment, ?traffic=run lets it run there too */ hold: !!ctx.deterministic && ctx.params?.get?.('traffic') !== 'run', /** seconds of traffic per second. For tests: metres per picture / (13 * dt) */ pace: 1,
    /** back to the opening moment */ reset() { V.forEach((w, i) => Object.assign(w, opening[i])); sim.time = data.start?.t || 0; ran = false; },
    /** after a failure: no lights without cars */ stop() { dead = true; glow.mesh.visible = beams.mesh.visible = cast.patch.visible = false; try { cars.setVisible(false); } catch { /* the cars stay where they are */ } }, get count() { return V.filter(w => w.on).length; }, /** the lenses appear together with the signal heads */ set lit(v) { glow.mesh.visible = !!v; },
    update(dt) {
      if (!met && ctx.rt?.addProxy) { met = true; items.forEach((it, i) => { try { proxies[i] = ctx.rt.addProxy(it.id, { at: [it.p[0], it.z, -it.p[1], it.rot, 1], paint: it.v & 7, moving: true, visible: it.z > -800 }); } catch { proxies[i] = null; } }); }
      const still = self.hold || !moves || ctx.photo?.busy || ctx.photo?.shown; if (still !== halted) { halted = still; ran = false; } if (!still) sim.step(dt * self.pace);
      const k = .5 + .5 * Math.min(1, Math.max(G.uSkyZen.value.y / 1.2, G.uSunE.value.y / 6)), b = Math.floor(sim.time * 20); if (b !== beat || Math.abs(k - level) > .01) { beat = b; level = k; signals(sim.time, k); if (still) glow.flush(nSig + N * 8, false); } // signal lamps are dimmed at night
      const cam = ctx.camera.position, lamp = G.uLampB.value.w, on = lampsOn(); if (!still || !ran || Math.abs(lamp - lampAt) > .02 || cam.distanceToSquared(seenAt) > .25 || on !== wasOn || on && posts && posts.turn !== told) { ran = true; lampAt = lamp; wasOn = on; seenAt.copy(cam); place(); }
    },
  };
  signals(sim.time, 1); place(); return self;
}
