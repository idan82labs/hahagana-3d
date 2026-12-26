// Small helpers for off-screen passes (own full-screen triangle, restores the renderer state it touches).
import * as THREE from 'three';
const tri = new THREE.BufferGeometry(); tri.setAttribute('position', new THREE.BufferAttribute(new Float32Array([-1, -1, 0, 3, -1, 0, -1, 3, 0]), 3));
const cam = new THREE.Camera(), scene = new THREE.Scene(), mesh = new THREE.Mesh(tri, new THREE.MeshBasicMaterial()); mesh.frustumCulled = false; scene.add(mesh); scene.matrixWorldAutoUpdate = false;
const VERT = 'out vec2 vUv; void main() { vUv = position.xy * .5 + .5; gl_Position = vec4(position.xy, 0., 1.); }';

export const float = x => { const s = String(+(+x).toPrecision(9)); return /[.e]/.test(s) ? s : s + '.'; };
export const vec = a => `vec${a.length}(${Array.from(a).map(float).join(', ')})`;
/** full-screen material; `uniforms` objects are shared by reference */
export function pass(name, fragmentShader, uniforms = {}, extra = {}) { return new THREE.ShaderMaterial({ name: 'sky:' + name, glslVersion: THREE.GLSL3, vertexShader: VERT, fragmentShader, uniforms, depthTest: false, depthWrite: false, blending: THREE.NoBlending, toneMapped: false, ...extra }); }
/** passes as meshes, for the programs that are made ahead of time (pipeline.js, ahead) */ export const meshes = passes => passes.map(m => new THREE.Mesh(tri, m));
/** draw into target (layer = cube face / array layer / 3D slice, mip level) */
export function draw(renderer, material, target, layer = 0, mip = 0) { mesh.material = material; renderer.setRenderTarget(target, layer, mip); renderer.render(scene, cam); }
/** run fn() with the renderer in a neutral state and restore it afterwards */
export function guard(renderer, fn) {
  const rt = renderer.getRenderTarget(), face = renderer.getActiveCubeFace(), mip = renderer.getActiveMipmapLevel(), ac = renderer.autoClear, sm = renderer.shadowMap.autoUpdate; renderer.autoClear = false; renderer.shadowMap.autoUpdate = false;
  try { return fn(); } finally { renderer.autoClear = ac; renderer.shadowMap.autoUpdate = sm; renderer.setRenderTarget(rt, face, mip); }
}
const base = { type: THREE.HalfFloatType, format: THREE.RGBAFormat, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter, depthBuffer: false, stencilBuffer: false, generateMipmaps: false };
export const target2D = (w, h, o = {}) => new THREE.WebGLRenderTarget(w, h, { ...base, ...o });
export const targetArray = (w, h, d, o = {}) => { const t = new THREE.WebGLArrayRenderTarget(w, h, d, { ...base, ...o }); fix(t, o); return t; };
export const target3D = (w, h, d, o = {}) => { const { wrapR, ...q } = o, t = new THREE.WebGL3DRenderTarget(w, h, d, { ...base, ...q }); fix(t, o); return t; };
const fix = (t, o) => { const x = t.texture, p = { ...base, ...o }; x.type = p.type; x.format = p.format; x.minFilter = p.minFilter; x.magFilter = p.magFilter; x.generateMipmaps = p.generateMipmaps; for (const k of ['wrapS', 'wrapT', 'wrapR']) if (p[k]) x[k] = p[k]; };
/** float32 -> half float bits */
export const toHalf = THREE.DataUtils.toHalfFloat;
// direction of texel p in [-1,1]^2 of cube face i, OpenGL convention: texture(cube, dir) needs no flips
export const FACE_DIR = /* glsl */`vec3 faceDir(int f, vec2 p) { return f == 0 ? vec3(1., -p.y, -p.x) : f == 1 ? vec3(-1., -p.y, p.x) : f == 2 ? vec3(p.x, 1., p.y) : f == 3 ? vec3(p.x, -1., -p.y) : f == 4 ? vec3(p.x, -p.y, 1.) : vec3(-p.x, -p.y, -1.); }`;
/** cameras that rasterise geometry into the same faces (for the far view hook) */
export function faceCameras(near, far, pos) {
  const L = [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], UP = [[0, -1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1], [0, -1, 0], [0, -1, 0]];
  return L.map((l, i) => { const c = new THREE.PerspectiveCamera(90, 1, near, far); c.position.copy(pos); c.up.set(...UP[i]); c.lookAt(pos.x + l[0], pos.y + l[1], pos.z + l[2]); c.updateMatrixWorld(true); return c; });
}
