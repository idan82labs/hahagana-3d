// Frame graph: cached sun cascades -> depth/normal prepass -> GTAO -> opaque HDR + sky -> blurred scene copy -> glass -> TAA (up-sampling)
// -> auto exposure, bloom -> grade -> canvas. Interfaces: render/README.md. Phones with WebGL draw everything once: straight(), direct.js; while the view moves with a shorter shader and fewer pixels: quick.js.
// All draws of a frame are issued from ONE `renderer.render(driver)` call: three.js uploads buffers for a flat list of proxies, then
// `driver.onAfterRender` walks our own culled, state-sorted lists with `renderBufferDirect`. That avoids a scene traversal, a sort and a
// frustum test per pass and leaves us in control of materials, order and render targets.
import * as THREE from 'three';
import { G, LAYER } from './globals.js';
import { COMMON, VERTEX } from './glsl/common.glsl.js';
import { createShadows, planSlices, readFrustum, slicesOf, SHADOWS } from './shadows.js';
import { createGTAO } from './gtao.js';
import { createSignGlow } from './sign_glow.js';
import { createTAA } from './taa.js';
import { createTAALite } from './taa_lite.js';
import { createExposure, createLocalExposure } from './exposure.js';
import { TYPES } from './glsl/glass_optics.glsl.js';
import { createBloom, createBloomLite } from './bloom.js';
import { createGrade } from './grade.js';
import { createGate } from './gate.js';
import { createQuick } from './quick.js';
import { direct, lean, lite as short, apple, tight } from '../core/quality.js'; import { cardOf } from '../core/version.js'; import { show } from './direct.js'; import { houseOf } from '../core/house.js';

const FS_VERT = /* glsl */`out vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0., 1.); }`;
const NOOP = THREE.Object3D.prototype.onBeforeRender, EMPTY = Object.freeze([]);
const STAGES = ['beforeShadows', 'cascade', 'afterPrepass', 'afterOpaque', 'afterGlass', 'afterTAA', 'overlay'];
const _s = new THREE.Sphere(), _v = new THREE.Vector3(), _m = new THREE.Matrix4();

/** 64x64 blue noise (void and cluster), ~25 ms once */
function blueNoiseTexture(N = 64) {
  const n2 = N * N, R = 6, E = new Float32Array(n2), on = new Uint8Array(n2), rank = new Uint16Array(n2), K = []; let seed = 1234567;
  for (let y = -R; y <= R; y++) for (let x = -R; x <= R; x++) K.push([x, y, Math.exp(-(x * x + y * y) / (2 * 1.9 * 1.9))]);
  const rnd = () => ((seed = (Math.imul(seed, 1103515245) + 12345) >>> 0) / 4294967296);
  const put = (i, s) => { const x = i % N, y = (i / N) | 0; on[i] = s > 0 ? 1 : 0; for (const [dx, dy, w] of K) E[((y + dy + N) % N) * N + (x + dx + N) % N] += s * w; };
  const tight = () => { let b = -1, m = -1; for (let i = 0; i < n2; i++) if (on[i] && E[i] > m) { m = E[i]; b = i; } return b; }, empty = () => { let b = -1, m = 1e9; for (let i = 0; i < n2; i++) if (!on[i] && E[i] < m) { m = E[i]; b = i; } return b; };
  const n1 = n2 / 10 | 0; for (let k = 0; k < n1;) { const i = (rnd() * n2) | 0; if (!on[i]) { put(i, 1); k++; } }
  for (let k = 0; k < 2000; k++) { const c = tight(); put(c, -1); const v = empty(); put(v, 1); if (v === c) break; }
  const on0 = on.slice(), E0 = E.slice(); for (let r = n1 - 1; r >= 0; r--) { const c = tight(); put(c, -1); rank[c] = r; }
  on.set(on0); E.set(E0); for (let r = n1; r < n2; r++) { const v = empty(); put(v, 1); rank[v] = r; }
  const px = new Uint8Array(n2); for (let i = 0; i < n2; i++) px[i] = Math.floor((rank[i] + .5) / n2 * 256);
  const t = new THREE.DataTexture(px, N, N, THREE.RedFormat, THREE.UnsignedByteType); t.unpackAlignment = 1; t.wrapS = t.wrapT = THREE.RepeatWrapping; t.needsUpdate = true; return t;
}

export async function create(ctx) {
  const { renderer, scene, camera, canvas, params } = ctx, gl = renderer.getContext();
  const reversed = !!gl.getExtension('EXT_clip_control') && params?.get('revz') !== '0';
  const halfFloat = !!gl.getExtension('EXT_color_buffer_float') || !!gl.getExtension('EXT_color_buffer_half_float'); gl.getExtension('OES_texture_float_linear');
  const HDR = halfFloat ? THREE.HalfFloatType : THREE.UnsignedByteType;
  if (!halfFloat) ctx.report?.('pipeline', 'no float render targets: HDR range is clipped');
  G.uBlueNoise.value = blueNoiseTexture();
  const white = new THREE.DataTexture(new Uint8Array([255, 255]), 1, 1, THREE.RGFormat); white.needsUpdate = true; G.uAOTex.value = white;

  if (direct) renderer.outputColorSpace = THREE.LinearSRGBColorSpace; // it is a part of what makes a program: so a material has the same one for the canvas and for the mirror pictures of the distance. The surfaces write the colours of the screen themselves
  /** materials of the house that show both sides (materials.js, `twoSided`): only the graphics card is told so. In three.js the side is a part of what makes a program, and every program costs seconds on Windows */
  const bothSides = () => { const s = renderer.state, set = s.setMaterial; s.setMaterial = (m, cw) => { if (!m.twoSided) return set(m, cw); m.side = THREE.DoubleSide; set(m, cw); m.side = THREE.FrontSide; }; }; bothSides(); canvas.addEventListener('webglcontextrestored', bothSides) /* three.js has a new `state` then */;

  // ---------------------------------------------------------------- full-screen passes + driver scene
  const driver = new THREE.Scene(); driver.matrixWorldAutoUpdate = false; driver.matrixAutoUpdate = false;
  const HIDDEN = new THREE.MeshBasicMaterial({ visible: false }), ALL = new THREE.Layers(); ALL.enableAll();
  const triGeo = new THREE.BufferGeometry(); triGeo.setAttribute('position', new THREE.BufferAttribute(new Float32Array([-1, -1, 0, 3, -1, 0, -1, 3, 0]), 3)); triGeo.setAttribute('uv', new THREE.BufferAttribute(new Float32Array([0, 0, 2, 0, 0, 2]), 2));
  const tri = new THREE.Mesh(triGeo, HIDDEN); tri.frustumCulled = false; tri.layers.enableAll();
  let passes = []; /* what is made here, for ahead() */ const cam = new THREE.PerspectiveCamera(); cam.matrixAutoUpdate = cam.matrixWorldAutoUpdate = false; cam.layers.enableAll(); cam._reversedDepth = reversed; // jittered render camera
  const gfx = {
    renderer, gl, reversed, HDR, ctx, cam, /** table of the things that drive and how they have moved since the last picture (taa.js) */ ways: { value: null },
    /** full-screen ShaderMaterial with all shared uniforms */
    material(name, fragmentShader, uniforms = {}, extra = {}) { const m = new THREE.ShaderMaterial({ name, glslVersion: THREE.GLSL3, vertexShader: FS_VERT, fragmentShader, uniforms: { ...G, ...uniforms }, depthTest: false, depthWrite: false, blending: THREE.NoBlending, toneMapped: false, ...extra }); passes?.push(m); return m; },
    target(w, h, o = {}) { const rt = new THREE.WebGLRenderTarget(Math.max(1, w), Math.max(1, h), { type: HDR, format: THREE.RGBAFormat, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter, depthBuffer: false, stencilBuffer: false, generateMipmaps: false, ...o }); rt.texture.name = o.name || ''; return rt; },
    draw(material, target) { renderer.setRenderTarget(target); renderer.renderBufferDirect(cam, driver, triGeo, material, tri, null); }, /** the vertices of draw() */ triangle: triGeo,
    /** makes the programs of full-screen materials, or of meshes, in the background (long shaders take seconds in the compilers that browsers use on Windows), in the same state as while drawing, otherwise three.js would build other ones; resolves when they are
     *  ready. turned: with the depth the other way round, as within a frame; each(mesh): called as soon as its program is ready, one at a time with a pause in between */
    async compile(things, target, turned = reversed, each) {
      const meshes = things.map(m => (m.isMaterial ? new THREE.Mesh(triGeo, m) : m)); if (gate) return gate.prepare(meshes); const D = renderer.state.buffers.depth, was = renderer.getRenderTarget(), rev = D.getReversed();
      renderer.setRenderTarget(target); D.setReversed(turned); try { renderer.compile({ traverse: f => meshes.forEach(m => f(m)), traverseVisible() {} }, cam); } finally { D.setReversed(rev); renderer.setRenderTarget(was); }
      const left = new Map(); for (const m of meshes) { const p = renderer.properties.get(m.material).currentProgram; if (p && !left.has(p)) left.set(p, m); }
      while (left.size && !gl.isContextLost()) { let some = false; for (const [p, m] of left) if (p.isReady()) { left.delete(p); p.getUniforms(); /* their places are asked for now, not by the first picture */ each?.(m); some = true; break; } if (left.size) await new Promise(ok => setTimeout(ok, some ? 0 : 20)); }
    },
    /** render targets that depend on the internal size. The view moves with fewer pixels than it rests with (core/resolution.js), so two sizes stay allocated: the largest and the one in use; changing between them costs nothing.
     *  get(w, h, key) -> what make(w, h, key) returned, plus w, h, key, at; trim() after the last use of the old size, once per frame; key: other formats of the same size; most: megapixels of both sizes together */
    sizes(make, free, most = () => (ctx.quality.lean ? 0 : ({ low: 2.6, medium: 6.5, high: 14, ultra: 25 })[ctx.quality.name] ?? 14)) { // lean: one size only
      let all = [], now = null, clock = 0; const area = s => s.w * s.h; return {
        get(w, h, key = 0) { let s = all.find(s => s.w === w && s.h === h && s.key === key); if (!s) all.push(s = Object.assign(make(w, h, key), { w, h, key })); s.at = ++clock; return now = s; },
        /** allocates a size before it is needed; targets(s) -> list */ ahead(w, h, targets) { if (!now || all.some(s => s.w === w && s.h === h && s.key === now.key) || (area(now) + w * h) / 1e6 > most()) return; const s = Object.assign(make(w, h, now.key), { w, h, key: now.key, at: ++clock }); all.push(s); for (const t of targets(s)) renderer.initRenderTarget(t); },
        trim() { if (all.length < 2) return; const o = all.filter(s => s !== now && s.key === now.key), big = o.reduce((a, b) => (area(b) > area(a) ? b : a), now), keep = big !== now ? big : o.reduce((a, b) => (!a || b.at > a.at ? b : a), null), two = keep && (area(now) + area(keep)) / 1e6 <= most(); all = all.filter(s => s === now || (two && s === keep) || (free(s), false)); },
        clear() { for (const s of all) free(s); all = []; now = null; },
      };
    },
    /** are the programs with these names there? Only WebGPU knows it (src/wg): the short ones that a first picture can do without are made after it, and who asks for one earlier holds up the whole page until it is made */
    there: re => !ctx.wg?.ready || ctx.wg.ready(re),
    /** a mesh of the scene with another material into the bound target */
    drawGeometry(mesh, material) { renderer.renderBufferDirect(cam, driver, mesh.geometry, material, mesh, null); },
  };

  // ---------------------------------------------------------------- generic materials for meshes nobody prepared
  const INST = /* glsl */`vec4 wp = vec4(position, 1.); vec3 wn = normal;
    #ifdef USE_INSTANCING
      wp = instanceMatrix * wp; wn = mat3(instanceMatrix) * wn;
    #endif
    wp = modelMatrix * wp; wn = mat3(modelMatrix) * wn;`;
  const depthGeneric = new THREE.ShaderMaterial({ name: 'prepass-generic', glslVersion: THREE.GLSL3, side: THREE.DoubleSide, uniforms: G, vertexShader: `${VERTEX} out vec3 vN; void main() { ${INST} vN = mat3(viewMatrix) * wn; gl_Position = clipPosition(wp.xyz); }`,
    fragmentShader: `${COMMON} in vec3 vN; layout(location=0) out vec4 o; layout(location=1) out vec4 gloss; void main() { vec3 n = normalize(vN); if (!gl_FrontFacing) n = -n; o = vec4(octEncode(n), .6, 0.); gloss = vec4(0.); }`, toneMapped: false });
  const shadowGeneric = new THREE.ShaderMaterial({ name: 'shadow-generic', glslVersion: THREE.GLSL3, side: THREE.DoubleSide, vertexShader: `${VERTEX} void main() { ${INST} gl_Position = clipPosition(wp.xyz); }`, fragmentShader: `void main() {}`, toneMapped: false });

  // ---------------------------------------------------------------- draw lists
  const lists = { opaque: [], blend: [], glass: [], /** transparent things in front of the glass: userData.overGlass */ over: [], overlay: [], cast: [] }, proxies = [tri]; let dirtyLists = true, items = [];
  const planes = Array.from({ length: 6 }, () => new THREE.Vector4());
  const order = (a, b) => a.cut - b.cut /* phones: what throws pixels away comes after everything solid, or the graphics chip could not sort out what is hidden */ || a.ro - b.ro || a.pid - b.pid || a.mid - b.mid || a.gid - b.gid;
  const effective = o => { for (let p = o; p; p = p.parent) if (!p.visible) return false; return true; };
  function boundsOf(it) { // world bounding sphere, or r = -1 when the pipeline must not cull it
    const m = it.mesh, b = m.userData.bounds; if (b) { it.x = b.center.x; it.y = b.center.y; it.z = b.center.z; it.r = b.radius; return; }
    if (!m.frustumCulled || m.isInstancedMesh || m.geometry.isInstancedBufferGeometry || m.isSkinnedMesh) { it.r = -1; return; }
    if (!m.geometry.boundingSphere) m.geometry.computeBoundingSphere(); _s.copy(m.geometry.boundingSphere).applyMatrix4(m.matrixWorld); it.x = _s.center.x; it.y = _s.center.y; it.z = _s.center.z; it.r = Number.isFinite(_s.radius) ? _s.radius : -1;
  }
  function rebuild() {
    dirtyLists = false; for (const k in lists) lists[k].length = 0; proxies.length = 1; const old = new Map(items.map(i => [i.mesh, i])); items = [];
    const box = new THREE.Box3(); let casters = false;
    scene.traverse(m => {
      if (!(m.isMesh || m.isLine || m.isPoints || m.isSprite) || !m.geometry || !m.material) return;
      const u = m.userData, mask = m.layers.mask, isProxy = mask === (1 << LAYER.PROXY); if (isProxy) return;
      let it = old.get(m); if (!it) { it = { mesh: m, proxy: null, vis: false, seen: false, d: 0, x: 0, y: 0, z: 0, r: -1, e12: NaN, e13: 0, e14: 0, e0: 0, e5: 0, e10: 0 }; if (m.isInstancedMesh) m.addEventListener('pipeline', () => {}); }
      if (!it.proxy) it.proxy = Object.create(m, { material: { value: HIDDEN }, children: { value: EMPTY }, visible: { value: true }, frustumCulled: { value: false }, layers: { value: ALL } });
      const mat = Array.isArray(m.material) ? m.material[0] : m.material; it.ro = m.renderOrder; it.cut = !short ? 0 : u.sky ? 2 : /:(leaf|cut)|far:tree/.test(mat.name) ? 1 : 0; it.pid = mat.name ? hash(mat.name) : 0; it.mid = mat.id; it.gid = m.geometry.id; it.hook = m.onBeforeRender !== NOOP; it.late = u.prepass === false;
      const solid = !mat.transparent && !m.isSprite; it.depth = short ? null : u.depthMaterial === undefined ? (solid && m.isMesh ? depthGeneric : null) : u.depthMaterial; it.dynamic = !!u.dynamic; it.shadow = it.dynamic ? null : u.shadowMaterial === undefined ? (solid && m.isMesh ? shadowGeneric : null) : u.shadowMaterial;
      it.boundsDirty = true; items.push(it); proxies.push(it.proxy);
      if (it.shadow && !(mask & ((1 << LAYER.GLASS) | (1 << LAYER.OVERLAY)) && u.shadowMaterial === undefined)) { lists.cast.push(it); casters = true; }
      if (u.shadowOnly) return;
      if (mask & (1 << LAYER.GLASS)) lists.glass.push(it); else if (mask & (1 << LAYER.OVERLAY)) { it.top = true; lists.overlay.push(it); } else if (!solid) (u.overGlass ? lists.over : lists.blend).push(it);
      else { lists.opaque.push(it); if (it.depth) depthState(m.material, true); }
    });
    for (const k in lists) lists[k].sort(order);
    scene.updateMatrixWorld(); for (const it of items) { boundsOf(it); if (it.shadow && it.r > 0 && it.r < 400) { box.expandByPoint(_v.set(it.x - it.r, it.y - it.r, it.z - it.r)); box.expandByPoint(_v.set(it.x + it.r, it.y + it.r, it.z + it.r)); } }
    if (casters && !box.isEmpty()) { box.getBoundingSphere(shadows.bounds); shadows.bounds.radius = Math.min(600, Math.max(60, shadows.bounds.radius + 5)); }
    shadows.invalidate();
  }
  /** What three.js has to look at before the draws: the stand-ins of all things whose geometry is another one, or has other or newer buffers, than in the last picture. three.js itself would look through every buffer of all 400 things in every picture (WebGLObjects.update), a tenth of the
   *  work of a moving one on a phone. Things with arrays or bones of their own always go along */
  const news = [tri], gone = e => { e.target.lives = (e.target.lives | 0) + 1; } /* its buffers are deleted: whoever draws it again needs new ones */; function changed() {
    news.length = 1; for (const it of items) {
      const m = it.mesh, g = m.geometry, A = g.attributes, B = it.nB ||= []; let k = 0, same = it.nG === g && it.nL === g.lives && !m.isInstancedMesh && !m.isSkinnedMesh && !m.isSprite;
      for (const name in A) { const a = A[name], b = a.isInterleavedBufferAttribute ? a.data : a, v = b.version; if (B[k] !== b || B[k + 1] !== v) { B[k] = b; B[k + 1] = v; same = false; } k += 2; }
      if (!same) { if (it.nG !== g) g.addEventListener('dispose', gone); it.nG = g; it.nL = g.lives; news.push(it.proxy); }
    } return news;
  }
  const hash = s => { let h = 0; for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) | 0; return h; };
  /** per-frame: visibility, moved objects, camera frustum culling, distances */
  function cull() {
    const E = cam.matrixWorld.elements, ex = E[12], ey = E[13], ez = E[14]; let moved = false;
    for (const it of items) {
      const m = it.mesh, vis = effective(m), e = m.matrixWorld.elements;
      if (vis !== it.vis) { it.vis = vis; pair?.touch(); if (it.shadow) { moved = true; shadows.invalidate(it.r > 0 ? _s.set(_v.set(it.x, it.y, it.z), it.r) : null); } }
      if (e[12] !== it.e12 || e[13] !== it.e13 || e[14] !== it.e14 || e[0] !== it.e0 || e[5] !== it.e5 || e[10] !== it.e10) {
        const first = it.e12 !== it.e12; if (!first && it.shadow && vis) shadows.invalidate(it.r > 0 ? _s.set(_v.set(it.x, it.y, it.z), it.r) : null);
        it.e12 = e[12]; it.e13 = e[13]; it.e14 = e[14]; it.e0 = e[0]; it.e5 = e[5]; it.e10 = e[10]; boundsOf(it); if (!first) { if (!it.dynamic && vis) moved = true; if (it.shadow && vis) shadows.invalidate(it.r > 0 ? _s.set(_v.set(it.x, it.y, it.z), it.r) : null); }
      }
      let seen = vis && !m.userData.unseen; if (seen && it.r >= 0) for (let i = 0; i < 6; i++) { const p = planes[i]; if (p.x * it.x + p.y * it.y + p.z * it.z + p.w < -it.r) { seen = false; break; } }
      it.seen = seen; if (seen) { const dx = it.x - ex, dy = it.y - ey, dz = it.z - ez; it.d = it.r >= 0 ? Math.sqrt(dx * dx + dy * dy + dz * dz) : 0; m.modelViewMatrix.multiplyMatrices(cam.matrixWorldInverse, m.matrixWorld); m.normalMatrix.getNormalMatrix(m.modelViewMatrix); if (gate && !(pair ? pair.lets(it) : gate.ok(it))) it.seen = false; }
    }
    return moved;
  }
  function one(it, camera_, material, part = null /* { start, count } of the corners: only these */, shape = null /* this version of its geometry, not the one that fits the view */) {
    const m = it.mesh; if (it.hook && !shape) m.onBeforeRender(renderer, scene, camera_, m.geometry, material, null); const s = shape || m.geometry;
    if (Array.isArray(material)) { for (const g of s.groups) { const q = material[g.materialIndex]; if (q && q.visible) renderer.renderBufferDirect(camera_, driver, s, q, m, g); } } else if (material.visible) renderer.renderBufferDirect(camera_, driver, s, material, m, part);
  }
  /** nobody reads the normals of this frame (no AO, no traced light): meshes with userData.prepass = false are drawn once, in the opaque pass */
  let lite = false;
  const depthState = (m, done) => { for (const q of Array.isArray(m) ? m : [m]) if (!q.userData.keepDepthState) { q.depthFunc = done ? THREE.EqualDepth : THREE.LessEqualDepth; q.depthWrite = !done; } };
  function solids() {
    for (const it of lists.opaque) if (it.seen) { const m = it.mesh.material, late = lite && it.late && it.depth; if (late) depthState(m, false); one(it, cam, m); if (late) depthState(m, true); }
  }
  const back = (a, b) => a.ro - b.ro || b.d - a.d, front = (a, b) => a.d - b.d;
  function drawCasters(c, pl, texel) {
    for (const it of lists.cast) {
      if (!it.vis) continue; if (it.r >= 0) { if (it.r < texel * .6) continue; let ok = true; for (let i = 0; i < 4; i++) { const p = pl[i]; if (p.x * it.x + p.y * it.y + p.z * it.z + p.w < -it.r) { ok = false; break; } } if (!ok) continue; }
      if (gate && !gate.casts(it)) continue; const m = it.mesh; m.modelViewMatrix.multiplyMatrices(c.matrixWorldInverse, m.matrixWorld); one(it, c, it.shadow);
    }
  }

  // ---------------------------------------------------------------- targets
  const T = { hdr: null, normal: null, /** second colour of the prepass, only when a module sets pipeline.gloss (rtfx.js) */ gloss: null, depth: null, sceneCopy: null, /** R8: 1 where the pixel shows the view outside, drawn only while that is held back (G.uPull < 1) */ view: null, ao: null, history: null, output: null }; let outW = 0, outH = 0, inW = 0, inH = 0, scale = 0, gloss = false;
  const shadows = createShadows(gfx), gtao = createGTAO(gfx), bloom = short ? createBloomLite(gfx) : createBloom(gfx), taa = short ? createTAALite(gfx) : createTAA(gfx), exposure = createExposure(gfx), local = createLocalExposure(gfx), grade = createGrade(gfx), signGlow = createSignGlow(gfx);
  // a = distance along the view axis in metres: the glass pass cannot sample the depth buffer it is testing against
  const copyMat = gfx.material('copy-down', `${COMMON} uniform sampler2D uSrc; uniform vec2 uPx; uniform int uLevel; in vec2 vUv; layout(location=0) out vec4 o; vec4 t(float x, float y) { vec4 c = textureLod(uSrc, vUv + vec2(x, y) * uPx, 0.); return vec4(min(c.rgb, vec3(500.)), 1. / c.a); }
    void main() { if (uLevel == 0) { ivec2 p = ivec2(gl_FragCoord.xy); float d = texelFetch(uSceneDepth, p, 0).r; vec3 v = texelFetch(uSrc, p, 0).rgb; o = vec4(v.r + v.g + v.b < 1e6 ? clamp(v, 0., 3e4) : vec3(0.) /* one value that is not finite would whiten a whole block of the coarse levels */, isSkyDepth(d) ? 6e4 : clamp(linearDepth(d), 1e-3, 6e4)); return; }
      vec4 c = t(0., 0.) * 4. + t(-1., -1.) + t(1., -1.) + t(-1., 1.) + t(1., 1.) + 2. * (t(-1., 0.) + t(1., 0.) + t(0., -1.) + t(0., 1.)); o = vec4(c.rgb / 16., 16. / c.a); }`, { uSrc: { value: null }, uPx: { value: new THREE.Vector2() }, uLevel: { value: 0 } });
  /** phones and Macs: things whose shaders are not ready yet stay out of the picture (gate.js), null on other computers. ?gate=1 | 0 for tests */
  const gate = (params?.has('gate') ? params.get('gate') !== '0' : lean || apple(gl)) ? createGate({ renderer, gl, cam, scene: driver, links: ctx.wg ? 48 : lean ? 3 : 6, most: ctx.wg ? 48 : 8, sudden: () => !!ctx.motion?.sudden, at(screen, run) { const D = renderer.state.buffers.depth, was = renderer.getRenderTarget(), rev = D.getReversed(); renderer.setRenderTarget(screen ? null : T.hdr); if (reversed) D.setReversed(true); try { run(); } finally { D.setReversed(rev); renderer.setRenderTarget(was); } } }) : null;

  // ---------------------------------------------------------------- programs before their first use
  /** Computers; phones and Macs: gate.js. A browser on Windows needs seconds for a long program and some hundredths for a short one. So everything that the first pictures need is asked for ahead of time and all at once: first the long ones (materials.js,
   *  warmup), behind them what other modules have named with ahead(), because the browser works through them in this order. Made one by one at the moment of their first use, the page would stand still for each. main.js waits behind the loading screen until none is `making` */
  const warm = params?.get('warm'), early = gate || ctx.wg || warm === '0' || (ctx.deterministic && warm !== '1') ? null : { held: [], making: 0, tiny: null, double: /Direct3D/.test(cardOf(gl)) };
  /** things: meshes, or materials of full-screen passes; screen: drawn to the canvas; flat: drawn outside of a frame, with the depth the usual way round; two(mesh): it draws into two pictures at once; first: before everything that was named until now. Resolves when their programs are ready */
  function request(things, { screen = false, flat = false, two = null, first = false } = {}) {
    if (!early || !things.length) return Promise.resolve(); early.making++;
    const make = () => gfx.compile(things, screen ? null : T.hdr, reversed && !flat, two && early.double ? m => { if (two(m)) prime(m); } : null).catch(e => ctx.report?.('pipeline.ahead', e)).then(() => { early.making--; });
    if (!first && early.held) return new Promise(ok => early.held.push(() => make().then(ok))); const done = make(); if (first) go(); return done;
  }
  /** the long ones are on their way */ const go = () => { const h = early?.held; if (h) { early.held = null; for (const f of h) f(); } };
  /** Direct3D compiles a program with two outputs once more when it really draws into two pictures for the first time. The browser does not keep that version for the next visit, and all its windows stand still meanwhile (ANGLE: GetDefaultOutputLayoutFromShader and
   *  updateCachedOutputLayout). So such a program draws a triangle without a size as soon as it is there: the other ones are still being compiled on the other cores of the processor */
  function prime(mesh) {
    const s = new THREE.Scene(), one = Object.create(mesh, { frustumCulled: { value: false }, layers: { value: ALL }, children: { value: EMPTY } }), D = renderer.state.buffers.depth, was = renderer.getRenderTarget(), rev = D.getReversed(); s.matrixWorldAutoUpdate = false; s.children = [one];
    renderer.setRenderTarget(early.tiny ??= gfx.target(1, 1, { count: 2, depthBuffer: true, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, name: 'tiny' })); D.setReversed(reversed); try { renderer.render(s, cam); } finally { D.setReversed(rev); renderer.setRenderTarget(was); }
  }
  if (early) { const screen = m => m.name === 'grade', L = passes.filter(m => !/^(shadow-aux|view-|taa-off)/.test(m.name)) /* others are rarely or never used */; request([...L.filter(m => !screen(m)), ...signGlow.samples], { two: m => /^(taa|local-tones)$/.test(m.material.name) }); request(L.filter(screen), { screen: true }); } passes = null;
  /** phones: the full picture and the quick one for the moving view */
  const pair = direct ? createQuick({ renderer, gl, gfx, ctx, gate, params, place: () => (grade.white.inside >= .5 ? 'in' : ctx.store?.get('level') || ctx.store?.get('cutaway') || ctx.store?.get('explode') > .05 ? 'floor' : 'out') }) : null;
  const onTop = it => !!it.top, shade = it => shadows.invalidate(it.r > 0 ? _s.set(_v.set(it.x, it.y, it.z), it.r) : null); ctx.events?.addEventListener('ready', () => { if (gate) gate.stats.loading = false; });
  let down = [];
  const sizes = gfx.sizes((w, h, two) => {
    if (short) { const depth = new THREE.DepthTexture(w, h, THREE.FloatType); depth.minFilter = depth.magFilter = THREE.NearestFilter; const hdr = gfx.target(w, h, { depthBuffer: true, depthTexture: depth, name: 'hdr', ...(ctx.wg ? { count: 2 } : {}) }), m = hdr.textures[1]; if (m) { m.name = 'mirror'; m.format = THREE.RGIntegerFormat; m.type = THREE.UnsignedIntType; m.internalFormat = 'RG32UI'; m.minFilter = m.magFilter = THREE.NearestFilter; } /* WebGPU: which ray a pixel asks for */
      return { depth, normal: null, gloss: null, hdr, sceneCopy: null, down: [], view: null, ready: true }; } // phones draw the scene once
    const depth = new THREE.DepthTexture(w, h, THREE.FloatType); depth.minFilter = depth.magFilter = THREE.NearestFilter;
    const normal = gfx.target(w, h, { type: THREE.UnsignedByteType, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, depthBuffer: true, depthTexture: depth, name: 'normal', count: two ? 2 : 1 }), gloss = two ? normal.textures[1] : null; if (gloss) { gloss.type = THREE.HalfFloatType; gloss.minFilter = gloss.magFilter = THREE.LinearFilter; gloss.name = 'gloss'; }
    const hdr = gfx.target(w, h, { depthBuffer: true, depthTexture: depth, name: 'hdr' }), n = Math.max(1, Math.min(7, Math.floor(Math.log2(Math.min(w, h))) - 2)), sceneCopy = gfx.target(w, h, { minFilter: THREE.LinearMipmapLinearFilter, name: 'sceneCopy' }), mips = sceneCopy.texture.mipmaps = Array.from({ length: n }, (_, i) => ({ width: Math.max(1, w >> i), height: Math.max(1, h >> i) }));
    return { depth, normal, gloss, hdr, sceneCopy, down: mips.map((m, i) => (i ? gfx.target(m.width, m.height, { name: 'copy' + i }) : null)), view: gfx.target(w, h, { type: THREE.UnsignedByteType, format: THREE.RedFormat, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, name: 'viewMask' }), ready: false };
  }, s => { for (const t of [s.hdr, s.normal, s.sceneCopy, s.view, s.depth, ...s.down]) t?.dispose(); });
  // GPU time per pass (EXT_disjoint_timer_query_webgl2), only while stats.profile is on (URL ?timers=1)
  const tq = gl.getExtension('EXT_disjoint_timer_query_webgl2'), pool = [], pending = []; let open = null;
  function mark(name) {
    if (open) { gl.endQuery(tq.TIME_ELAPSED_EXT); open = null; } if (!name || !tq || !stats.profile) return;
    open = pool.pop() || { q: gl.createQuery(), name: '' }; open.name = name; gl.beginQuery(tq.TIME_ELAPSED_EXT, open.q); pending.push(open);
  }
  function readTimers() { while (pending.length && gl.getQueryParameter(pending[0].q, gl.QUERY_RESULT_AVAILABLE)) { const p = pending.shift(), ms = gl.getQueryParameter(p.q, gl.QUERY_RESULT) / 1e6; if (!gl.getParameter(tq.GPU_DISJOINT_EXT)) stats.gpu[p.name] = p.name in stats.gpu ? stats.gpu[p.name] + (ms - stats.gpu[p.name]) * .1 : ms; pool.push(p); } }
  function freeTargets() { sizes.clear(); down = []; T.hdr = T.normal = T.gloss = T.sceneCopy = T.view = T.depth = null; }
  const inner = s => [Math.max(8, Math.round(outW * s / 2) * 2), Math.max(8, Math.round(outH * s / 2) * 2)];
  /** targets of the internal size `scale`; everything that has the size of the output stays as it is, and with it every history */
  function allocate() {
    if (direct) { inW = outW; inH = outH; pair.resize(outW, outH); G.uSceneTex.value = G.uSceneNormal.value = white; G.uSceneMips.value = 0; G.uSceneDepth.value = G.uSceneGloss.value = null; G.uResolution.value.set(inW, inH); return; } // the memory for it: quick.js
    [inW, inH] = inner(scale); const s = sizes.get(inW, inH, gloss ? 1 : 0); T.depth = s.depth; T.normal = s.normal; T.gloss = s.gloss; T.hdr = s.hdr; T.sceneCopy = s.sceneCopy; T.view = s.view; down = s.down; if (!s.ready) { renderer.initRenderTarget(s.sceneCopy); s.ready = true; }
    G.uSceneTex.value = T.sceneCopy?.texture ?? white; G.uSceneMips.value = Math.max(0, down.length - 1); G.uSceneDepth.value = T.depth; G.uSceneNormal.value = T.normal?.texture ?? white; G.uSceneGloss.value = T.gloss; G.uResolution.value.set(inW, inH);
    if (!short) gtao.resize(inW, inH, T); taa.resize(inW, inH, outW, outH, T);
  }
  /** the view rests: the size it will move with gets ready, so that the first frame of the movement does not wait for memory */
  function ahead(part) { const m = ctx.resolution?.state?.move; if (direct || !(m > 0)) return; const [w, h] = inner(quantScale(m)); if (w === inW && h === inH) return; if (part) { if (short) return; gtao.ahead(w, h); ctx.glass?.ahead?.(w, h); } else sizes.ahead(w, h, s => [s.normal, s.hdr, s.sceneCopy, ...s.down].filter(Boolean)); }
  function outputs() { allocate(); if (direct) { grade.resize(outW, outH, T); return; } exposure.resize(outW, outH, T); local.resize(outW, outH); bloom.resize(outW, outH, T); grade.resize(outW, outH, T); }
  const quantScale = s => Math.min(1, Math.max(.4, Math.round(s * 20) / 20));

  // ---------------------------------------------------------------- debug views (?view=…), drawn instead of the graded image
  const VIEWS = ['', 'normal', 'ao', 'depth', 'shadow', 'cascades', 'hdr', 'glass', 'history', 'bloom', 'rough', 'flags', 'raw', 'copy', 'log']; let viewId = Math.max(0, VIEWS.indexOf(params?.get('view') || '')), viewLeft = Infinity, debugMat = null;
  function debugView() {
    debugMat ??= gfx.material('debug-view', `${COMMON} ${SHADOWS} uniform sampler2D uHdr, uOut, uBloom; uniform int uView; in vec2 vUv; layout(location=0) out vec4 o;
      vec3 hue(float h) { return saturate(abs(fract(h + vec3(0., 2. / 3., 1. / 3.)) * 6. - 3.) - 1.); }
      void main() { ivec2 p = ivec2(vUv * uResolution); float d = texelFetch(uSceneDepth, p, 0).r, z = linearDepth(d); vec4 nr = texelFetch(uSceneNormal, p, 0); vec3 vn = octDecode(nr.rg), n = normalize(transpose(mat3(viewMatrix)) * vn); vec3 w = worldFromDepth((vec2(p) + .5) / uResolution, d); bool sky = isSkyDepth(d); vec3 c = vec3(0.);
        if (uView == 1) c = sky ? vec3(0.) : n * .5 + .5; else if (uView == 2) c = vec3(textureLod(uAOTex, vUv, 0.).r); else if (uView == 3) c = sky ? vec3(0.) : hue(log2(z) * .25) * (.55 + .45 * fract(log2(z) * 2.));
        else if (uView == 4) c = sky ? vec3(.2, .3, .5) : vec3(sunShadow(w, n)); else if (uView == 5) { int k = 9; for (int i = uShadowCount - 1; i >= 0; i--) { vec3 q = (uShadowMat[i] * vec4(w, 1.)).xyz; if (uShadowBox[i].z > .5 && max(abs(q.x - .5), abs(q.y - .5)) < .488) k = i; } vec3 q = (uShadowMat[min(k, 3)] * vec4(w, 1.)).xyz; vec2 t = q.xy * float(textureSize(uShadowAux, 0).x) * .5; c = sky ? vec3(0.) : k == 9 ? vec3(.3) : hue(float(k) / 4.) * (.35 + .5 * sunShadow(w, n) + .15 * mod(floor(t.x) + floor(t.y), 2.)); }
        else if (uView == 6) { c = textureLod(uHdr, vUv, 0.).rgb * uExposure; c = linearToSrgb(c / (1. + c)); } else if (uView == 7) { float a = texelFetch(uHdr, p, 0).a; c = a > 1. ? hue(log2(a) * .25) : vec3(a); } else if (uView == 8) c = hue(.66 - .66 * saturate(log2(max(1., textureLod(uOut, vUv, 0.).a)) / 6.)); else if (uView == 9) { c = textureLod(uBloom, vUv, 0.).rgb * uExposure; c = linearToSrgb(c / (1. + c)); } else if (uView == 10) c = vec3(nr.b); else if (uView == 11) c = vec3(nr.a); else if (uView == 12) c = linearToSrgb(saturate(textureLod(uOut, vUv, 0.).rgb * uExposure)); else if (uView == 13) { vec4 q = textureLod(uSceneTex, vUv, floor(vUv.x * 5.)); c = vUv.y < .5 ? hue(log2(q.a) * .25) : linearToSrgb(saturate(q.rgb * uExposure)); }
        else if (uView == 14) c = dither8(saturate((log2(max(textureLod(uOut, vUv, 0.).rgb, vec3(1e-6))) + 13.) / 22.), gl_FragCoord.xy); // resolved scene light, knits = 2 ^ (22 value - 13)
        o = vec4(c, 1.); }`, { uHdr: { value: null }, uOut: { value: null }, uBloom: { value: null }, uView: { value: 0 } });
    const u = debugMat.uniforms; u.uHdr.value = T.hdr.texture; u.uOut.value = T.output.texture; u.uBloom.value = (T.bloom || T.output).texture; u.uView.value = viewId; debugMat.uniformsNeedUpdate = true; gfx.draw(debugMat, null); if (--viewLeft <= 0) viewId = 0;
  }

  // ---------------------------------------------------------------- frame
  const hooks = Object.fromEntries(STAGES.map(s => [s, []])), arg = { renderer, ctx, targets: T, camera: cam, dt: 0, gfx, /** frames the view has rested */ still: 0, /** resolved picture of the last frame { color, aux } in kilonits (its matrix: uPrevViewProj; aux.a = 1 / distance), null after a cut */ last: null, /** draws the visible glass, far to near, into the bound target; pick(mesh) -> material or null */ drawGlass(pick) { for (const it of lists.glass) if (it.seen) { const m = pick(it.mesh); if (m) one(it, cam, m); } }, /** the visible opaque meshes once more, with their main materials, into the bound target (it has to share T.depth) */ drawOpaque() { solids(); } }, carg = { ...arg, index: 0, frustum: null, texel: 0 }, last = { color: null, aux: null }, redraw = [], view = { eye: new THREE.Vector3(), dir: new THREE.Vector3(), right: new THREE.Vector3(), up: new THREE.Vector3(), axis: new THREE.Vector3(), cx: 0, cy: 0, hx: 1, hy: 1, near: 1, ratio: 4 };
  const run = (stage, extra) => { for (const f of hooks[stage]) try { f(extra || arg); } catch (e) { if (!f.__failed) { f.__failed = true; ctx.report?.('pipeline.' + stage, e); } } };
  const curVP = new THREE.Matrix4(), prevVP = new THREE.Matrix4(), lastVP = new THREE.Matrix4(), { box: [bx0, by0, bx1, by1], top: high } = houseOf(ctx).extent, hero = new THREE.Box3(new THREE.Vector3(Math.floor(bx0 - .5), -4, -Math.ceil(by1 + .5)), new THREE.Vector3(Math.ceil(bx1 + .5), Math.ceil(high + 3), -Math.floor(by0 - .5))), lastPose = new Float64Array(6); const lens = { /** aperture radius in metres, 0 = pinhole; .006 = 35 mm lens at f/2.8 */ aperture: 0, /** focus distance in metres, null = whatever is in the centre of the picture */ focus: null }; let moved = false, lensN = 0, focus = 10, still = 0, first = true, again = false, redone = false, grown = false, frameNo = 0, failed = false; // first: no usable history at all, grown: more pixels per frame from now on
  let aa = true; const shadowsOn = params?.get('shadows') !== '0', bloomOn = params?.get('bloom') !== '0';
  const halton = (i, b) => { let f = 1, r = 0; while (i > 0) { f /= b; r += f * (i % b); i = Math.floor(i / b); } return r; };
  const stats = { cpu: 0, /** ms three.js spends on the proxy list, part of cpu */ list: 0, gpu: {}, profile: !!params?.has('timers'), draws: 0, tris: 0, cascades: 0, still: 0, scale: 1 };

  /** Nothing may be averaged across a change of light: at edges the resolve cannot tell the old light from the new one and would keep it for seconds, as bright or dark outlines.
   *  `lit` = sun, sky and lamps when the average began. As soon as one of them has moved by more than 8 %, the average starts anew; `memory` = frames that the history still counts for */
  const LIT = [0, 3, 6, 9, 12, 15, 19, 23], lit = new Float64Array(23), litNow = new Float64Array(23); let memory = 1e3, cap = 1e3, tables = 0;
  function watchLight() {
    const S = G.uSkySH.value, v = (G.uOfficeTex.value?.version || 0) + (G.uPaletteTex.value?.version || 0); let m = 0; G.uSunE.value.toArray(litNow, 0); S[0].toArray(litNow, 3); S[1].toArray(litNow, 6); G.uSkyZen.value.toArray(litNow, 9); G.uSkyLow.value[0].toArray(litNow, 12); G.uLampA.value.toArray(litNow, 15); G.uLampB.value.toArray(litNow, 19);
    for (let g = 0; g < 7; g++) { let top = 1e-6, d = 0; for (let i = LIT[g]; i < LIT[g + 1]; i++) { top = Math.max(top, Math.abs(litNow[i]), Math.abs(lit[i])); d = Math.max(d, Math.abs(litNow[i] - lit[i])); } m = Math.max(m, d / top); }
    memory = m > .3 ? 0 : m > .08 ? 2 : 1e3; if (m > .08) lit.set(litNow); if (v !== tables) { tables = v; memory = Math.min(memory, 2); } /* lamps of an office, palettes */ memory = Math.min(memory, cap); cap = 1e3;
  }
  /** the camera as it is now -> cam, curVP, planes and the uniforms of the depth, without an offset */
  function place() {
    camera.updateMatrixWorld(); cam.matrixWorld.copy(camera.matrixWorld); cam.matrixWorldInverse.copy(cam.matrixWorld).invert(); cam.position.setFromMatrixPosition(cam.matrixWorld); cam.fov = camera.fov; cam.aspect = camera.aspect; cam.near = reversed ? .05 : adaptiveNear(); cam.far = 30000;
    const v = camera.view, top0 = cam.near * Math.tan(THREE.MathUtils.DEG2RAD * .5 * camera.fov) / camera.zoom, h0 = 2 * top0, w0 = camera.aspect * h0; let left = -.5 * w0, top = top0, w = w0, h = h0; if (v && v.enabled) { left += v.offsetX * w / v.fullWidth; top -= v.offsetY * h / v.fullHeight; w *= v.width / v.fullWidth; h *= v.height / v.fullHeight; }
    const P = cam.projectionMatrix; P.makePerspective(left, left + w, top, top - h, cam.near, cam.far, THREE.WebGLCoordinateSystem, reversed);
    curVP.multiplyMatrices(P, cam.matrixWorldInverse); readFrustum(view, P, cam.matrixWorld); G.uPixelAngle.value = h / cam.near / inH;
    planesFrom(curVP); const e = P.elements, p22 = e[10], p32 = e[14], sx = reversed ? 1 : 2, sy = reversed ? 0 : -1; G.uZ.value.set(sx, sy, sx / p32, (sy + p22) / p32); G.uClipFar.value = reversed ? 0 : 1; return P;
  }
  /** offset within a pixel, for this frame only */
  function shift(P, jx, jy) { const e = P.elements; G.uJitter.value.set(jx, jy); e[8] -= 2 * jx / inW; e[9] -= 2 * jy / inH; cam.projectionMatrixInverse.copy(P).invert(); G.uViewProj.value.multiplyMatrices(P, cam.matrixWorldInverse); G.uInvViewProj.value.copy(G.uViewProj.value).invert(); G.uCamPos.value.copy(cam.position); }
  function setCamera() {
    const P = place(), e1 = cam.matrixWorld.elements, turn = e1[8] * lastPose[0] + e1[9] * lastPose[1] + e1[10] * lastPose[2], jump = Math.hypot(e1[12] - lastPose[3], e1[13] - lastPose[4], e1[14] - lastPose[5]); if (turn < .85 || jump > 30) first = true; // camera cut
    lastPose[0] = e1[8]; lastPose[1] = e1[9]; lastPose[2] = e1[10]; lastPose[3] = e1[12]; lastPose[4] = e1[13]; lastPose[5] = e1[14]; const same = curVP.equals(lastVP); still = same && !moved && memory > 100 ? still + 1 : 0; lastVP.copy(curVP);
    // thin-lens camera for photo mode: while the view rests, every frame looks through another point of the aperture and the resolve averages them (exact occlusion, no post blur)
    lensN = lens.aperture > 0 && aa && still > 4 ? still - 4 : 0; if (lensN) {
      if (lensN === 1) focus = Math.max(.15, lens.focus ?? (exposure.range.valid ? exposure.range.centre : 10)); const i = lensN & 1023, u = (i * .7548776662 + .5) % 1, a = ((i * .569840291 + .5) % 1) * 2 * Math.PI, dx = lens.aperture * Math.sqrt(u) * Math.cos(a), dy = lens.aperture * Math.sqrt(u) * Math.sin(a), M = cam.matrixWorld.elements;
      M[12] += M[0] * dx + M[4] * dy; M[13] += M[1] * dx + M[5] * dy; M[14] += M[2] * dx + M[6] * dy; cam.position.set(M[12], M[13], M[14]); cam.matrixWorldInverse.copy(cam.matrixWorld).invert(); P.elements[8] -= dx * P.elements[0] / focus; P.elements[9] -= dy * P.elements[5] / focus; curVP.multiplyMatrices(P, cam.matrixWorldInverse);
    } const n = aa ? taa.jitterIndex(still, frameNo) : 0, jx = aa ? halton(n + 1, 2) - .5 : 0, jy = aa ? halton(n + 1, 3) - .5 : 0;
    shift(P, jx, jy); if (first) prevVP.copy(curVP); G.uPrevViewProj.value.copy(prevVP);
  }
  function planesFrom(m) { // frustum planes (inward) without near/far precision trouble: only the 4 sides + the camera plane + far distance
    const e = m.elements, set = (i, a, b, c, d) => { const l = 1 / Math.hypot(a, b, c); planes[i].set(a * l, b * l, c * l, d * l); };
    set(0, e[3] + e[0], e[7] + e[4], e[11] + e[8], e[15] + e[12]); set(1, e[3] - e[0], e[7] - e[4], e[11] - e[8], e[15] - e[12]); set(2, e[3] + e[1], e[7] + e[5], e[11] + e[9], e[15] + e[13]); set(3, e[3] - e[1], e[7] - e[5], e[11] - e[9], e[15] - e[13]);
    set(4, e[3], e[7], e[11], e[15]); planes[5].set(0, 0, 0, 1);
  }
  let nearNow = 0; /** without reversed depth the near plane must be as far out as the view allows: a quarter of the nearest distance the probe has seen (changes in steps, every change restarts the accumulation) */
  function adaptiveNear() {
    _v.setFromMatrixPosition(camera.matrixWorld); const d = hero.distanceToPoint(_v), R = exposure.range, base = d > 0 ? Math.min(2, Math.max(.08, .03 * Math.min(d + 1, Math.abs(_v.y) + 1))) : .06, n = R.valid ? Math.max(base, Math.min(d > 0 ? 2 : .3, R.near * .25)) : base;
    if (n < nearNow * .8 || n > nearNow * 1.4) nearNow = n; return nearNow;
  }
  let step = 1; /** seen from a room, the view through the windows is held back before the glass is drawn (exposure.js) */
  function pull() { const g = Math.pow(2, local.stops(exposure)), on = g < .99, was = G.uPull.value; G.uPull.value = on ? g : 1; step = on && !first ? g / was : 1; if (short) { const t = TYPES[grade.white.level > 0 || grade.white.inside < .5 ? 'facade' : 'retail'].t0, y = .2126 * t[0] + .7152 * t[1] + .0722 * t[2], k = G.uPull.value / (direct ? 1 : y); if (direct) G.uPaneOf.value.set(1 / y, grade.white.level > 0 || grade.white.inside < .5 ? TYPES.facade.kind : TYPES.retail.kind); if (grade.white.inside < .5) { const q = direct ? 1 : 1 / y; G.uPane.value.set(t[0] * q, t[1] * q, t[2] * q, 1); } else G.uPane.value.set(t[0] * k, t[1] * k, t[2] * k, 0); } if (on || short && grade.white.inside >= .5) { grade.white.hull.forEach((v, i) => G.uHull.value[i].copy(v)); grade.white.notch.forEach((v, i) => G.uNotch.value[i].copy(v)); if (!short) local.pull(T); } }
  /** exposure, glare, display transform of an HDR image (kilonits) */
  function post(src) {
    mark('exposure'); grade.balance(first); const mine = src === T.output || src === self.over, own = mine || self.sourceHeld; exposure.render(src, G.uDt.value, first, own ? G.uPull.value : 1); if (first && !redone && mine && Math.abs(Math.log2(G.uPull.value) - local.stops(exposure)) > .05) again = true; // after a cut the exposure of this place is known only now: the next frame starts anew with the right gain
    mark('bloom'); bloom.render(src, ctx.quality.bloom !== false && bloomOn, short && mine ? T.hdr : null, first ? -1 : still); mark('grade'); if (viewId && mine) debugView(); else { local.render(src, exposure, first ? 0 : still, own); grade.render(src, null, local); }
  }

  let traced = null, rayW = 1, rayH = 1; /* phones with WebGPU: what the live rays have brought back, and the size it belongs to */
  let distant = false, late = false, stale = false; const NO_RAYS = new THREE.Vector4(0, 0, 0, -1);
  function drawDistant() {
    const ao = G.uAOTex.value, rays = G.uRtfxOn.value, held = G.uPull.value, far = it => it.seen && (it.mesh.userData.far || it.mesh.userData.sky); G.uAOTex.value = white; G.uRtfxOn.value = NO_RAYS; G.uPull.value = 1;
    if (!short) { renderer.setRenderTarget(T.normal); renderer.setClearColor(0x000000, 0); renderer.clear(true, true, false); for (const it of lists.opaque) if (it.depth && far(it)) one(it, cam, it.depth); }
    renderer.setRenderTarget(T.hdr); renderer.setClearColor(0x000000, 1); renderer.clear(true, short, false); for (const it of lists.opaque) if (far(it)) one(it, cam, it.mesh.material); for (const it of lists.blend) if (far(it)) one(it, cam, it.mesh.material);
    G.uAOTex.value = ao; G.uRtfxOn.value = rays; G.uPull.value = held;
  }
  function frame() {
    if (distant) { drawDistant(); return; }
    if (self.source) { post(self.source); mark(null); return; } // e.g. the path traced photo
    stats.list += (performance.now() - tList - stats.list) * .1; const q = ctx.quality; renderer.sortObjects = sortWas; arg.dt = G.uDt.value;
    // 1. shadows
    const sunLit = G.uSunE.value.x + G.uSunE.value.y + G.uSunE.value.z > 1e-6; shadows.enabled = shadowsOn; stats.cascades = 0;
    if (sunLit && shadows.enabled) { const [slices, reach] = slicesOf(shadows.count, shadows.zone); planSlices(view, hero, slices, reach, exposure.range.valid && !first ? exposure.range.hist : null); shadows.plan(view, G.uSunDir.value, redraw, aa && self.refine && !lensN ? still : 0, pair?.quick ? 2 : +!!pair?.motion.fast); if (redraw.length) { mark('shadows'); run('beforeShadows'); for (const i of redraw) { if (hooks.cascade.length) { carg.targets = T; carg.dt = arg.dt; carg.index = i; carg.camera = shadows.cams[i]; carg.frustum = shadows.state[i].planes; carg.texel = G.uShadowTexel.value.getComponent(i); run('cascade', carg); } shadows.render(i, drawCasters); stats.cascades++; } } if (shadows.pending) still = 0; }
    if (direct) { straight(); return; } if (short) { once(); return; }
    // 2. depth + normal prepass
    taa.follow(); arg.still = still; mark('prepass'); renderer.setRenderTarget(T.normal); renderer.setClearColor(0x000000, 0); renderer.clear(true, true, false); const L = lists.opaque; lite = !(q.gtao > 0) && !T.gloss; for (const it of L) if (it.seen && it.depth && !(lite && it.late)) one(it, cam, it.depth);
    // 3. ambient occlusion
    mark('gtao'); gtao.render(q, still, first);
    if (hooks.afterPrepass.length) { mark('afterPrepass'); arg.last = first ? null : last; last.color = T.output.textures[0]; last.aux = T.output.textures[1]; run('afterPrepass'); }
    // 4. opaque radiance + sky, then alpha-blended decals
    mark('opaque'); renderer.setRenderTarget(T.hdr); renderer.setClearColor(0x000000, 1); renderer.clear(true, false, false); solids(); if (lists.blend.length) { lists.blend.sort(back); for (const it of lists.blend) if (it.seen) one(it, cam, it.mesh.material); }
    mark('view'); pull();
    // 5. blurred copy + glass, far to near
    let glass = false; for (const it of lists.glass) if (it.seen) { glass = true; break; } if (glass) lists.glass.sort(back);
    run('afterOpaque');
    if (glass) { mark('copy'); copyScene(); mark('glass'); renderer.setRenderTarget(T.hdr); for (const it of lists.glass) if (it.seen) one(it, cam, it.mesh.material); }
    run('afterGlass');
    if (lists.over.length) { renderer.setRenderTarget(T.hdr); lists.over.sort(back); for (const it of lists.over) if (it.seen) one(it, cam, it.mesh.material); }
    // 6. resolve, exposure, bloom, grade
    mark('taa'); taa.render(still, first || memory < .5, lensN, aa, grown ? Math.min(memory, 6) : memory, T.view, step); run('afterTAA'); post(self.over || T.output); signGlow.after();
    // 7. overlay (display-referred, unjittered)
    if (lists.overlay.length || hooks.overlay.length) { renderer.setRenderTarget(null); renderer.clear(false, true, false); cam.projectionMatrix.elements[8] += 2 * G.uJitter.value.x / inW; cam.projectionMatrix.elements[9] += 2 * G.uJitter.value.y / inH; lists.overlay.sort(back); for (const it of lists.overlay) if (it.seen) one(it, cam, it.mesh.material); run('overlay'); }
    mark(null); grown = false; sizes.trim(); gtao.trim();
  }
  /** phones: everything in one pass over cleared memory, so that the graphics chip never has to fetch or store a picture in between: solid things, leaves and mesh, sky, what lies on surfaces, panes from far to near, what stands in front of them */
  function once() {
    const draw = list => { for (const it of list) if (it.seen) one(it, cam, it.mesh.material); }; arg.still = still; taa.follow(); pull(); const live = ctx.wg?.rays, seen = live && !first ? live.image : null; if (ctx.wg) { traced ??= Object.assign(new THREE.ExternalTexture(), { name: 'rays' }); traced.sourceTexture = seen ? ctx.wg.layer.adopt(seen) : null; G.uRays.value = seen ? traced : null; G.uRaysAt.value.set(rayW, rayH, seen ? live.weight ?? 1 : 0, 0); }
    mark('scene'); renderer.setRenderTarget(T.hdr); renderer.setClearColor(0x000000, 1); renderer.clear(true, true, false); draw(lists.opaque); for (const l of [lists.blend, lists.glass, lists.over]) if (l.length) { l.sort(back); draw(l); }
    if (live) { mark('rays'); live.trace({ mirror: ctx.wg.texture(T.hdr.textures[1]), w: inW, h: inH, first, still }); rayW = inW / (live.scale || 2); rayH = inH / (live.scale || 2); } // read by the next frame
    mark('taa'); taa.render(still, first || memory < .5, lensN, aa, grown ? Math.min(memory, 6) : memory, null, step); run('afterTAA'); post(self.over || T.output); signGlow.after();
    if (lists.overlay.length || hooks.overlay.length) { renderer.setRenderTarget(null); renderer.clear(false, true, false); cam.projectionMatrix.elements[8] += 2 * G.uJitter.value.x / inW; cam.projectionMatrix.elements[9] += 2 * G.uJitter.value.y / inH; lists.overlay.sort(back); draw(lists.overlay); run('overlay'); }
    mark(null); grown = false; sizes.trim();
  }
  /** phones with WebGL: everything once, with the colours of the screen (direct.js), into the memory of quick.js, and from there to the canvas */
  function straight() {
    // A visit after two that broke off: half-way through, everything so far is handed over. Safari's graphics process keeps the corners of a picture until then (WebKit bug 336755)
    const load = m => { const c = m._multiDrawCounts, g = m.geometry; if (!c) return Math.min(g.drawRange.count, g.index?.count ?? 0) * (g.instanceCount ?? 1); let n = 0; for (let i = 0; i < m._multiDrawCount; i++) n += c[i] * (c.__instances?.[i] ?? 1); return n; };
    arg.still = still; signGlow.after(); grade.balance(first); exposure.plain(G.uDt.value, first); pull(); show(true, grade, exposure, local); let short_ = false; const pick = m => (!short_ ? m : Array.isArray(m) ? m.map(pair.twin) : pair.twin(m));
    const draw = (list, split = false) => { let left = 0; const { fast, quick } = pair; if (split) for (const it of list) if (it.seen) left += load(it.mesh) / 2; for (const it of list) if (it.seen) { const { fine } = it.mesh.userData, part = (fine && (quick || (fast && fine === true)) && fine) || null; if (part === true) continue; const n = left > 0 ? load(it.mesh) : 0; one(it, cam, pick(it.mesh.material), part); if (left > 0 && (left -= n) <= 0) gl.flush(); } };
    mark('scene'); try { pair.ahead(items, (it, m, g) => one(it, cam, m, null, g)); short_ = pair.open([lists.opaque, lists.blend, lists.glass, lists.over]); draw(lists.opaque, tight); for (const l of [lists.blend, lists.glass, lists.over]) if (l.length) { l.sort(back); draw(l); } } finally { show(false); } pair.close(); run('overlay'); mark(null); grown = false;
  }
  /** opaque HDR + distance -> sceneCopy: level 0 is exact, every further level a tent-filtered half (drawn into `down[i]`, then copied into the mip chain) */
  function copyScene() {
    const u = copyMat.uniforms, tex = T.sceneCopy.texture, n = tex.mipmaps.length; u.uLevel.value = 0; u.uSrc.value = T.hdr.texture; copyMat.uniformsNeedUpdate = true; gfx.draw(copyMat, T.sceneCopy); let src = T.sceneCopy;
    for (let i = 1; i < n; i++) { const d = down[i]; u.uLevel.value = i; u.uSrc.value = src.texture; u.uPx.value.set(1 / src.width, 1 / src.height); copyMat.uniformsNeedUpdate = true; gfx.draw(copyMat, d); copyLevel(tex, i, d.width, d.height); src = d; }
  }
  /** copy the bound framebuffer into one mip level */
  function copyLevel(tex, level, w, h) { const t = renderer.properties.get(tex).__webglTexture; if (!t) return; renderer.state.activeTexture(gl.TEXTURE0); renderer.state.bindTexture(gl.TEXTURE_2D, t); gl.copyTexSubImage2D(gl.TEXTURE_2D, level, 0, 0, 0, 0, w, h); }
  let sortWas = true, tList = 0; driver.onAfterRender = frame; const all_ = params?.get('news') === '0'; // for comparisons

  /** everything a frame draws comes out of one call into three.js, see above */
  function submit() {
    driver.children = all_ ? proxies : changed(); sortWas = renderer.sortObjects; renderer.sortObjects = false; const shadowAuto = renderer.shadowMap.enabled; renderer.shadowMap.enabled = false;
    if (reversed) renderer.state.buffers.depth.setReversed(true); // only while we draw: other modules may use plain THREE.Camera passes
    tList = performance.now(); try { renderer.render(driver, cam); } finally { if (reversed) renderer.state.buffers.depth.setReversed(false); }
    renderer.sortObjects = sortWas; renderer.shadowMap.enabled = shadowAuto; renderer.setRenderTarget(null);
  }
  let busy = 0; /* ms of our own code in the last picture */
  function render(dt) {
    if (failed || !outW || self.hold || gl.isContextLost()) return; const t0 = performance.now(), q = ctx.quality, s = direct ? 1 : quantScale(ctx.renderScale || 1); aa = taa.enabled && q.taa !== false; if (direct) { aa = false; G.uFrame.value = 0; } // the noise of the shaders must stand still where no picture is averaged with the next
    if (Math.abs(s - scale) > 1e-6) { grown = s > scale && scale > 0; scale = s; allocate(); } // every history survives: the resolve has the size of the output, the occlusion is read by uv; after a step up the sharper frames soon outweigh the old ones
    const n = q.cascades || 3, size = q.shadow || 2048; shadows.configure(size, n); G.uShadowPar.value.set(.00465, 1, q.name === 'low' ? 5 : q.name === 'medium' ? 7 : q.name === 'ultra' ? 14 : 10, q.name === 'low' ? 0 : 2.5 - (self.refine ? Math.min(1.25, still * .1) : 0)); // w: once the view rests the sub-texel refinement replaces the wide filter
    if (pair) { const [w, h] = pair.begin(camera, dt, busy, exposure.range.valid ? exposure.range.centre : 10); if (w !== inW || h !== inH) { inW = w; inH = h; G.uResolution.value.set(w, h); } }
    ctx.instancer?.settle?.(); signGlow.before(); scene.updateMatrixWorld(); if (dirtyLists) { rebuild(); pair?.touch(); } watchLight(); if (stale && !self.source) { first = true; stale = false; } setCamera(); moved = cull() || late; late = false; if (gate?.step(onTop, shade)) { moved = true; pair?.touch(); }
    if (short && !direct) { exposure.calm = still > 60; exposure.fetch(); } if (pending.length) readTimers(); submit(); gate?.after();
    if (self.source) { stale ||= first || !still; first = false; } else { prevVP.copy(curVP); first = redone = again; again = false; } // a finished picture was shown: the history stays as it is, unless camera, light or objects have moved meanwhile
    frameNo++; busy = performance.now() - t0; stats.cpu += (busy - stats.cpu) * .1; stats.draws = renderer.info.render.calls; stats.tris = renderer.info.render.triangles; stats.still = still; stats.scale = scale; if (still === 40 || still === 44) ahead(still - 40);
  }
  /** Only the sky and what stands far away (userData.far), as bright as it is, from the camera as it is now with an offset in pixels: the view behind a picture that is made elsewhere (src/gpu). Drawn into targets.hdr, which the next
   *  frame overwrites; the history, the exposure and the count of frames at rest do not notice. Returns the texture, in linear kilonits */
  function far(jx = 0, jy = 0) {
    if (failed || !T.hdr || gl.isContextLost()) return null; if (dirtyLists) rebuild(); scene.updateMatrixWorld(); shift(place(), jx, jy); late = cull() || late;
    distant = true; try { submit(); } finally { distant = false; } return T.hdr.texture;
  }
  function resize(w, h) { w = Math.max(8, Math.round(w)); h = Math.max(8, Math.round(h)); if (w === outW && h === outH && scale) return; outW = w; outH = h; scale = direct ? 1 : quantScale(ctx.renderScale || 1); outputs(); first = true; }
  canvas.addEventListener('webglcontextlost', () => { freeTargets(); for (const m of [gtao, taa, bloom, exposure, local, signGlow]) m.lost(); gate?.lost(); pair?.lost(); }); // drop everything now, while deleting is still legal
  canvas.addEventListener('webglcontextrestored', () => { gl.getExtension('EXT_clip_control'); gl.getExtension('EXT_color_buffer_float'); shadows.restore(); if (outW) outputs(); first = true; dirtyLists = true; for (const it of items) it.nG = null; });
  resize(renderer.domElement.width, renderer.domElement.height);
  { const lr = params?.get('local')?.split(',').map(Number); if (lr) local.fixed = [lr[0] || 0, lr[1] ?? lr[0] ?? 0]; } // ?local=shadows,highlights in stops, 0 = off
  { const ap = params?.get('aperture')?.split(',').map(Number); if (ap) { lens.aperture = ap[0]; lens.focus = ap[1] || null; } } // ?aperture=.01[,focus m]
  ctx.store?.on('*', k => { still = 0; if (k === 'time' || k === 'lights' || k === 'weather') exposure.hurry(); }); // lamps, palettes, layouts, weather: let the resolve adapt quickly
  const self = {
    /** redraw the shadow cascades with sub-texel offsets while the view rests (shadows.refine times each). Off on test pages with fewer than 32 ?frames: it costs a cascade per frame */ refine: !ctx.deterministic || +params.get('frames') >= 32,
    /** HDR image to show instead of the scene: { texture, width, height } in linear kilonits (photo mode). The scene is not drawn while it is set. */ source: null, /** true: that image already holds the view through the windows back, by the rule of exposure.js (uHull, uNotch, uPull): it is metered without that gain and its bright regions are treated like those of the scene */ sourceHeld: false,
    /** picture to show in place of the resolved one, read right after the hook afterTAA: { texture, textures: [texture, targets.output.textures[1]] (the second carries the glare of thin lamps), width, height } in linear kilonits, in the size of targets.output, which stays untouched as the history */ over: null, /** true: render() does nothing, the canvas keeps its picture */ hold: false, far,
    targets: T, resize, render, stats, gfx, shadows, gtao, taa, bloom, exposure, local, grade, signGlow, views: VIEWS, /** shows a debug view, for good or for a number of frames */ setView(name, frames = Infinity) { viewId = Math.max(0, VIEWS.indexOf(name || '')); viewLeft = frames; }, history: { reset() { first = true; still = 0; }, /** what is seen has changed a little; keep: frames that the old picture still counts for, where it would stay behind as a ghost (lamps of another room in the panes) */ soften(keep = 1e3) { still = 0; cap = Math.min(cap, keep); } },
    /** true: the prepass also fills targets.gloss (rtfx.js) */ get gloss() { return gloss; }, set gloss(v) { v = !!v && halfFloat; if (v !== gloss) { gloss = v; scale = -1; } },
    /** phones with WebGL: full and quick pictures, see quick.js */ pair,
    /** phones and Macs: makes shaders ahead of time (prepare) and keeps count, see gate.js; null on other computers */ gate, /** things in the view that wait for their shaders */ get waiting() { return gate ? gate.stats.waiting + (pair?.asking || 0) : 0; },
    /** computers: programs ahead of their first use, see above */ ahead: request, go, get making() { return early?.making || 0; },
    lens, get focus() { return lensN ? focus : null; }, collect() { dirtyLists = true; }, invalidateShadows(sphere, now) { shadows.invalidate(sphere, now); still = 0; },
    addPass(stage, fn) { if (!hooks[stage]) throw new Error('unknown pipeline stage ' + stage); hooks[stage].push(fn); return () => { const i = hooks[stage].indexOf(fn); if (i >= 0) hooks[stage].splice(i, 1); }; },
    dispose() { freeTargets(); shadows.dispose(); pair?.dispose(); },
  };
  return self;
}
