// Soft light that the back-lit letters of the STATUS sign throw on the glass, the panels and the fins behind them.
// The shape comes from the sign itself: when the top floors arrive (event `chunk`), the triangles of its luminous back plate (material fac_halo) are copied. They are drawn
// once from the front, blurred at three widths and shown as an additive picture between the fins and the letters, after the glass. Nothing is baked or exported: a new
// sign gives a new glow, the colour follows the material table.
import * as THREE from 'three';
import { G } from './globals.js';
import { COMMON, VERTEX } from './glsl/common.glsl.js';

const PLATE = 'fac_halo', FROM = 8, N = 256, PAD = 1.1, BEHIND = .04; // lowest floor (index) that can carry the big sign (the shop signs use the plate as well), size of the picture, margin around the letters (m), distance of the picture from the back of the plate (m)
/** widths of the blur (standard deviation, m) and what each adds, as a share of the plate's luminance: a surface 10 to 25 cm behind the letters */
const SIGMA = [.05, .13, .34], SHARE = [.30, .22, .10];

export function createSignGlow(gfx) {
  const { renderer, gl, ctx } = gfx; let plate = null, mesh = null, rt = null;
  ctx.events?.addEventListener('chunk', e => { try { for (const m of e.detail?.res?.meshes || []) if (!plate && m.userData.level >= FROM) take(m); } catch (x) { ctx.report?.('sign glow', x); } });
  /** copy of the plate: triangles of `m` with its material. The floor's meshes are cut and packed later, the copy hangs beside them on the same floor */
  function take(m) {
    const g = m.geometry, P = g.attributes.position, A = g.attributes.aMat, id = ctx.materials?.table?.index?.[PLATE], I = g.index?.array; if (id === undefined || !A || !P?.array?.length || !(A.data?.array ?? A.array)?.length) return;
    const n = I ? I.length : P.count, out = []; for (let i = 0; i < n; i += 3) { const a = I ? I[i] : i; if (A.getX(a) !== id) continue; for (let k = 0; k < 3; k++) { const v = I ? I[i + k] : i + k; out.push(P.getX(v), P.getY(v), P.getZ(v)); } }
    if (!out.length) return; const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(out), 3)); geo.computeBoundingBox(); const s = geo.boundingBox.getSize(new THREE.Vector3()); if (s.x < 2 || s.y < 2 || s.z > 1) return; // the sign hangs on the street side and looks along +z
    plate = { geo, source: m, holder: m.parent };
  }
  function build() {
    const e = ctx.matDefs?.[PLATE]?.emit; if (!e) return; const b = plate.geo.boundingBox, cx = (b.min.x + b.max.x) / 2, cy = (b.min.y + b.max.y) / 2, h = Math.max(b.max.x - b.min.x, b.max.y - b.min.y) / 2 + PAD, px = N / (2 * h), r = Math.ceil(SIGMA[2] * px * 2.6);
    const mask = new THREE.ShaderMaterial({ name: 'sign-plate', glslVersion: THREE.GLSL3, side: THREE.DoubleSide, depthTest: false, depthWrite: false, blending: THREE.NoBlending, toneMapped: false, uniforms: { uBox: { value: new THREE.Vector3(cx, cy, h) } },
      vertexShader: 'uniform vec3 uBox; void main() { gl_Position = vec4((position.xy - uBox.xy) / uBox.z, 0., 1.); }', fragmentShader: 'layout(location=0) out vec4 o; void main() { o = vec4(1.); }' });
    const blur = gfx.material('sign-blur', `uniform sampler2D uSrc; uniform ivec2 uDir; uniform vec3 uS; uniform int uR; layout(location=0) out vec4 o; in vec2 vUv;
      void main() { ivec2 p = ivec2(gl_FragCoord.xy), m = textureSize(uSrc, 0) - 1; vec3 s = vec3(0.), w = vec3(0.); for (int i = -uR; i <= uR; i++) { vec3 k = exp(-.5 * float(i * i) / (uS * uS)); s += texelFetch(uSrc, clamp(p + uDir * i, ivec2(0), m), 0).rgb * k; w += k; } o = vec4(s / w, 1.); }`,
      { uSrc: { value: null }, uDir: { value: new THREE.Vector2() }, uS: { value: new THREE.Vector3(...SIGMA).multiplyScalar(px) }, uR: { value: r } });
    const near = { minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter }, a = gfx.target(N, N, { name: 'signA', ...near }), c = gfx.target(N, N, { name: 'signB', ...near }); rt = gfx.target(N, N, { name: 'signGlow', generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter });
    const m = new THREE.Mesh(plate.geo, mask); renderer.setRenderTarget(a); renderer.setClearColor(0x000000, 0); renderer.clear(true, false, false); gfx.drawGeometry(m, mask);
    const u = blur.uniforms; u.uSrc.value = a.texture; u.uDir.value.set(1, 0); blur.uniformsNeedUpdate = true; gfx.draw(blur, c); u.uSrc.value = c.texture; u.uDir.value.set(0, 1); blur.uniformsNeedUpdate = true; gfx.draw(blur, rt);
    renderer.setRenderTarget(null); for (const x of [a, c, mask, blur]) x.dispose(); renderer.state.activeTexture(gl.TEXTURE0); renderer.state.bindTexture(gl.TEXTURE_2D, renderer.properties.get(rt.texture).__webglTexture); gl.generateMipmap(gl.TEXTURE_2D);
    const col = new THREE.Color(e.color).multiplyScalar(e.knits), quad = new THREE.PlaneGeometry(2 * h, 2 * h).translate(cx, cy, b.min.z - BEHIND);
    mesh = new THREE.Mesh(quad, new THREE.ShaderMaterial({ name: 'sign-glow', glslVersion: THREE.GLSL3, transparent: true, depthWrite: false, toneMapped: false, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor, blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.OneFactor, // hdr.a steers the resolve: untouched
      uniforms: { ...G, uGlow: { value: rt.texture }, uCol: { value: new THREE.Vector3(col.r, col.g, col.b) } }, vertexShader: `${VERTEX} out vec2 vUv; void main() { vUv = uv; gl_Position = clipPosition((modelMatrix * vec4(position, 1.)).xyz); }`,
      fragmentShader: `${COMMON} uniform sampler2D uGlow; uniform vec3 uCol; in vec2 vUv; layout(location=0) out vec4 o; void main() { vec2 q = min(vUv, 1. - vUv); float k = dot(texture(uGlow, vUv).rgb, vec3(${SHARE.map(v => v.toFixed(3)).join()})) * smoothstep(0., .08, min(q.x, q.y)); o = vec4(uCol * (k * uLampA.w), 0.); }` }));
    mesh.name = 'sign-glow'; mesh.userData = { overGlass: true, shadowMaterial: null, depthMaterial: null, level: plate.source.userData.level }; plate.holder.add(mesh); mesh.updateMatrixWorld(true); ctx.pipeline?.collect?.();
  }
  return {
    get mesh() { return mesh; },
    /** before the visibility test of a frame: no sign, no glow (dark, or its floor is cut open: the draw range ends below the letters then) */
    before() { if (mesh) mesh.visible = G.uLampA.value.w > 0 && plate.source.visible && plate.source.geometry.drawRange.count === Infinity; },
    /** inside a frame, after the picture is finished */
    after() { if (plate && !mesh && ctx.matDefs) try { build(); } catch (x) { plate = null; ctx.report?.('sign glow', x); } },
    lost() { rt = null; mesh?.removeFromParent(); mesh = null; },
  };
}
