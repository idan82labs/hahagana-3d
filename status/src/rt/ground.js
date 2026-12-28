// The ground in reflections: not triangles but a picture from straight above. Meshes named `ground/…` are drawn once in their material colours (ALB) and once as
// heights; the first is then lit into a small HDR picture (uRtGround) whenever sun, lamps or the outer shadow cascade change, so road markings, shadows and
// pools of lamp light appear in the facade for one texture lookup. Two layers: the whole square and, almost three times as fine, the streets around the building. Without such meshes assets/geo/site_albedo_top.json { file, x0, y0, x1, y1 } (B frame, metres) is used.
import * as THREE from 'three';
import { G } from '../render/globals.js';
import { COMMON } from '../render/glsl/common.glsl.js';
import { RT, rtUniforms as U } from './trace.glsl.js';
import { PAINT_ROW, stageOf } from './flags.js';
import { houseOf } from '../core/house.js';

const SIZE = 360, HN = 512, LOW = -60, HIGH = 140; // square around the building, metres
const TOP = /* glsl */`uniform vec4 uTop; in float aMat; in vec4 color; flat out int vMat; out vec3 vCol; out float vY;
  void main() { vec3 p = (modelMatrix * vec4(position, 1.)).xyz; vMat = int(aMat + .5); vCol = color.rgb; vY = p.y; gl_Position = vec4((p.xz - uTop.xy) * uTop.z * 2. - 1., 1. - 2. * (p.y - ${LOW.toFixed(1)}) / ${(HIGH - LOW).toFixed(1)}, 1.); }`; // highest surface = nearest

/** worker: vec = call of builder.js; heights(x0, z0, step, n, array) hands the finished height field to the CPU side */
export function createGround(ctx, { call, heights, job, middle }) {
  const X0 = middle[0] - SIZE / 2, Z0 = middle[1] - SIZE / 2, { facts, extent: { box, c } } = houseOf(ctx), [sx, sy] = facts.light?.street || c, near = Math.max(128, Math.min(SIZE, Math.max(box[2] - box[0], box[3] - box[1]) + 50)); U.uRtGroundXf.value.set(1 / SIZE, 1 / SIZE, -X0 / SIZE, -Z0 / SIZE);
  const PLACES = [[X0, Z0, SIZE], [sx - near / 2, -sy - near / 2, near]]; // layers of the picture: corner and side (m), in the world. The second holds the streets that one sees in the façades (light.street of building.json, plan metres; here the junction, the zebra crossings and the plaza)
  const { renderer, assets, pipeline } = ctx, gl = renderer.getContext(), float = !!gl.getExtension('EXT_color_buffer_float'), gfx = pipeline?.gfx, meshes = new Map(), top = new THREE.Scene(), cam = new THREE.Camera(); top.matrixWorldAutoUpdate = false;
  let N = 0, alb = null, lit = null, dirty = true, band = -1, picture = null, version = 0, done = 0, sig = ''; const bands = () => (ctx.deterministic ? 1 : N > 1024 ? 6 : 3);
  const pass = (name, out) => new THREE.ShaderMaterial({ name: 'rt:' + name, glslVersion: THREE.GLSL3, vertexShader: TOP, fragmentShader: `uniform highp sampler2D uMatTex; uniform highp usampler2D uRtTex; flat in int vMat; in vec3 vCol; in float vY; layout(location=0) out vec4 o; void main() { ${out} }`, uniforms: { uMatTex: G.uMatTex, uRtTex: U.uRtTex, uTop: { value: new THREE.Vector4(X0, Z0, 1 / SIZE, 0) } }, side: THREE.DoubleSide, toneMapped: false });
  const colour = pass('ground-colour', `float relief = vMat < ${PAINT_ROW} ? unpackHalf2x16(texelFetch(uRtTex, ivec2(vMat * 2 + 1, 0), 0).z).x : 1.; o = vec4(sqrt(clamp(texelFetch(uMatTex, ivec2(5, vMat), 0).rgb * vCol, 0., 1.)), .5 + .5 * relief);`), height = pass('ground-height', 'o = vec4(vY, 1., 0., 1.);');
  const flat = new THREE.MeshBasicMaterial({ toneMapped: false, side: THREE.DoubleSide });
  const full = new THREE.Mesh(new THREE.BufferGeometry()); full.geometry.setDrawRange(0, 3); // no vertex buffers: drawn outside of renderer.render() nobody would upload them
  let light = null;

  function draw(material, target, clear, layer = 0) {
    for (const m of top.children) m.material = material; const old = renderer.getRenderTarget(), c = renderer.getClearColor(new THREE.Color()), a = renderer.getClearAlpha(), auto = renderer.shadowMap.enabled; renderer.shadowMap.enabled = false;
    if (material.uniforms) { const [x, z, s] = PLACES[layer]; material.uniforms.uTop.value.set(x, z, 1 / s, 0); }
    renderer.setRenderTarget(target, layer); renderer.setClearColor(0x000000, clear); renderer.clear(true, true, false); renderer.render(top, cam); renderer.setRenderTarget(old); renderer.setClearColor(c, a); renderer.shadowMap.enabled = auto;
  }
  function targets(n) {
    if (N === n) return; N = n; alb?.dispose(); lit?.dispose(); band = -1;
    alb = new THREE.WebGLArrayRenderTarget(n, n, 2, { type: THREE.UnsignedByteType, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter, depthBuffer: true, generateMipmaps: false });
    lit = new THREE.WebGLArrayRenderTarget(n, n, 2, { ...(float ? { type: THREE.UnsignedInt101111Type, format: THREE.RGBFormat } : { type: gfx.HDR }), minFilter: THREE.LinearMipmapLinearFilter, magFilter: THREE.LinearFilter, depthBuffer: false, generateMipmaps: false }); lit.texture.anisotropy = 8;
    lit.scissorTest = true;
  }
  /** colours and heights; called when ground meshes arrived */
  async function capture() {
    const now = ++version; targets(ctx.quality.name === 'high' || ctx.quality.name === 'ultra' ? 2048 : 1024); if (!top.children.length) return;
    draw(colour, alb, 0); draw(colour, alb, 0, 1); light = null; sig = ''; const t = new THREE.WebGLRenderTarget(HN, HN, { type: float ? THREE.FloatType : gfx.HDR, format: THREE.RGBAFormat, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, depthBuffer: true }); draw(height, t, 0);
    const px = float ? new Float32Array(HN * HN * 4) : new Uint16Array(HN * HN * 4); try { await renderer.readRenderTargetPixelsAsync(t, 0, 0, HN, HN, px); } finally { t.dispose(); } if (now !== version) return;
    if (!float) return field(Float32Array.from(px, THREE.DataUtils.fromHalfFloat), now); await field(px, now);
  }
  /** px: height, covered, -, - per texel */
  async function field(px, now) {
    const { out } = await call('fill', { px, n: HN }, [px.buffer]); if (now !== version || !out) return; const m = HN * HN, half = new Uint16Array(out.buffer, m * 4, m), [lo, hi] = out.subarray(m * 1.5);
    U.uRtHeight.value?.dispose(); const tex = U.uRtHeight.value = new THREE.DataTexture(half, HN, HN, THREE.RedFormat, THREE.HalfFloatType); tex.minFilter = tex.magFilter = THREE.LinearFilter; tex.needsUpdate = true; const s = SIZE / HN; heights(X0 + s / 2, Z0 + s / 2, s, HN, out.subarray(0, m));
    [U.uRtGroundXf, U.uRtGroundNear].forEach((u, i) => { const [x, z, s] = PLACES[i]; u.value.set(1 / s, 1 / s, -x / s, -z / s); }); U.uRtGroundPar.value.set(lo, hi, SIZE / N, 0); band = 0; light ??= lighting(); sig = ''; // visible (w = 1) as soon as the first lighting is complete
  }
  const lighting = () => gfx.material('rt:ground-light', `${COMMON}${RT} uniform sampler2DArray uAlb; uniform vec4 uPlace; layout(location=0) out vec4 o; // corner, texel (m), layer
    void main() {
      vec4 a = texelFetch(uAlb, ivec3(gl_FragCoord.xy, uPlace.w), 0); float micro = a.a > .5 ? a.a * 2. - 1. : 1.; vec3 alb = a.a > .5 ? a.rgb * a.rgb : vec3(.17, .16, .13), p = vec3(gl_FragCoord.x, 0., gl_FragCoord.y) * uPlace.z + vec3(uPlace.x, 0., uPlace.y); p.y = rtGroundHeight(p);
      vec3 n = normalize(vec3(p.y - rtGroundHeight(p + vec3(1.4, 0., 0.)), 1.4, p.y - rtGroundHeight(p + vec3(0., 0., 1.4)))); float nl = max(dot(n, uSunDir), 0.), sun = nl * clamp(nl + 2. * micro * micro - 1., 0., 1.); int c = uShadowCount - 1; // the outer cascade only: it does not follow the camera
      if (sun > 0. && c >= 0 && uShadowBox[c].z > .5) { vec3 q = (uShadowMat[c] * vec4(p + (n * 1.2 + uSunDir) * uShadowTexel[c], 1.)).xyz; vec2 e = abs(q.xy - .5); float m = max(e.x, e.y); if (m < .495 && q.z > 0. && q.z < 1.) sun *= mix(1., mix(textureGrad(uShadowTex, vec4(q.xy, float(c), q.z), vec2(0.), vec2(0.)), 1., smoothstep(.44, .495, m)), uShadowPar.y); }
      o = vec4(alb * mix(1., .55, uWet) * INV_PI * (uSunE * sun + rtOutside(p, n, rtLamps(p)) * multiBounceAO(micro, alb)), 1.);
    }`, { ...U, uRtGround: { value: null }, uAlb: { value: alb.texture }, uPlace: { value: new THREE.Vector4() } }, { vertexShader: 'void main() { gl_Position = vec4(gl_VertexID == 1 ? 3. : -1., gl_VertexID == 2 ? 3. : -1., 0., 1.); }' });
  const key = () => { const s = G.uSunE.value, d = G.uSunDir.value, a = G.uLampA.value, b = G.uLampB.value, z = G.uSkySH.value[0]; return [s.x, s.z, d.x, d.y, z.x, z.y, z.z, a.z, b.x, b.y, G.uWet.value].map(v => v.toPrecision(3)).join() + U.uOutTex.value?.version; };

  // after the shadows of a frame are drawn: one band per frame, first of the one layer, then of the other; mip levels when the last one is done
  pipeline?.addPass?.('cascade', a => { if (a.index === G.uShadowCount.value - 1) dirty = true; });
  pipeline?.addPass?.(stageOf(ctx), () => {
    if (!light || !lit || U.uRtTex.value === null || !gfx.there(/^rt:/)) return; if (band < 0) { const k = key(); if (k !== sig || dirty) { sig = k; dirty = false; band = 0; } else return; }
    const n = bands(), h = Math.ceil(N / n), old = renderer.getRenderTarget(); light.uniforms.uAlb.value = alb.texture;
    for (let left = ctx.deterministic ? 2 * n : 1; left--;) {
      const k = Math.floor(band / n), [x, z, s] = PLACES[k]; light.uniforms.uPlace.value.set(x, z, s / N, k); light.uniformsNeedUpdate = true;
      lit.scissor.set(0, band % n * h, N, h); renderer.setRenderTarget(lit, k); gfx.drawGeometry(full, light); band++;
    }
    renderer.setRenderTarget(old); if (band < 2 * n) return; band = -1; done++;
    const t = renderer.properties.get(lit.texture).__webglTexture; renderer.state.activeTexture(gl.TEXTURE0); renderer.state.bindTexture(gl.TEXTURE_2D_ARRAY, t); gl.generateMipmap(gl.TEXTURE_2D_ARRAY); U.uRtGround.value = lit.texture; U.uRtGroundPar.value.w = 1;
  });

  let due = Infinity; const soon = () => { due = performance.now() + (ctx.deterministic ? 0 : 250); };
  assets.jsonOpt('assets/geo/site_albedo_top.json').then(async j => { if (!j?.file) return; const map = await assets.tex('assets/geo/' + j.file, { srgb: true, repeat: false }); picture = { ...j, map }; if (!meshes.size) soon(); }).catch(e => ctx.report?.('rt: ground picture', e));
  return {
    zone: { x0: X0, z0: Z0, size: SIZE },
    add(mesh) { const g = mesh.geometry; if (!g?.attributes.aMat || meshes.has(mesh)) return; const m = new THREE.Mesh(g, colour); m.frustumCulled = m.matrixAutoUpdate = m.matrixWorldAutoUpdate = false; if (!meshes.size) pipeline?.ahead?.([m, new THREE.Mesh(g, height)], { flat: true }); meshes.set(mesh, m); top.add(m); soon(); },
    update() { if (performance.now() < due || !gfx || !gfx.there(/^rt:/)) return; due = Infinity; for (const [s, m] of meshes) { s.updateWorldMatrix(true, false); m.matrixWorld.copy(s.matrixWorld); } job('ground', async () => { if (meshes.size) await capture(); else if (picture) await fromPicture(); }); },
    restore() { N = 0; if (meshes.size || picture) soon(); }, /** colours changed */ refresh() { if (meshes.size) soon(); },
    get stats() { return { meshes: meshes.size, size: N, lit: done }; },
  };
  /** no meshes, only a picture of the ground: flat at the level of the street unless data/site/levels.json knows better */
  async function fromPicture() {
    const now = ++version; targets(1024); const { x0, y0, x1, y1, map } = picture, q = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), flat); flat.map = map; q.frustumCulled = false; const put = ([X, Z, S]) => { const u = x => (x - X) / S * 2 - 1, v = z => (z - Z) / S * 2 - 1; q.position.set((u(x0) + u(x1)) / 2, (v(-y0) + v(-y1)) / 2, 0); q.scale.set((u(x1) - u(x0)) / 2, (v(-y1) - v(-y0)) / 2, 1); q.updateMatrixWorld(true); };
    const s = new THREE.Scene(); s.add(q); s.matrixWorldAutoUpdate = false; flat.onBeforeCompile = f => { f.fragmentShader = f.fragmentShader.replace('#include <dithering_fragment>', 'gl_FragColor = vec4(sqrt(max(diffuseColor.rgb, 0.)), 1.);'); }; const old = renderer.getRenderTarget(); PLACES.forEach((place, i) => { put(place); renderer.setRenderTarget(alb, i); renderer.setClearColor(0, 0); renderer.clear(true, true, false); renderer.render(s, cam); }); renderer.setRenderTarget(old); light = null;
    const L = await assets.jsonOpt('data/site/levels.json'), px = new Float32Array(HN * HN * 4); for (let j = 0; j < HN; j++) for (let i = 0; i < HN; i++) { const x = X0 + (i + .5) / HN * SIZE, y = -(Z0 + (j + .5) / HN * SIZE), a = L ? Math.round((x - L.x0) / L.step) : 0, b = L ? Math.round((y - L.y0) / L.step) : 0, z = L ? L.z[b]?.[a] : -.82; if (z !== undefined && z !== null) { px[(j * HN + i) * 4] = z; px[(j * HN + i) * 4 + 1] = 1; } } if (now === version) await field(px, now);
  }
}
