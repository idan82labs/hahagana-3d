// Sun shadows of the open country, about 1.7 km around the building: one height picture along the sun rays ("the highest thing on the way to the sun"), drawn on the
// ground plane so that a texel has the same size everywhere. Redrawn only when the sun has moved. Casters: far houses, neighbours, the building itself (boxes), trees, masts.
import * as THREE from 'three';
import { G } from '../render/globals.js';

export const FAR_SHADOW = /* glsl */`
uniform highp sampler2DShadow uFarSh; uniform vec4 uFarShA, uFarShB; // A: x, y shear per metre of height, z reference height, w 1 = valid; B: centre x, z, half size, texel (m)
const vec2 FAR_SH_Y = vec2(-60., 760.);
float farShadow(vec3 p, vec3 n) { // 1 = in the sun
  if (uFarShA.w < .5) return 1.;
  p += n * uFarShB.w * 1.1; p.y += .25; vec2 g = (p.xz - uFarShA.xy * (p.y - uFarShA.z) - uFarShB.xy) / (2. * uFarShB.z), e = abs(g); float m = max(e.x, e.y); if (m > .497) return 1.;
  float z = (FAR_SH_Y.y - p.y) / (FAR_SH_Y.y - FAR_SH_Y.x), t = uFarShB.w / (2. * uFarShB.z); g += .5;
  float s = texture(uFarSh, vec3(g + vec2(-.75, -.25) * t, z)) + texture(uFarSh, vec3(g + vec2(.25, -.75) * t, z)) + texture(uFarSh, vec3(g + vec2(.75, .25) * t, z)) + texture(uFarSh, vec3(g + vec2(-.25, .75) * t, z));
  return mix(s * .25, 1., smoothstep(.45, .495, m));
}
`;

const HEAD = /* glsl */`precision highp float; uniform vec4 uFarShA, uFarShB; uniform vec3 uSun;
vec4 sunClip(vec3 p) { vec2 g = (p.xz - uFarShA.xy * (p.y - uFarShA.z) - uFarShB.xy) / uFarShB.z; return vec4(g, (760. - p.y) / 820. * 2. - 1., 1.); }`;
const SOLID = [`${HEAD} in vec3 position; void main() { gl_Position = sunClip(position); }`, `precision highp float; out vec4 o; void main() { o = vec4(1.); }`];
const TREE = [`${HEAD} in vec3 position; in vec4 aT, aA; out vec2 vUV;
void main() { // the card stands square to the sun, as high and wide as the crown looks from there
  vec3 p = vec3(aT.x, aT.z, -aT.y), r = normalize(vec3(uSun.z, 0., -uSun.x)), u = cross(uSun, r); float R = aA.x * 12. * 1.04, c = length(uSun.xz), h = sqrt(aT.w * c * aT.w * c + 4. * R * R * uSun.y * uSun.y); vec2 k = position.xy;
  float s = floor(aA.y * 255. + .5), v = aA.w > .5 ? 1. : 0., fl = fract(aA.w * 7.3) > .5 ? 1. : -1.; vUV = vec2((s * 2. + v + .5 + k.x * fl * .49) / 16., (fract(aA.w * 3.17) > .5 ? .5 : 0.) + .003 + k.y * .494); gl_Position = sunClip(p + vec3(0., aT.w * .52, 0.) + r * (k.x * R) + u * ((k.y - .5) * h)); }`,
`precision highp float; uniform sampler2D uCardA; in vec2 vUV; out vec4 o; void main() { if (texture(uCardA, vUV).a < .42) discard; o = vec4(1.); }`];

export function createFarShadow(renderer, { size = 3072, half = 1700, centre = [0, 0], cards }) {
  const depth = new THREE.DepthTexture(size, size, THREE.UnsignedShortType); depth.compareFunction = THREE.LessEqualCompare; depth.minFilter = depth.magFilter = THREE.LinearFilter;
  const none = new THREE.DepthTexture(1, 1, THREE.UnsignedShortType); none.compareFunction = THREE.LessEqualCompare; none.minFilter = none.magFilter = THREE.LinearFilter; none.needsUpdate = true; // bound until the first picture exists: the sampler needs a depth texture with compare mode
  const rt = new THREE.WebGLRenderTarget(size, size, { format: THREE.RedFormat, type: THREE.UnsignedByteType, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, depthTexture: depth, generateMipmaps: false });
  const A = { value: new THREE.Vector4(0, 0, 40, 0) }, B = { value: new THREE.Vector4(centre[0], centre[1], half, 2 * half / size) }, uSun = { value: new THREE.Vector3(0, 1, 0) }, scene = new THREE.Scene(), cam = new THREE.Camera(), at = new THREE.Vector3(), tex = { value: none }; scene.matrixWorldAutoUpdate = false;
  const mk = ([v, f], side) => new THREE.RawShaderMaterial({ glslVersion: THREE.GLSL3, vertexShader: v, fragmentShader: f, side, uniforms: { uFarShA: A, uFarShB: B, uSun, uCardA: cards } }), M = { solid: mk(SOLID, THREE.DoubleSide), tree: mk(TREE, THREE.DoubleSide) };
  return {
    scene, uniforms: { uFarSh: tex, uFarShA: A, uFarShB: B }, /** there is a picture, and a sun for it */ get there() { return A.value.w > .5 && G.uSunDir.value.y >= .02; },
    add(kind, geometry) { const m = new THREE.Mesh(geometry, M[kind]); m.frustumCulled = false; m.matrixAutoUpdate = false; scene.add(m); },
    /** draws the picture again when the light has turned by more than `min` (radians); returns true if it did */
    update(min = .004) {
      const d = G.uSunDir.value; if (d.y < .02) { A.value.w = 0; tex.value = none; at.set(0, 0, 0); return false; } if (at.lengthSq() && at.angleTo(d) < min) return false;
      at.copy(d); uSun.value.copy(d).normalize(); const y = Math.max(.05, d.y); A.value.set(d.x / y, d.z / y, 40, 1); const p = renderer.getRenderTarget(), face = renderer.getActiveCubeFace(), mip = renderer.getActiveMipmapLevel(), ac = renderer.autoClear, sc = renderer.getScissorTest();
      renderer.autoClear = false; renderer.setRenderTarget(rt); renderer.clear(true, true, false); renderer.render(scene, cam); renderer.setRenderTarget(p, face, mip); renderer.autoClear = ac; renderer.setScissorTest(sc); tex.value = depth; return true;
    },
    texture: depth, dispose() { rt.dispose(); none.dispose(); depth.dispose(); Object.values(M).forEach(m => m.dispose()); },
  };
}
