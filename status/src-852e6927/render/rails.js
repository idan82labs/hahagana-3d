// Phones: how the thin bars of the house are drawn from afar (what counts as one, and why: src/world/lib/rails.js).
// Each is a ribbon on the screen. Of a box the eye sees at most two long sides, which meet in the edge that is nearest to it. The three edges that bound them are projected as lines, and a pixel takes of either side what the two lines leave
// of it: exactly the area, whether the bar is five pixels wide or a tenth of one. So a rail is a line without gaps, as strong as it is wide, and it looks the same wherever it lies between the pixels: nothing flickers when the view moves.
// The light is that of the other surfaces (glsl/lite.glsl.js), found at both ends, the shade of the sun at every pixel. Drawn after the panes and mixed with what is there; the depth buffer still decides about everything that is solid.
// Light strips shine as well, and the glare around them (glare.js) has to stay: its number goes into the fourth channel as the constant of the blending, so it is weakened by the share of the pixel like the light itself. One mesh for each kind of lamp therefore.
import * as THREE from 'three';
import { G } from './globals.js';
import { COMMON, VERTEX } from './glsl/common.glsl.js';
import { OUTSIDE } from './glsl/lite.glsl.js';
import { SKY } from './sky.js';
import { shown } from './direct.js'; import { glareOf } from './glare.js';
import { houseOf } from '../core/house.js';

const VS = /* glsl */`${COMMON}${VERTEX}${SKY}${OUTSIDE}
uniform highp usampler2D uBars; uniform ivec4 uEnds; /* of the four groups */ uniform ivec2 uOf; /* rows of one order, storey */ uniform vec3 uMid; /* the middle of the house (x, z) · 1: the storeys above and below are where they belong */ uniform vec3 uGlow; /* what a lamp of the façade shines by itself */
out vec3 vFront, vFrontSun, vSide, vSideSun, vAt, vOut; flat out vec3 lEdge, lFront, lSide, lNext; flat out vec3 vPart; // the nearest edge, the far edge of either side, that of the bar on top; the area of a pixel along the lines, which one the bar on top begins at
vec2 envShort(float nv, float r) { vec4 q = r * vec4(-1., -.0275, -.572, .022) + vec4(1., .0425, 1.04, -.04); float a = min(q.x * q.x, exp2(-9.28 * nv)) * q.x + q.y; return vec2(-1.04, 1.04) * a + q.zw; }
vec3 bounces(float ao, vec3 c) { vec3 a = 2.0404 * c - .3324, b = -4.7951 * c + .6417, d = 2.7552 * c + .6903; return max(vec3(ao), ((ao * a + b) * ao + d) * ao); }
/** light of one side: c its colour (root) and shade in the corners, m roughness, metal, reflectance; sun: what the sun adds where nothing stands in its way */
vec3 lit(vec3 p, vec3 loc, vec3 n, vec4 c, vec3 m, vec3 V, out vec3 sun) {
  vec3 alb = c.rgb * c.rgb; float rough = m.x, nv = clamp(abs(dot(n, V)), 1e-3, 1.), sky; vec3 E = outdoorLight(p, n, sky); if (uLampA.z > .01 && uOf.y > 0) E += balconyLight(loc, uOf.y, n) * uLampA.z; E *= bounces(c.a, alb);
  vec3 R = normalize(mix(n, reflect(-V, n), 1. - rough * rough * rough)), Lr = envRadiance(R, rough); if (R.y < .25) { float s = rough * rough; Lr = mix(Lr, groundRadiance(p, normalize(vec3(R.x, min(R.y, -.03), R.z)), s), smoothstep(-.02 - s * .5, .02 + s * .5, -R.y)); }
  vec3 F0 = mix(vec3(.08 * m.z), alb, m.y); vec2 ab = envShort(nv, rough); vec3 Fr = (F0 * ab.x + min(50. * max3(F0), 1.) * ab.y) * (1. + F0 * (1. / max(ab.x + ab.y, .05) - 1.)), diff = alb * (1. - m.y) * (1. - max3(Fr));
  float so = clamp(pow(nv + c.a, exp2(-16. * rough - 1.)) - 1. + c.a, 0., 1.) * sq(clamp(1. + dot(R, n), 0., 1.)), nl = dot(n, uSunDir); sun = vec3(0.);
  if (uSunE.g > 0. && nl > 0.) { vec3 H = normalize(V + uSunDir); float nh = clamp(dot(n, H), 0., 1.), vh = clamp(dot(V, H), 0., 1.), a = min(rough * rough + .0023, 1.), a2 = a * a, d = (nh * a2 - nh) * nh + 1., vis = .5 / max(mix(2. * nl * nv, nl + nv, a), 1e-4); vec3 F = F0 + (min(50. * max3(F0), 1.) - F0) * pow5(1. - vh); sun = (diff * INV_PI + min(a2 / (PI * d * d), 4e3) * vis * F) * uSunE * nl; }
  return diff * E * INV_PI + Fr * Lr * so;
}
vec4 mixed4(uint u) { return vec4(uvec4(u, u >> 8, u >> 16, u >> 24) & 255u) / 255.; }
vec2 onto(vec4 c) { return (c.xy / c.w * .5 + .5) * uResolution; }
/** the line through two points of the screen: distance of a pixel from it = dot(line, vec3(place, 1)) */
vec3 through(vec2 a, vec2 b) { vec2 d = b - a, n = vec2(-d.y, d.x) / max(length(d), 1e-4); return vec3(n, -dot(n, a)); }
void main() {
  // which bar: the far ones first (packBars)
  vec2 at = uCamPos.xz - uMid.xy; int i = gl_InstanceID, first = i < uEnds.x ? 0 : i < uEnds.y ? uEnds.x : i < uEnds.z ? uEnds.y : uEnds.z, end = i < uEnds.x ? uEnds.x : i < uEnds.y ? uEnds.y : i < uEnds.z ? uEnds.z : uEnds.w; if (at.x < 0.) i = first + end - 1 - i;
  ivec2 k = ivec2((i & 255) * 4, (i >> 8) + (at.x * at.y < 0. ? uOf.x : 0)); uvec4 q0 = texelFetch(uBars, k, 0), q1 = texelFetch(uBars, k + ivec2(1, 0), 0), q2 = texelFetch(uBars, k + ivec2(2, 0), 0), q3 = texelFetch(uBars, k + ivec2(3, 0), 0);
  vec3 A = uintBitsToFloat(q0.xyz), B = uintBitsToFloat(q1.xyz); vec2 h0 = unpackSnorm2x16(q2.x), h1 = unpackSnorm2x16(q2.y), h2 = unpackSnorm2x16(q2.z); vec3 u = vec3(h0, h1.x) * .25, v = vec3(h1.y, h2) * .25; uint notes = q0.w >> 24;
  mat3 turn = mat3(modelMatrix); vec3 eye = uCamPos - (modelMatrix * vec4(A, 1.)).xyz, U = turn * u, V = turn * v; float a = dot(U, eye) / dot(U, U), b = dot(V, eye) / dot(V, V), s = a < 0. ? -1. : 1., t = b < 0. ? -1. : 1.; // place of the eye in half widths
  int iu = s > 0. ? 0 : 1, iv = t > 0. ? 2 : 3, into = int(notes >> 4 & 7u) - 1; vec4 cu = mixed4(q3[iu]), cv = mixed4(q3[iv]); bool placed = uMid.z > .5, eu = abs(a) > 1., ev = abs(b) > 1., su = eu && cu.a > 0. && !(placed && (notes >> iu & 1u) != 0u), sv = ev && cv.a > 0. && !(placed && (notes >> iv & 1u) != 0u);
  gl_Position = vec4(2., 2., 2., 1.); vFront = vFrontSun = vSide = vSideSun = vAt = vOut = vec3(0.); lEdge = lFront = lSide = lNext = vPart = vec3(0.); if (!su && !sv || eu && into == iu || ev && into == iv) return;
  // its edges on the screen
  mat4 M = projectionMatrix * viewMatrix; vec4 cA = M * (modelMatrix * vec4(A, 1.)), cB = M * (modelMatrix * vec4(B, 1.)), Mu = M * vec4(U, 0.), Mv = M * vec4(V, 0.), eA = cA + Mu * s + Mv * t, eB = cB + Mu * s + Mv * t; if (min(cA.w, cB.w) < 1.) return;
  vec4 fA = sv ? cA - Mu * s + Mv * t : eA, fB = sv ? cB - Mu * s + Mv * t : eB, gA = su ? cA + Mu * s - Mv * t : eA, gB = su ? cB + Mu * s - Mv * t : eB; vec2 e0 = onto(eA), e1 = onto(eB), f0 = onto(fA), f1 = onto(fB), g0 = onto(gA), g1 = onto(gB); if (distance(e0, e1) < .5) return;
  lEdge = through(e0, e1); float du = dot(lEdge, vec3((g0 + g1) * .5, 1.)), dv = dot(lEdge, vec3((f0 + f1) * .5, 1.)), o = abs(du) > abs(dv) ? sign(du) : -sign(dv); if (o == 0.) return; lEdge *= o; // from the front (−) to the side (+)
  lFront = through(f0, f1); if (dot(lFront.xy, lEdge.xy) < 0.) lFront = -lFront; lSide = through(g0, g1); if (dot(lSide.xy, lEdge.xy) < 0.) lSide = -lSide; vec2 n = abs(lEdge.xy); vPart = vec3(max(n.x, n.y), max(min(n.x, n.y), .02), 0.);
  if (placed && (notes & 128u) != 0u) { // the next storey lays another one on top of it, which is drawn afterwards: this one has to know how much of the pixel that will take
    bool byU = (abs(u.y) > abs(v.y)); vec3 w = byU ? U : V, x = byU ? V * t : U * s; float up = w.y > 0. ? 1. : -1., h = (byU ? a : b) * up, gap = .004 / length(w); vec4 Mw = M * vec4(w * up, 0.) * (3. + gap), Mx = M * vec4(x, 0.) * (h > 3. + gap ? -1. : 1.); vec2 n0 = onto(cA + Mw + Mx), n1 = onto(cB + Mw + Mx);
    lNext = through(n0, n1); if (dot(lNext.xy, lEdge.xy) < 0.) lNext = -lNext; if (byU ? sv : su) vPart.z = h > 1. || (byU ? s : t) == up ? 1. : 2.; if (!byU && vPart.z > 0.) vPart.z = 3. - vPart.z; }
  // the ribbon: a corner of the far edge of either side, half a pixel farther out, and one of the nearest edge, at both ends
  bool far_ = position.x > .5; vec4 c = far_ ? eB : eA; vec2 p = far_ ? e1 : e0; float rim = (vPart.x + vPart.y) * .5 + .02; if (position.y < -.5) p = (far_ ? f1 : f0) - lFront.xy * rim; else if (position.y > .5) p = (far_ ? g1 : g0) + lSide.xy * rim;
  gl_Position = vec4((p / uResolution * 2. - 1.) * c.w, projectionMatrix[3][2] * 1.0007 - projectionMatrix[2][2] * c.w, c.w); // a hair nearer than it is, or the wall that it is fixed to would hide half of it
  vec3 loc = (far_ ? B : A) + u * s + v * t, w = (modelMatrix * vec4(loc, 1.)).xyz, way = uCamPos - w, nu = normalize(U) * s, nv = normalize(V) * t, m = mixed4(q0.w).xyz; float d = length(way); way /= d; vec3 T = d < 20. ? vec3(1.) : aerialTransmittance(d * .001, -way.y * d * .001), haze = applyAerial(vec3(0.), w), sun;
  vec3 glow = uGlow * uLampA.z; if (sv) { vFront = (lit(w, loc, nv, cv, m, way, sun) + glow) * T + haze; vFrontSun = sun * T; } if (su) { vSide = (lit(w, loc, nu, cu, m, way, sun) + glow) * T + haze; vSideSun = sun * T; }
  vAt = w; vOut = nu * (su ? max(dot(nu, uSunDir), 0.) + .01 : 0.) + nv * (sv ? max(dot(nv, uSunDir), 0.) + .01 : 0.);
}`;

const FS = /* glsl */`${COMMON} uniform vec4 uPane; layout(location=0) out vec4 o;
in vec3 vFront, vFrontSun, vSide, vSideSun, vAt, vOut; flat in vec3 lEdge, lFront, lSide, lNext; flat in vec3 vPart;
/** share of a square pixel that lies beyond a line; x: distance of its middle from it, vPart.xy: how wide the pixel is across the line, along the longer and along the shorter of the two directions */
float half2(float x) { x = max(x, 0.); return x * x; }
float beyond_(float x) { float a = vPart.x, b = vPart.y, p = (a + b) * .5, q = (a - b) * .5; return x >= p ? 1. : x <= -p ? 0. : (half2(x + p) - half2(x + q) - half2(x - q)) / (2. * a * b); }
/** does the sun get there? The first cascade that holds the place, one filtered look, a step away from the bar's own shade */
float sunAt(vec3 w, vec3 n) {
  for (int c = 0; c < 4; c++) { if (c >= uShadowCount) return 1.; if (uShadowBox[c].z < .5) continue; float texel = uShadowTexel[c]; vec3 q = (uShadowMat[c] * vec4(w + n * (texel * 1.5) + uSunDir * (.02 + texel * .25 + uShadowBox[c].y * 1.2e-5), 1.)).xyz; vec2 a = abs(q.xy - .5); if (max(a.x, a.y) < .488 && q.z > 0. && q.z < 1.) return mix(1., textureGrad(uShadowTex, vec4(q.xy, float(c), q.z), vec2(0.), vec2(0.)), uShadowPar.y); }
  return 1.;
}
void main() {
  vec3 p = vec3(gl_FragCoord.xy, 1.); float e = beyond_(dot(lEdge, p)), f = beyond_(dot(lFront, p)), g = beyond_(dot(lSide, p)), front = max(f - e, 0.), side = max(e - g, 0.), a = front + side; if (a < .004) { o = vec4(0.); return; }
  float s = uSunE.g > 0. ? sunAt(vAt, normalize(vOut)) : 0.; vec3 c = ((vFront + vFrontSun * s) * front + (vSide + vSideSun * s) * side) / a; if (uPane.w < .5) c *= uPane.rgb; /* seen from a room */
  if (vPart.z > .5) { float x = beyond_(dot(lNext, p)), next = max(vPart.z < 1.5 ? g - x : x - f, 0.); a = min(a / max(1. - next, .05), 1.); } // lies below the one that comes later, not behind it
  o = vec4(c, min(a, 1.));
}`;

/** ctx.materials.uniforms: the maps of the light outside */
export function createRails(ctx) {
  const house = houseOf(ctx), [x, y] = house.extent.c, shape = new THREE.InstancedBufferGeometry(); shape.setAttribute('position', new THREE.BufferAttribute(new Float32Array([0, -1, 0, 1, -1, 0, 0, 0, 0, 1, 0, 0, 0, 1, 0, 1, 1, 0]), 3)); shape.setIndex([0, 1, 3, 0, 3, 2, 2, 3, 5, 2, 5, 4]);
  const table = d => { const t = new THREE.DataTexture(d.data, d.width, d.height, THREE.RGBAIntegerFormat, THREE.UnsignedIntType); t.internalFormat = 'RGBA32UI'; t.minFilter = t.magFilter = THREE.NearestFilter; t.generateMipmaps = false; t.needsUpdate = true; return t; };
  return {
    /** bars: of packBars(), glow: light of a lamp, kilonits; level: its number and name. One for every storey that wears them */
    mesh(bars, i, level) { const { glow } = bars;
      const g = new THREE.InstancedBufferGeometry(); g.setAttribute('position', shape.attributes.position); g.setIndex(shape.index); g.instanceCount = bars.n; bars.table ??= table(bars);
      const m = new THREE.Mesh(g, shown(new THREE.ShaderMaterial({ name: 'rails', glslVersion: THREE.GLSL3, transparent: true, depthWrite: false, side: THREE.DoubleSide, forceSinglePass: true, toneMapped: false, uniforms: { ...G, ...ctx.materials.uniforms, uBars: { value: bars.table }, uEnds: { value: new THREE.Vector4(...bars.ends) }, uOf: { value: new THREE.Vector2(bars.rows, i) }, uMid: { value: new THREE.Vector3(x, -y, 1) }, uGlow: { value: new THREE.Vector3(...(glow || [0, 0, 0])) } }, vertexShader: VS, fragmentShader: FS })));
      const s = bars.box.getBoundingSphere(new THREE.Sphere()), at = new THREE.Vector3(); m.name = 'rails'; m.renderOrder = -1 + i * .01 + (glow ? .005 : 0); /* the lower storey first, before the glow of the signs */ m.userData = { overGlass: true, shadowMaterial: null, depthMaterial: null, level, unseen: true, bounds: { get center() { return at.copy(s.center).applyMatrix4(m.matrixWorld); }, radius: s.radius } };
      if (glow) { const q = m.material, u = q.uniforms; q.blendSrcAlpha = THREE.ConstantAlphaFactor; m.onBeforeRender = () => { const k = u.uLampA.value.z * u.uShowRoom.value.w; q.blendAlpha = glareOf(glow.map(v => v * k), u.uShowGlare.value); }; } return m;
    },
    /** are the storeys above and below where they belong? */ placed(m, yes) { m.material.uniforms.uMid.value.z = yes ? 1 : 0; },
  };
}
