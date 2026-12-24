// Synthetic stand-in for the building: 10-storey façade grid, slabs, furniture-like boxes, LED lines, fine ground lines, far terrain.
import * as THREE from 'three';
import { G, LAYER } from '../../globals.js';
import { COMMON, VERTEX } from '../../glsl/common.glsl.js';
import { SHADOWS } from '../../shadows.js';

const VERT = /* glsl */`${VERTEX} in vec4 aCol; in float aEmit; out vec3 vW, vN; out vec4 vC; out float vE;
  void main() { vec4 wp = vec4(position, 1.); vec3 n = normal;
  #ifdef USE_INSTANCING
    wp = instanceMatrix * wp; n = mat3(instanceMatrix) * n;
  #endif
    wp = modelMatrix * wp; vW = wp.xyz; vN = mat3(modelMatrix) * n; vC = aCol; vE = aEmit; gl_Position = clipPosition(vW); }`;
export const SKYGLSL = /* glsl */`uniform vec3 uHor, uZen, uGround; vec3 testSky(vec3 d) { float h = d.y; vec3 c = mix(uHor, uZen, pow(clamp(h, 0., 1.), .45)); return h < 0. ? mix(uHor * .8, uGround, clamp(-h * 6., 0., 1.)) : c; }`;
export const SKYU = { uHor: { value: new THREE.Vector3(6, 6.6, 7.2) }, uZen: { value: new THREE.Vector3(1.6, 3, 6) }, uGround: { value: new THREE.Vector3(2, 1.9, 1.7) } };
export function materials(extra = {}) {
  const main = new THREE.ShaderMaterial({ name: 'test-uber', glslVersion: THREE.GLSL3, uniforms: { ...G, ...SKYU }, vertexShader: VERT, fragmentShader: /* glsl */`${COMMON} ${SHADOWS} ${SKYGLSL}
    in vec3 vW, vN; in vec4 vC; in float vE; layout(location=0) out vec4 o;
    void main() { vec3 n = normalize(vN), v = normalize(uCamPos - vW); if (!gl_FrontFacing) n = -n; vec3 alb = vC.rgb; float rough = vC.a;
      float ao = texture(uAOTex, gl_FragCoord.xy / uResolution).r; float nl = saturate(dot(n, uSunDir)); float sh = nl > 0. ? sunShadow(vW, n) : 0.;
      vec3 amb = mix(uGround, mix(uHor, uZen, .5), n.y * .5 + .5) * PI; float inside = step(0., vW.x) * step(vW.x, 71.) * step(-27., vW.z) * step(vW.z, 0.) * step(0., vW.y) * step(vW.y, 48.);
      #ifdef AMBIENT_ONLY
        o = vec4(vec3(ao), 1.); return;
      #endif
      amb *= mix(1., .12, inside); amb += inside * uLampA.x * vec3(1., .78, .52) * .45; vec3 c = alb * INV_PI * (uSunE * nl * sh + amb * ao);
      vec3 r = reflect(-v, n); float f = .04 + .96 * pow5(1. - saturate(dot(n, v))); c += testSky(r) * f * (1. - rough) * ao * mix(1., .1, inside); c += alb * vE * uLampA.x; o = vec4(c, 1.); }`, side: THREE.FrontSide, ...extra });
  const depth = new THREE.ShaderMaterial({ name: 'test-depth', glslVersion: THREE.GLSL3, uniforms: { ...G }, vertexShader: VERT, fragmentShader: /* glsl */`${COMMON} in vec3 vN; in vec4 vC; layout(location=0) out vec4 o; void main() { vec3 n = normalize(vN); if (!gl_FrontFacing) n = -n; o = vec4(octEncode(normalize(mat3(viewMatrix) * n)), vC.a, 0.); }` });
  const shadow = new THREE.ShaderMaterial({ name: 'test-shadow', glslVersion: THREE.GLSL3, uniforms: { ...G }, vertexShader: VERT, fragmentShader: `void main() {}`, side: THREE.DoubleSide });
  const glass = new THREE.ShaderMaterial({ name: 'test-glass', glslVersion: THREE.GLSL3, uniforms: { ...G, ...SKYU }, vertexShader: VERT, fragmentShader: /* glsl */`${COMMON} ${SKYGLSL} in vec3 vW, vN; layout(location=0) out vec4 o;
    void main() { vec3 n = normalize(vN), v = normalize(uCamPos - vW); if (dot(n, v) < 0.) n = -n; float f = .06 + .94 * pow5(1. - saturate(dot(n, v))); vec3 t = textureLod(uSceneTex, gl_FragCoord.xy / uResolution, 0.).rgb * vec3(.62, .74, .78); vec3 d = reflect(-v, n); o = vec4(mix(t, testSky(d), f), 1.);
    #ifdef MIRROR // a checkered wall 40 m in front of the facade, seen in the glass; hdr.a tells the resolve how far away its mirror image is (MIRROR 2: it does not)
      if (d.z > .01) { float l = (40. - vW.z) / d.z; vec3 q = vW + d * l; if (q.y > 0. && q.y < 60.) { vec2 c = floor(q.xy * .5), e = abs(fract(q.xy * .5) - .5); float k = mod(c.x + c.y, 2.); o.rgb = mix(vec3(.25, .3, .4), vec3(6., 5., 4.), k) * (max(e.x, e.y) > .46 ? .2 : 1.); if (MIRROR == 1) o.a = 1. + length(uCamPos - vW) + l; } else if (MIRROR == 1) o.a = 6e4; }
    #endif
    }`, side: THREE.DoubleSide, depthWrite: false });
  return { main, depth, shadow, glass };
}
class Boxes {
  constructor() { this.p = []; this.n = []; this.c = []; this.e = []; }
  box(x0, y0, z0, x1, y1, z1, c = [.6, .6, .6], rough = .7, emit = 0) {
    const P = [[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0], [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]];
    for (const [a, b, d, e, n] of [[4, 5, 6, 7, [0, 0, 1]], [1, 0, 3, 2, [0, 0, -1]], [0, 4, 7, 3, [-1, 0, 0]], [5, 1, 2, 6, [1, 0, 0]], [3, 7, 6, 2, [0, 1, 0]], [0, 1, 5, 4, [0, -1, 0]]]) for (const i of [a, b, d, a, d, e]) { this.p.push(...P[i]); this.n.push(...n); this.c.push(...c, rough); this.e.push(emit); }
    return this;
  }
  quad(a, b, c, d, n, col, rough = .7, emit = 0) { for (const v of [a, b, c, a, c, d]) { this.p.push(...v); this.n.push(...n); this.c.push(...col, rough); this.e.push(emit); } return this; }
  geo() { const g = new THREE.BufferGeometry(), f = (a, s) => new THREE.BufferAttribute(new Float32Array(a), s); g.setAttribute('position', f(this.p, 3)); g.setAttribute('normal', f(this.n, 3)); g.setAttribute('aCol', f(this.c, 4)); g.setAttribute('aEmit', f(this.e, 1)); return g; }
}
export { Boxes };
export function buildScene(scene, opt = {}) {
  const M = materials(), add = (b, name) => { const m = new THREE.Mesh(b.geo(), M.main); m.name = name; m.userData.depthMaterial = M.depth; m.userData.shadowMaterial = M.shadow; scene.add(m); return m; };
  if (opt.mirror) M.glass.defines = { MIRROR: opt.mirror };
  const W = 71, D = 27, mod = 1.355, white = [.72, .71, .68], dark = [.05, .055, .06], wood = [.35, .2, .1], led = [1, .97, .92], warm = [1, .8, .55]; let rnd = 7; const R = () => ((rnd = (Math.imul(rnd, 1103515245) + 12345) >>> 0) / 4294967296);
  for (let f = 0; f < 11; f++) {
    const y = f === 0 ? 0 : 8.1 + (f - 1) * 4, h = f === 0 ? 8.1 : 4, b = new Boxes(); b.box(0, y - .35, -D, W, y, 0, [.45, .43, .4], .5); // slab
    if (f === 10) b.box(0, y + 3.65, -D, W, y + 4, 0, white);
    for (let x = 6; x < W; x += 8.13) for (const z of [-6, -14, -21]) b.box(x - .3, y, z - .3, x + .3, y + h - .35, z + .3, white);
    b.box(0, y, -D, W, y + h - .35, -D + .2, white); b.box(0, y, -9.05, W * .96, y + 2.95, -8.95, white); // back wall, corridor wall
    for (let x = 8; x < W; x += 9.4) b.box(x, y, -8.95, x + .1, y + 2.95, -.1, white);
    if (f > 0) for (let x = 1.6; x < W - 2; x += 2.35) for (const z of [-2, -6]) { b.box(x, y + 2.9, z - .06, x + 1.4, y + 2.93, z + .06, warm, .5, R() < .8 ? 4 : 0); } // ceiling strips
    for (let x = 1.4; x < W - 2; x += 2.7) for (const z of [-1.4, -4.6]) { const c = R() < .5 ? wood : white; b.box(x, y + .72, z - .7, x + 1.4, y + .745, z, c, .4); for (const [a, q] of [[.03, .03], [1.34, .03], [.03, .64], [1.34, .64]]) b.box(x + a, y, z - q - .03, x + a + .03, y + .72, z - q, dark, .3); b.box(x + .45, y + .95, z - .5, x + 1., y + 1.28, z - .47, dark, .2); b.box(x + .45, y + .43, z - 1.2, x + .9, y + .48, z - .8, [.2, .25, .3]); for (const [a, q] of [[.46, .82], [.86, .82], [.46, 1.17], [.86, 1.17]]) b.box(x + a, y, z - q - .02, x + a + .02, y + .43, z - q, dark, .3); b.box(x + .45, y + .48, z - 1.22, x + .9, y + .95, z - 1.19, [.2, .25, .3]); }
    add(b, 'L' + f);
    const fr = new Boxes(); for (let x = 0; x <= W + .01; x += mod) fr.box(x - .025, y - .35, .0, x + .025, y + h - .35, .12, [.35, .36, .38], .35); fr.box(0, y - .37, 0, W, y - .3, .1, [.3, .31, .33], .35); fr.box(0, y + .0, 0, W, y + .05, .1, [.3, .31, .33], .35); fr.box(0, y + h - 1.05, 0, W, y + h - 1., .1, [.3, .31, .33], .35); add(fr, 'F' + f);
    if (f > 0 && !opt.noglass) { const g = new Boxes(); for (let x = 0; x < W - mod; x += mod) g.quad([x, y - .3, .03], [x + mod, y - .3, .03], [x + mod, y + 3.6, .03], [x, y + 3.6, .03], [0, 0, 1], [1, 1, 1]); const m = new THREE.Mesh(g.geo(), M.glass); m.layers.set(LAYER.GLASS); m.userData.shadowMaterial = null; scene.add(m); }
  }
  const L = new Boxes(); for (const [x0, y0, x1, y1] of [[23.9, 7.9, 71, 8], [23.9, 48.1, 71, 48.2], [23.8, 7.9, 23.9, 48.2], [15.5, 7.9, 15.6, 51], [0, 51, 15.6, 51.1]]) L.box(x0, y0, .13, x1, y1, .2, led, .5, 8); L.box(4, 38, .2, 4.4, 42, .3, [1, .9, .7], .5, 5); L.box(6, 38, .2, 6.1, 42, .3, [1, .9, .7], .5, 12); add(L, 'led');
  const gr = new Boxes(); gr.quad([-300, -.9, 300], [400, -.9, 300], [400, -.9, -300], [-300, -.9, -300], [0, 1, 0], [.16, .16, .165], .8); gr.box(-6, -.9, -34, 78, 0, 12, [.42, .4, .37], .7); // plaza
  for (let x = -5; x < 78; x += 1.2) gr.quad([x, .004, 12], [x + .012, .004, 12], [x + .012, .004, .5], [x, .004, .5], [0, 1, 0], [.1, .1, .1], .9); for (let z = 1; z < 12; z += 1.2) gr.quad([-6, .004, z + .012], [78, .004, z + .012], [78, .004, z], [-6, .004, z], [0, 1, 0], [.1, .1, .1], .9);
  for (let x = -200; x < 300; x += 6) { gr.quad([x, -.896, 40.1], [x + 3, -.896, 40.1], [x + 3, -.896, 39.95], [x, -.896, 39.95], [0, 1, 0], [.8, .8, .8], .6); gr.quad([x, -.896, 32.1], [x + 3, -.896, 32.1], [x + 3, -.896, 31.95], [x, -.896, 31.95], [0, 1, 0], [.8, .8, .8], .6); }
  gr.box(-200, -.9, 24, 300, -.75, 24.3, [.7, .7, .68], .8); for (let x = -40; x < 110; x += 2) gr.box(x, -.75, 24.1, x + .05, .35, 24.15, [.5, .5, .5], .4); gr.box(-40, .3, 24.1, 110, .35, 24.15, [.5, .5, .5], .4); gr.box(-40, -.2, 24.11, 110, -.17, 24.14, [.5, .5, .5], .4); for (let x = -40; x < 110; x += .14) gr.box(x, -.7, 24.115, x + .012, .3, 24.13, [.5, .5, .5], .4); add(gr, 'ground');
  const near = new Boxes(); for (const [x, z] of [[-14, 50], [-10, 56], [2, 30], [30, 20]]) { near.box(x - .06, -.9, z - .06, x + .06, 7, z + .06, [.3, .3, .32], .4); near.box(x - .06, 6.9, z - .06, x + 1.6, 7, z + .06, [.3, .3, .32], .4); near.box(x + 1.1, 6.82, z - .12, x + 1.6, 6.9, z + .12, warm, .5, 30); } near.box(-12, -.9, 44, -7.6, .5, 45.8, [.5, .05, .04], .25); near.box(4, 0, 6, 6, .9, 7, white, .6); add(near, 'near');
  if (opt.canopy) { const c = new Boxes(); c.box(2, 0, 14, 34, 5, 14.3, white).box(2, 4.4, 14.3, 34, 5, 14.8, dark); add(c, 'canopy'); } // wall under an overhang: shadow edge at grazing sun
  if (opt.far !== false) { // far terrain to 30 km, plus thin layers close to each other to expose z-fighting
    const g = new THREE.PlaneGeometry(60000, 60000, 160, 160).rotateX(-Math.PI / 2), p = g.attributes.position, n = p.count, c = new Float32Array(n * 4), e = new Float32Array(n); for (let i = 0; i < n; i++) { const x = p.getX(i), z = p.getZ(i), r = Math.hypot(x, z); p.setY(i, -12 - (r < 900 ? 4 : 0) + Math.max(0, r - 1500) * .045 * (.5 + .5 * Math.sin(x * .0011) * Math.cos(z * .0013))); c.set([.12, .16, .07, .95], i * 4); } g.computeVertexNormals(); g.setAttribute('aCol', new THREE.BufferAttribute(c, 4)); g.setAttribute('aEmit', new THREE.BufferAttribute(e, 1)); g.deleteAttribute('uv');
    const m = new THREE.Mesh(g, M.main); m.name = 'far'; m.userData.depthMaterial = M.depth; m.userData.shadowMaterial = null; scene.add(m);
    const w = new Boxes(); for (let i = 0; i < 60; i++) { const x = -9000 + i * 300, z = -8000; w.quad([x, 0, z], [x + 150, 0, z], [x + 150, 700, z], [x, 700, z], [0, 0, 1], [.5, .2, .1], .9); w.quad([x, 0, z - 4], [x + 150, 0, z - 4], [x + 150, 700, z - 4], [x, 700, z - 4], [0, 0, 1], [.1, .2, .6], .9); } const wm = add(w, 'zfar'); wm.userData.shadowMaterial = null; }
  const sky = new THREE.Mesh(new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(new Float32Array([-1, -1, 0, 3, -1, 0, -1, 3, 0]), 3)), new THREE.ShaderMaterial({ name: 'test-sky', glslVersion: THREE.GLSL3, uniforms: { ...G, ...SKYU }, depthWrite: false, depthFunc: THREE.LessEqualDepth, vertexShader: `uniform float uClipFar; out vec2 vP; void main() { vP = position.xy; gl_Position = vec4(position.xy, uClipFar, 1.); }`,
    fragmentShader: `${COMMON} ${SKYGLSL} in vec2 vP; layout(location=0) out vec4 o; void main() { vec4 p = uInvViewProj * vec4(vP, uClipFar < .5 ? .5 : -.5, 1.); vec3 d = normalize(p.xyz / p.w - uCamPos); o = vec4(testSky(d), 1.); }` })); sky.frustumCulled = false; sky.renderOrder = 1000; sky.userData.depthMaterial = null; sky.userData.shadowMaterial = null; scene.add(sky);
  return M;
}
