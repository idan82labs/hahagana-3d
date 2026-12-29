// Phones with WebGL: the scene is drawn once, straight into the canvas, as every ordinary three.js page does it. There is no picture in between: nothing of 16 bits per colour, no history, no glare, nothing that is read back.
// The canvas smooths the edges by itself (four samples per pixel, which costs the graphics chip of a phone almost nothing). So every surface has to bring its light to the colours of the screen by itself: that is what this file adds
// to its text. The same materials also draw the mirror pictures of the distance, which have to stay linear: uShow is 1 only while the canvas is drawn.
// What is lost against the way with pictures in between (?direct=0): the exposure of single regions (here a curve per pixel, about half as strong) and the vignette. The glare around lamps is back since release 44: glare.js, its number travels in the fourth channel.
import * as THREE from 'three';
import { direct } from '../core/quality.js';
import { TONEMAP } from './grade.js'; import { GLARE, LEAF, glow, share, strength } from './glare.js';

const V4 = () => ({ value: new THREE.Vector4() });
/** mat: white balance times exposure; look, tint: as in grade.js; room: x the eye is in a room (0 .. 1), y stops above white from which its highlights are held back, z stops per stop (negative), w exposure; open: stops that shadows are opened and highlights held back in the open */
const own = { uShow: { value: 0 }, uShowMat: { value: new THREE.Matrix3() }, uShowLook: V4(), uShowTint: V4(), uShowRoom: V4(), uShowOpen: { value: new THREE.Vector2() }, uShowGlare: { value: 0 } };

const TEXT = /* glsl */`
uniform float uShow; uniform mat3 uShowMat; uniform vec4 uShowLook, uShowTint, uShowRoom; uniform vec2 uShowOpen;
float showSat(float x) { return clamp(x, 0., 1.); } vec3 showSat(vec3 x) { return clamp(x, 0., 1.); } float showMin(vec3 v) { return min(v.x, min(v.y, v.z)); }
${TONEMAP.replace(/\bsaturate\(/g, 'showSat(').replace(/\bmin3\(/g, 'showMin(')}
/** light in kilonits -> colour on the screen, 0 .. 1 */
vec3 onScreen(vec3 c) {
  float t = max(dot(c, vec3(.2126, .7152, .0722)), 0.) * uShowRoom.w, h = max(log2(max(t, 1e-6)) - uShowRoom.y, 0.), g = uShowRoom.x * uShowRoom.z * h * h / (h + .5) + uShowOpen.x - (uShowOpen.x + uShowOpen.y) * t / (t + .18);
  c = displayTransform(uShowMat * (c * exp2(g)), uShowLook, uShowTint); return mix(c * 12.92, 1.055 * pow(max(c, vec3(1e-6)), vec3(1. / 2.4)) - .055, step(vec3(.0031308), c));
}
${GLARE}
/** half a step of eight bits, or the sky at dusk would show bands */ float showGrain() { return (fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(.06711056, .00583715)))) - .5) / 255.; }
`;
/** what is written instead, by the way a material is mixed with what lies behind it; c: what its own text has written */
const END = {
  /** its fourth channel: glare.js. c.a below 1: the edge of a leaf (short programs) */ solid: `o_ = vec4(onScreen(c.rgb) + showGrain(), c.a < .95 ? ${(LEAF * .9).toFixed(5)} : showGlare(c.rgb * uShowRoom.w));`,
  /** with holes, and several samples per pixel show how much of it is covered: the fourth channel has to say that */ cut: 'o_ = vec4(onScreen(c.rgb) + showGrain(), c.a);',
  /** laid over it with its alpha */ over: 'o_ = vec4(onScreen(c.rgb), c.a);',
  /** the same with its colours already multiplied */ laid: 'o_ = vec4(onScreen(c.rgb / max(c.a, 1e-4)) * c.a, c.a);',
  /** light on top of it */ glow: 'o_ = vec4(onScreen(c.rgb) * .85, c.a);',
  /** a pane: its mirror image, a = share of the light that comes through. On the screen a share t of the light is about t ^ .6 of the colour, and two lights on top of each other are less than the sum of their colours */
  pane: 'vec3 m_ = onScreen(c.rgb); float l_ = min(dot(m_, vec3(.2126, .7152, .0722)), 1.), k_ = mix(.75, 1., l_); o_ = vec4(m_ * k_, pow(clamp(c.a, 0., 1.), .6) * (1. - l_ * k_));',
  /** shade: what lies behind it is multiplied */ shade: 'o_ = vec4(pow(max(c.rgb, vec3(0.)), vec3(.6)), c.a);',
};
/** how a material is mixed */
function kind(m) {
  if (m.blending === THREE.CustomBlending) { const s = m.blendSrc, d = m.blendDst; return d === THREE.SrcColorFactor ? 'shade' : d === THREE.SrcAlphaFactor ? 'pane' : s === THREE.OneFactor && d === THREE.OneMinusSrcAlphaFactor ? 'laid' : s === THREE.OneFactor ? 'glow' : 'over'; }
  return m.blending === THREE.AdditiveBlending ? 'glow' : m.transparent ? 'over' : m.alphaToCoverage ? 'cut' : 'solid';
}
/** Gives a material of the scene its way to the screen (does nothing in the other ways to draw). map: it only draws mirror pictures; it gets the same text, so that both share one program */
export function shown(m, { map = false } = {}) {
  if (!direct) return m; const how = kind(m), out = /layout\s*\(\s*location\s*=\s*0\s*\)\s*out\s+vec4\s+(\w+)/.exec(m.fragmentShader)?.[1]; if (!out) throw new Error(`no colour in ${m.name}`);
  m.fragmentShader = `${m.fragmentShader.replace(/void main\(\)/, 'void lightMain()')}\n${TEXT}void main() { lightMain(); if (uShow < .5) return; vec4 c = ${out}, o_; ${END[how]} ${out} = o_; }`; Object.assign(m.uniforms, own);
  if (!map) mixed(m, how);
  return m;
}
/** what is drawn over a lamp weakens the number in the fourth channel, and leaves none of its own */
function mixed(m, how) {
  if (how === 'cut') { m.blending = THREE.CustomBlending; m.blendSrc = THREE.OneFactor; m.blendDst = THREE.ZeroFactor; m.blendSrcAlpha = THREE.ConstantAlphaFactor; m.blendDstAlpha = THREE.ZeroFactor; m.blendAlpha = m.userData.edged ? 1 / 255 /* furniture, not leaves: a quick picture smooths its edges like all others */ : LEAF; }
  if (how === 'over' && m.blending === THREE.NormalBlending) { m.blending = THREE.CustomBlending; m.blendSrc = THREE.SrcAlphaFactor; m.blendDst = THREE.OneMinusSrcAlphaFactor; }
  if (how === 'over' || how === 'laid') { m.blendSrcAlpha = THREE.ZeroFactor; m.blendDstAlpha = THREE.OneMinusSrcAlphaFactor; } if (how === 'pane') { m.blendSrcAlpha = THREE.ZeroFactor; m.blendDstAlpha = THREE.SrcAlphaFactor; }
  if (how === 'glow') { m.blending = THREE.CustomBlending; m.blendSrc = THREE.OneFactor; m.blendDst = THREE.OneMinusSrcColorFactor; m.blendSrcAlpha = THREE.ZeroFactor; m.blendDstAlpha = THREE.OneFactor; } // two lights on top of each other never get brighter than the screen
}
/** share of the stops of local exposure (exposure.js) that a curve per pixel may take without making the picture flat */ const SHARE = .5;
/** the values of this frame. grade, exposure, local: of the pipeline */
export function show(on, grade, exposure, local) {
  own.uShow.value = on ? 1 : 0; if (!on) return; const u = grade.uniforms, W = u.uWhite.value, E = Math.pow(2, exposure.ev), m = own.uShowMat.value.elements; for (let i = 0; i < 9; i++) m[i] = W[i] * E;
  own.uShowLook.value.copy(u.uLook.value); own.uShowTint.value.copy(u.uTint.value); const n = Math.min(1, Math.max(0, grade.white.inside)), high = grade.high ?? 0, by = i => (local.fixed ? local.fixed[i] : local.dusk[i] + (local.day[i] - local.dusk[i]) * high) * SHARE * (1 - n);
  own.uShowRoom.value.set(n, local.room[0], local.room[1] - 1, E); own.uShowOpen.value.set(by(0), by(1)); glow.inside = n; glow.strength = strength(n, high); own.uShowGlare.value = glow.strength ? share(n) : 0;
}
