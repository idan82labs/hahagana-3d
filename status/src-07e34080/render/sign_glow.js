// Soft light that back-lit letters throw on what is behind them: the big STATUS sign on glass, panels and fins, the names of the shops on their band.
// The shape comes from the letters themselves: when a floor arrives (event `chunk`), the triangles of its luminous back plates (material fac_halo) are copied and sorted into
// signs. Each is drawn once from the front, blurred at three widths and shown as an additive picture between the letters and the wall, after the glass. Nothing is baked or
// exported: a new sign gives a new glow, the colour follows the material table.
import * as THREE from 'three';
import { G } from './globals.js';
import { COMMON, VERTEX } from './glsl/common.glsl.js'; import { shown } from './direct.js'; import { houseOf } from '../core/house.js';

const PLATE = 'fac_halo', GAP = .5; // parts of one sign stand closer together than GAP (m)
/** sigma: widths of the blur (standard deviation, m), share: what each adds, as a share of the plate's luminance; pad: margin around the letters, behind: distance of the picture from the back of the plate, cell: size of its pixels (m) */
const BIG = { sigma: [.05, .13, .34], share: [.12, .07, .03], pad: 1.1, behind: .04, cell: .03 };       // a surface 10 to 25 cm behind the letters: glass, fins. In the evening (exposure 20): 206 of 255 at the edge, 103 after 15 cm, 32 after 40 cm, as in the brochure
const SHOP = { sigma: [.012, .03, .07], share: [.06, .12, .04], pad: .24, behind: .015, cell: .008 };   // the band 2 cm behind them: 110, 60 after 25 mm, 20 after 60 mm where a close view is exposed for the white letters

export function createSignGlow(gfx) {
  const { renderer, gl, ctx } = gfx, signs = [], house = houseOf(ctx), { ground, last, roof } = house.at, /** storeys that can carry signs */ floors = [ground, last - 2, last - 1, last, roof], _v = new THREE.Vector3(), UP = new THREE.Vector3(0, 1, 0), NOTHING = new THREE.MeshBasicMaterial({ visible: false });
  ctx.events?.addEventListener('chunk', e => { try { for (const m of e.detail?.res?.meshes || []) if (floors.includes(m.userData.level)) take(m); } catch (x) { ctx.report?.('sign glow', x); } });
  /** copies the plates of `m`. The floor's meshes are cut and packed later, the copies hang beside them on the same floor */
  function take(m) {
    const g = m.geometry, P = g.attributes.position, A = g.attributes.aMat, a = A?.data?.array ?? A?.array, step = A?.data?.stride ?? 1, at0 = A?.offset ?? 0, id = ctx.materials?.table?.index?.[PLATE], I = g.index?.array; if (id === undefined || !P?.array?.length || !a?.length) return;
    const n = I ? I.length : P.count, parts = [], touch = (p, q) => { for (const k of ['x', 'y', 'z']) if (p.min[k] - GAP > q.max[k] || p.max[k] + GAP < q.min[k]) return false; return true; }, join = (p, q) => { p.box.union(q.box); for (const v of q.at) p.at.push(v); };
    for (let i = 0; i < n; i += 3) {
      if (a[(I ? I[i] : i) * step + at0] !== id) continue; const t = { box: new THREE.Box3(), at: [] }; for (let k = 0; k < 3; k++) { _v.fromBufferAttribute(P, I ? I[i + k] : i + k); t.box.expandByPoint(_v); t.at.push(_v.x, _v.y, _v.z); }
      const p = parts.find(p => touch(p.box, t.box)); if (p) join(p, t); else parts.push(t);
    }
    if (!parts.length) return; for (let i = 0; i < parts.length; i++) for (let j = parts.length - 1; j > i; j--) if (touch(parts[i].box, parts[j].box)) { join(parts[i], parts[j]); parts.splice(j, 1); j = parts.length; }
    const O = ctx.materials.light?.outlines?.[m.userData.level] || [], mid = O.length ? O.reduce((s, q) => [s[0] + q[0] / O.length, s[1] - q[1] / O.length], [0, 0]) : [house.extent.c[0], -house.extent.c[1] - 1]; // the middle of the building tells which way a plate looks
    for (const { box, at } of parts) {
      const s = box.getSize(new THREE.Vector3()), c = box.getCenter(new THREE.Vector3()), flat = s.z < s.x; if (Math.min(s.x, s.z) > .1 || s.y < .1 || signs.some(q => q.holder.parent && q.source.userData.level === m.userData.level && q.c.distanceTo(c) < .1)) continue; // plates hang upright, along x or z; a file that comes a second time brings nothing new
      const normal = flat ? new THREE.Vector3(0, 0, Math.sign(c.z - mid[1]) || 1) : new THREE.Vector3(Math.sign(c.x - mid[0]) || 1, 0, 0), kind = s.y > 2 ? BIG : SHOP;
      const q = { at: new Float32Array(at), plate: null, kind, source: m, holder: m.parent, normal, side: new THREE.Vector3().crossVectors(UP, normal), c, half: [(flat ? s.x : s.z) / 2 + kind.pad, s.y / 2 + kind.pad], back: (flat ? s.z : s.x) / 2 + kind.behind, uploaded: false, mesh: null, picture: null, failed: false }; hang(q); signs.push(q);
    }
  }
  /** three.js only uploads buffers of what hangs in the scene: the copy hangs there, never drawn, until the picture is made */
  function hang(q) {
    const g = new THREE.BufferGeometry(), a = new THREE.BufferAttribute(q.at, 3); a.onUpload(() => { q.uploaded = true; }); g.setAttribute('position', a); q.uploaded = false;
    q.plate = new THREE.Mesh(g, NOTHING); q.plate.name = 'sign-plate'; q.plate.userData = { unseen: true, shadowMaterial: null, depthMaterial: null }; q.holder.add(q.plate); ctx.pipeline?.collect?.();
  }
  /** one plate and one blur for all signs: materials of their own would be programs of their own, each made from the start */
  const mask = new THREE.ShaderMaterial({ name: 'sign-plate', glslVersion: THREE.GLSL3, side: THREE.DoubleSide, depthTest: false, depthWrite: false, blending: THREE.NoBlending, toneMapped: false, uniforms: { uBox: { value: null }, uSide: { value: null } },
    vertexShader: 'uniform vec4 uBox; uniform vec3 uSide; void main() { gl_Position = vec4((vec2(dot(position, uSide), position.y) - uBox.xy) / uBox.zw, 0., 1.); }', fragmentShader: 'layout(location=0) out vec4 o; void main() { o = vec4(1.); }' });
  const blur = gfx.material('sign-blur', `uniform sampler2D uSrc; uniform ivec2 uDir; uniform vec3 uS; uniform int uR; layout(location=0) out vec4 o; in vec2 vUv; // the second pass writes roots: eight bits then have enough steps in the faint end of the glow
      void main() { ivec2 p = ivec2(gl_FragCoord.xy), m = textureSize(uSrc, 0) - 1; vec3 s = vec3(0.), w = vec3(0.); for (int i = -uR; i <= uR; i++) { vec3 k = exp(-.5 * float(i * i) / (uS * uS)); s += texelFetch(uSrc, clamp(p + uDir * i, ivec2(0), m), 0).rgb * k; w += k; } s /= w; o = vec4(uDir.y > 0 ? sqrt(s) : s, 1.); }`,
    { uSrc: { value: null }, uDir: { value: new THREE.Vector2() }, uS: { value: new THREE.Vector3() }, uR: { value: 1 } });
  const shine = (picture, col, share) => shown(new THREE.ShaderMaterial({ name: 'sign-glow', glslVersion: THREE.GLSL3, transparent: true, depthWrite: false, toneMapped: false, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor, blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.OneFactor, // hdr.a steers the resolve: untouched
      uniforms: { ...G, uGlow: { value: picture }, uCol: { value: col }, uShare: { value: share } }, vertexShader: `${VERTEX} out vec2 vUv; void main() { vUv = uv; gl_Position = clipPosition((modelMatrix * vec4(position, 1.)).xyz); }`,
      fragmentShader: `${COMMON} uniform sampler2D uGlow; uniform vec3 uCol, uShare; in vec2 vUv; layout(location=0) out vec4 o; void main() { vec2 q = min(vUv, 1. - vUv); vec3 g = texture(uGlow, vUv).rgb; float k = dot(g * g, uShare) * smoothstep(0., .08, min(q.x, q.y)); o = vec4(uCol * (k * uLampA.w), 0.); }` }));
  function build(q) {
    const e = ctx.matDefs?.[PLATE]?.emit; if (!e) { q.failed = true; return; } const { kind, half, side } = q, cell = kind.cell * (ctx.quality?.lean ? 2 : 1), w = Math.ceil(2 * half[0] / cell), h = Math.ceil(2 * half[1] / cell), px = 1 / cell, box = new THREE.Vector4(side.dot(q.c), q.c.y, half[0], half[1]);
    const near = { minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter }, a = gfx.target(w, h, { name: 'signA', ...near }), c = gfx.target(w, h, { name: 'signB', ...near }), rt = q.picture = gfx.target(w, h, { name: 'signGlow', type: THREE.UnsignedByteType, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter, anisotropy: 4 });
    mask.uniforms.uBox.value = box; mask.uniforms.uSide.value = side; mask.uniformsNeedUpdate = true; renderer.setRenderTarget(a); renderer.setClearColor(0x000000, 0); renderer.clear(true, false, false); gfx.drawGeometry(q.plate, mask); q.plate.removeFromParent(); q.plate.geometry.dispose(); q.plate = null;
    const u = blur.uniforms; u.uS.value.set(...kind.sigma).multiplyScalar(px); u.uR.value = Math.ceil(kind.sigma[2] * px * 2.6); u.uSrc.value = a.texture; u.uDir.value.set(1, 0); blur.uniformsNeedUpdate = true; gfx.draw(blur, c); u.uSrc.value = c.texture; u.uDir.value.set(0, 1); blur.uniformsNeedUpdate = true; gfx.draw(blur, rt);
    renderer.setRenderTarget(null); u.uSrc.value = null; for (const x of [a, c]) x.dispose(); renderer.state.activeTexture(gl.TEXTURE0); renderer.state.bindTexture(gl.TEXTURE_2D, renderer.properties.get(rt.texture).__webglTexture); gl.generateMipmap(gl.TEXTURE_2D);
    const col = new THREE.Color(e.color).multiplyScalar(e.knits), quad = new THREE.PlaneGeometry(2 * half[0], 2 * half[1]).applyMatrix4(new THREE.Matrix4().makeBasis(side, UP, q.normal).setPosition(q.c.clone().addScaledVector(q.normal, -q.back)));
    const mesh = q.mesh = new THREE.Mesh(quad, shine(rt.texture, new THREE.Vector3(col.r, col.g, col.b), new THREE.Vector3(...kind.share)));
    mesh.name = 'sign-glow'; mesh.userData = { overGlass: true, shadowMaterial: null, depthMaterial: null, level: q.source.userData.level }; q.holder.add(mesh); mesh.updateMatrixWorld(true);
  }
  return {
    signs, /** meshes with the programs of the signs, for pipeline.js, ahead() */ samples: [new THREE.Mesh(new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(new Float32Array(9), 3)), mask), new THREE.Mesh(new THREE.PlaneGeometry(1, 1), shine(null, new THREE.Vector3(), new THREE.Vector3()))],
    /** before the visibility test of a frame: no sign, no glow (dark, or its floor is cut open: the draw range ends below the letters then) */
    before() { for (const q of signs) if (q.mesh) q.mesh.visible = G.uLampA.value.w > 0 && q.source.visible && q.source.geometry.drawRange.count === Infinity; },
    /** inside a frame, after the picture is finished: pictures for the signs that have arrived */
    after() { if (!ctx.matDefs || !gfx.there(/^sign-(plate|blur)$/) || !signs.some(q => q.plate && q.uploaded && !q.failed)) return; for (const q of signs) if (q.plate && q.uploaded && !q.failed) try { build(q); } catch (x) { q.failed = true; ctx.report?.('sign glow', x); } ctx.pipeline?.collect?.(); },
    lost() { for (const q of signs) { q.mesh?.removeFromParent(); q.mesh = q.picture = null; q.plate?.removeFromParent(); hang(q); } },
  };
}
