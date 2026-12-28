// Cached cascaded sun shadows. Cascades are texel-snapped boxes around the focus of the view (a clipmap, not a frustum fit), so turning the
// camera re-renders nothing and moving it re-renders one cascade now and then. Depth lives in a raw WebGL2 texture array (one FBO per layer).
// GLSL: `float sunShadow(vec3 wpos, vec3 n)` – PCSS-style contact hardening: blocker search in a 4x4 min-depth map, then a rotated Vogel disc
// of hardware-filtered taps with an exact receiver-plane depth for every tap (no acne without needing a large bias).
import * as THREE from 'three';
import { G } from './globals.js';
import { COMMON } from './glsl/common.glsl.js';
import { lean, direct } from '../core/quality.js'; import { houseOf } from '../core/house.js';

// Phones keep the depth in 16 bits (19 instead of 38 MB): one step is then up to 8 mm along the light, and the surface that asks stands off by that much more
const STEP = lean ? 1.2e-5 : 0;

export const SHADOWS = /* glsl */`
#ifndef SHADOWS_GLSL
#define SHADOWS_GLSL
#ifndef SHADOW_COORD
#define SHADOW_COORD gl_FragCoord.xy
#endif
// Fraction of the sun disc visible from wpos (n = geometric normal), cached cascades only. 1 outside the shadowed zone.
float cascadeShadow(vec3 wpos, vec3 n) {
  float nl = dot(n, uSunDir);
  if (uShadowCount == 0 || uShadowPar.y <= 0.) return 1.;
  if (nl <= .004) return 1. - uShadowPar.y;
  vec2 rnd = blueNoise2(SHADOW_COORD); float sinT = sqrt(max(0., 1. - nl * nl)); vec3 q = vec3(0.); int c = 0; float texel = 1., edge = 1.;
  for (; c < 4; c++) {
    if (c >= uShadowCount) return 1.;
    if (uShadowBox[c].z < .5) continue;
    texel = uShadowTexel[c]; vec3 p = wpos + n * (texel * (.35 + 1.15 * sinT)) + uSunDir * (.002 + texel * .25${STEP ? ` + uShadowBox[c].y * ${STEP}` : ''});
    q = (uShadowMat[c] * vec4(p, 1.)).xyz; vec2 a = abs(q.xy - .5); edge = .5 - max(a.x, a.y);
    float band = c == uShadowCount - 1 ? 0. : .04 * rnd.x; // stochastic cross-fade into the next cascade
    if (edge > .012 + band && q.z > 0. && q.z < 1.) break;
  }
  if (c >= uShadowCount) return 1.;
  float ext = uShadowBox[c].x * 2., range = uShadowBox[c].y, lay = float(c), sgn = uClipFar > .5 ? 1. : -1.;
  // receiver plane: metres of light depth per metre in the shadow map plane
  vec2 slope = clamp((mat3(uShadowMat[c]) * n).xy * ext / max(nl, .08), -8., 8.) * sgn / range; // d(depth)/d(metre)
  float phi = rnd.y * TAU, t = uClipFar > .5 ? q.z : 1. - q.z, maxR = clamp(ext * .02, .12, .9);
  float coarse = max(1. - smoothstep(.15, .5, nl), smoothstep(.6, 1.6, texel / max(distance(wpos, uCamPos) * uPixelAngle, 1e-6))), radius = texel * mix(1.25, max(uShadowPar.w, 1.25), coarse); // where a texel is larger than a pixel, or the sun only grazes the wall, the steps of the map would be seen: filter wider
  if (uShadowPar.w > 0.) { // blocker search
    float sum = 0., cnt = 0.; ivec2 asz = textureSize(uShadowAux, 0).xy; float bias = (texel * 4. * (length(slope) * range + .5)) / range${STEP ? ` + ${STEP * 1.5}` : ''};
    for (int i = 0; i < 6; i++) { vec2 o = vogelDisc(i, 6, phi) * maxR; vec2 u = q.xy + o / ext; if (any(greaterThan(abs(u - .5), vec2(.499)))) continue; float d = t + dot(o, slope) * sgn - texelFetch(uShadowAux, ivec3(u * vec2(asz), c), 0).r; if (d > bias) { sum += d; cnt += 1.; } } // distance above the plane of the receiver, so that a slanted wall does not take itself for a blocker; beyond the map (small ones, near by) nothing is known
    if (cnt > 0.) radius = clamp(sum / cnt * range * uShadowPar.x, radius, maxR);
  } else radius = texel * (1.5 + coarse);
  int taps = int(uShadowPar.z); float s = 0.;
  for (int i = 0; i < 24; i++) { if (i >= taps) break; vec2 o = vogelDisc(i, taps, phi) * radius; s += texture(uShadowTex, vec4(q.xy + o / ext, lay, q.z + dot(o, slope))); }
  s /= float(taps);
  if (c == uShadowCount - 1) s = mix(1., s, smoothstep(.0, .06, edge)); // fade out at the border of the hero zone
  return mix(1., s, uShadowPar.y);
}
/** … and what moves: vehicles draw their shadow into the green channel of the AO picture (stage afterPrepass), everywhere, also beyond the cascades */
float sunShadow(vec3 wpos, vec3 n) { float s = cascadeShadow(wpos, n); return s > 0. ? s * mix(1., texture(uAOTex, SHADOW_COORD / uResolution).g, uShadowPar.y) : s; }
#endif
`;

const _v = new THREE.Vector3(), _c = new THREE.Vector3(), _x = new THREE.Vector3(), _y = new THREE.Vector3(), _z = new THREE.Vector3(), _m = new THREE.Matrix4();

const _r = new THREE.Ray(), GUARD = 1.22; // boxes are this much larger than their slice, so that small camera moves cost nothing

/** the frustum a projection matrix really draws, in world space: `axis` runs through the middle of the picture (1 m of depth long), hx / hy = half the picture at 1 m,
 *  cx / cy = where its middle sits beside the optical axis. Read from the matrix, so a shifted lens (`camera.view`, nav/rig.js), zoom and any aspect are included */
export function readFrustum(view, projection, matrixWorld) {
  const p = projection.elements, m = matrixWorld.elements; view.hx = 1 / p[0]; view.hy = 1 / p[5]; view.cx = p[8] / p[0]; view.cy = p[9] / p[5];
  view.eye.set(m[12], m[13], m[14]); view.right.set(m[0], m[1], m[2]); view.up.set(m[4], m[5], m[6]); view.dir.set(-m[8], -m[9], -m[10]); view.axis.copy(view.dir).addScaledVector(view.right, view.cx).addScaledVector(view.up, view.cy); return view;
}
/** Ends of the slices of the view (view.ends, metres along the axis; view.first = where the first one begins). The last cascade is not among them: it is fixed, around the whole zone (radius `reach`).
 *  From afar: a geometric progression from the nearest visible point of the hero zone to the fixed cascade, so shadow texels stay about equally large in the picture.
 *  From near by, in rooms and on the pavement: where the distances in the picture say (`hist`, exposure.range.hist), so a view of a desk gets a map of that desk */
export function planSlices(view, hero, count, reach, hist = null) {
  const inside = hero.containsPoint(view.eye), h = Math.max(view.eye.y, .8), ends = view.ends ||= [], n = Math.max(0, count - 1); let near = inside ? 1.2 : 200; // h: height above the ground (parts of the streets lie below level 0)
  if (!inside) for (let k = 0; k < 17; k++) {
    if (k < 9) { // rays through the corners, the middle of the sides and the middle of the picture
      _r.origin.copy(view.eye); const d = _r.direction.copy(view.axis).addScaledVector(view.right, (k % 3 - 1) * view.hx).addScaledVector(view.up, (Math.floor(k / 3) - 1) * view.hy);
      if (d.y < -1e-3) near = Math.min(near, h / -d.y); if (_r.intersectBox(hero, _v)) near = Math.min(near, _v.sub(view.eye).dot(view.dir));
    } else { // corners of the zone that are in the picture
      const i = k - 9; _v.set((i & 1 ? hero.max : hero.min).x, (i & 2 ? hero.max : hero.min).y, (i & 4 ? hero.max : hero.min).z).sub(view.eye); const d = _v.dot(view.dir); if (d > 0 && d < near && Math.abs(_v.dot(view.right) / d - view.cx) < view.hx && Math.abs(_v.dot(view.up) / d - view.cy) < view.hy) near = d;
    }
  }
  near = Math.max(1, near * .85); view.near = near = view.near && Math.abs(Math.log2(near / view.near)) < .4 ? view.near : near; const k = GUARD * fitSlice(view, 0, 1, _v); // k: radius of a cascade per metre of distance
  view.first = near < 5 ? 0 : near; view.fit = !!(n && near < 8 && hist && fitEnds(hist, n, reach / k, view.fit ? ends : null, ends)); if (view.fit) { view.first = 0; return view; }
  ends.length = n; const ratio = Math.min(6.5, Math.max(1.3, Math.pow(reach / (k * near), 1 / Math.max(1, count)))); for (let i = 0; i < n; i++) ends[i] = near * Math.pow(ratio, i + 1); return view;
}
const CELLS = 168, ENDS = 35, GAP = 4 /* the next slice reaches at least twice as far: things that are just outside the picture get a good map too */, _sum = new Float64Array(ENDS + 1), _end = Float64Array.from({ length: ENDS }, (_, j) => Math.pow(2, 3.5 + j / 4) / 32); // possible ends: .35 to 128 m in quarter octaves
/** The best `n` ends for a picture that shows things at the distances `hist` (cells per eighth of an octave, from 1/32 m on): the sum of (shadow texel / pixel)^2 over all cells is as small as possible. A texel of a slice is
 *  as large as the slice reaches far, one of the fixed cascade as if it ended at `rest` metres. `old` = ends of the last frame: they stay while they are nearly as good, every change costs a cascade. false = nothing to see */
export function fitEnds(hist, n, rest, old, out) {
  let a = 0, all = 0; for (let j = 0; j <= ENDS; j++) { _sum[j] = j ? _sum[j - 1] : 0; for (const to = j < ENDS ? 28 + 2 * j : CELLS; a < to; a++) { const z = Math.pow(2, (a + .5) / 8) / 32; if (z < rest * 1.6) { _sum[j] += hist[a] / (z * z); all += hist[a]; } } } // sums of 1 / z^2 up to each end
  if (all < 1) return false; const cost = (i, j) => _end[j] * _end[j] * (_sum[j] - (i < 0 ? 0 : _sum[i])), tail = j => rest * rest * (_sum[ENDS] - _sum[j]); let best = Infinity, p = 0, q = 0, r = 0;
  for (let i = 0; i < ENDS; i++) {
    if (i < ENDS - 1 - (n - 1) * GAP && !_sum[i + 1]) continue; const c = cost(-1, i); if (c >= best) break; if (n < 2) { if (c + tail(i) < best) { best = c + tail(i); p = i; } continue; }
    for (let j = i + GAP; j < ENDS; j++) {
      const d = c + cost(i, j); if (d >= best) break; if (n < 3) { if (d + tail(j) < best) { best = d + tail(j); p = i; q = j; } continue; }
      for (let k = j + GAP; k < ENDS; k++) { const e = d + cost(j, k); if (e >= best) break; if (e + tail(k) < best) { best = e + tail(k); p = i; q = j; r = k; } }
    }
  }
  if (old && old.length === n) { let c = 0, i = -1; for (const e of old) { const j = Math.round((Math.log2(e * 32) - 3.5) * 4); c += cost(i, j); i = j; } if (c + tail(i) <= best * 1.3) return true; }
  out.length = n; out[0] = _end[p]; if (n > 1) out[1] = _end[q]; if (n > 2) out[2] = _end[r]; return true;
}
/** sphere around the part of the frustum between the depths n and f, centred on the middle of the picture -> radius, centre in `c` */
export function fitSlice(view, n, f, c) {
  const a = Math.abs(view.cx), b = Math.abs(view.cy), K = 1 + a * a + b * b, M = a * view.hx + b * view.hy, h2 = view.hx * view.hx + view.hy * view.hy, L = f - n;
  const s = Math.min(f, n + L * (K * L + 2 * M * f + h2 * (f + n)) / (2 * (K * L + M * (f + n)))), d = f - s; // there the near and the far corners are equally distant
  c.copy(view.eye).addScaledVector(view.axis, s); return Math.hypot(a * d + view.hx * f, b * d + view.hy * f, d);
}

/** phones: the last map but one always shows the house, so whatever the view does its shadows are there. CALM: ms between two maps that are drawn anew while the view moves and the hour is dragged or a storey opens or closes, SLOW: … while it moves slowly and a thing has come, gone or changed its model; while it moves fast these wait until it is over (a map costs about as much as the picture itself) */
const HOUSE = { center: new THREE.Vector3(), radius: 52 }, CALM = 120, SLOW = 400;
/** how many slices of the view have maps of their own, and how far the fixed ones begin */
export const slicesOf = (count, zone) => (direct && count > 2 ? [count - 1, HOUSE.radius] : [count, zone.radius]);

/** gfx = the helper object of pipeline.js; opts.zone = {center: Vector3, radius} hero zone covered by the last cascade */
export function createShadows(gfx, opts = {}) {
  const { renderer, gl } = gfx, { extent: { box: [x0, y0, x1, y1], c, top }, roofAt } = houseOf(gfx.ctx), half = v => Math.round(v * 2) / 2, high = Math.floor(roofAt / 2);
  HOUSE.center.set(half((x0 + x1) / 2), high, -half((y0 + y1) / 2)); HOUSE.radius = Math.ceil(Math.hypot((x1 - x0) / 2, (y1 - y0) / 2, Math.max(high, top - high)) + 3);
  const zone = opts.zone || { center: new THREE.Vector3(c[0] + 3, 10, -c[1] - 1), radius: Math.max(135, HOUSE.radius + 30) };
  const aux32 = !!gl.getExtension('EXT_color_buffer_float');
  let size = 0, count = 0, tex = null, auxTex = null, fbs = [], auxFbs = [], rts = [], auxRts = [], ext = null, auxExt = null;
  const cams = Array.from({ length: 4 }, () => { const c = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1); c.matrixAutoUpdate = c.matrixWorldAutoUpdate = false; return c; });
  const state = Array.from({ length: 4 }, () => ({ valid: false, dirty: true, r: 0, cx: 0, cy: 0, jx: 0, jy: 0, sun: new THREE.Vector3(), age: 0, planes: Array.from({ length: 4 }, () => new THREE.Vector4()) }));
  const auxMat = gfx.material('shadow-aux', /* glsl */`${COMMON}
    uniform highp sampler2DArray uDepthArr; uniform int uLayer; layout(location = 0) out vec4 o;
    void main() { ivec2 p = ivec2(gl_FragCoord.xy) * 4; float m = 1.; for (int y = 0; y < 4; y++) for (int x = 0; x < 4; x++) { float d = texelFetch(uDepthArr, ivec3(p + ivec2(x, y), uLayer), 0).r; m = min(m, uClipFar > .5 ? d : 1. - d); } o = vec4(m, 0., 0., 1.); }`,
  { uDepthArr: { value: null }, uLayer: { value: 0 } });

  function free() { for (const f of [...fbs, ...auxFbs]) gl.deleteFramebuffer(f); if (tex) gl.deleteTexture(tex); if (auxTex) gl.deleteTexture(auxTex); fbs = []; auxFbs = []; rts = []; auxRts = []; tex = auxTex = null; }
  const extRT = (s, fb) => { const rt = new THREE.WebGLRenderTarget(s, s, { depthBuffer: true }); renderer.setRenderTargetFramebuffer(rt, fb); return rt; };
  function allocate(s, n, lost = false) {
    if (!lost) free(); else { fbs = []; auxFbs = []; }
    size = s; count = n; const st = renderer.state;
    const make = (w, internal, fmt, type, attach) => {
      const t = gl.createTexture(); st.activeTexture(gl.TEXTURE0); st.bindTexture(gl.TEXTURE_2D_ARRAY, t); gl.texStorage3D(gl.TEXTURE_2D_ARRAY, 1, internal, w, w, Math.max(1, n));
      for (const k of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D_ARRAY, k, gl.CLAMP_TO_EDGE);
      for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D_ARRAY, k, gl.NEAREST);
      const list = []; for (let i = 0; i < n; i++) { const f = gl.createFramebuffer(); st.bindFramebuffer(gl.FRAMEBUFFER, f); gl.framebufferTextureLayer(gl.FRAMEBUFFER, attach, t, 0, i); if (attach === gl.DEPTH_ATTACHMENT) { gl.drawBuffers([gl.NONE]); gl.readBuffer(gl.NONE); } list.push(f); }
      st.bindFramebuffer(gl.FRAMEBUFFER, null); return [t, list];
    };
    [tex, fbs] = make(s, lean ? gl.DEPTH_COMPONENT16 : gl.DEPTH_COMPONENT32F, gl.DEPTH_COMPONENT, lean ? gl.UNSIGNED_SHORT : gl.FLOAT, gl.DEPTH_ATTACHMENT); compare(true);
    [auxTex, auxFbs] = make(s >> 2, aux32 ? gl.R32F : gl.R16F, gl.RED, aux32 ? gl.FLOAT : gl.HALF_FLOAT, gl.COLOR_ATTACHMENT0);
    rts = fbs.map(f => extRT(s, f)); auxRts = auxFbs.map(f => extRT(s >> 2, f));
    ext = new THREE.ExternalTexture(tex); auxExt = new THREE.ExternalTexture(auxTex); ext.isDataArrayTexture = auxExt.isDataArrayTexture = true;
    G.uShadowTex.value = ext; G.uShadowAux.value = auxExt; auxMat.uniforms.uDepthArr.value = ext;
    G.uShadowCount.value = n; for (const q of state) { q.valid = false; q.dirty = true; q.r = 0; } for (let i = 0; i < 4; i++) G.uShadowBox.value[i].z = 0;
  }
  function compare(on) { // toggle depth comparison on the shared texture (raw reads are needed once, right after a cascade was drawn)
    renderer.state.activeTexture(gl.TEXTURE0); renderer.state.bindTexture(gl.TEXTURE_2D_ARRAY, tex); const T = gl.TEXTURE_2D_ARRAY;
    gl.texParameteri(T, gl.TEXTURE_COMPARE_MODE, on ? gl.COMPARE_REF_TO_TEXTURE : gl.NONE); if (on) gl.texParameteri(T, gl.TEXTURE_COMPARE_FUNC, gfx.reversed ? gl.GEQUAL : gl.LEQUAL);
    gl.texParameteri(T, gl.TEXTURE_MIN_FILTER, on ? gl.LINEAR : gl.NEAREST); gl.texParameteri(T, gl.TEXTURE_MAG_FILTER, on ? gl.LINEAR : gl.NEAREST);
  }

  const stale = []; let clock = 0, drew = -1e9;
  const S = {
    get size() { return size; }, get count() { return count; }, zone, cams, state, enabled: true, /** cascades refreshed per frame while the sun or the scene keeps changing (invalid ones are always drawn) */ budget: 1, /** true while a refresh is still outstanding */ pending: false, /** redraws per cascade with sub-texel offsets while the view rests: the accumulated picture gets shadow edges without texel steps */ refine: 8,
    /** metres of light-axis range that must be covered (union of all casters); set by the pipeline on collect() */
    bounds: new THREE.Sphere(zone.center.clone(), 260),
    configure(s, n) { if (s !== size || n !== count || !tex) allocate(s, n); },
    restore() { allocate(size, count, true); },
    invalidate(sphere, now = false) { for (const q of state) if (!sphere || !q.valid || overlaps(q, sphere)) q.dirty = now ? 2 : q.dirty || 1; }, // now: phones do not wait with it until a fast movement is over
    /** choose the boxes for this view, return the list of cascades that must be redrawn (writes into `out`, no allocation); still = number of frames the view has been at rest */
    plan(view, sunDir, out, still = 0, pace = 0 /* phones: 1 the view moves, 2 fast */) {
      out.length = 0; if (!count || !S.enabled) return out; const now = performance.now(); let next = -1;
      const up = sunDir.y > -.02; // moonlight and sun both light the scene from above the horizon
      if (!up) { for (let i = 0; i < 4; i++) { G.uShadowBox.value[i].z = 0; state[i].valid = false; } G.uShadowCount.value = 0; return out; }
      G.uShadowCount.value = count; S.pending = false; stale.length = 0; let hurry = false;
      for (let i = 0; i < count; i++) {
        const q = state[i], last = i === count - 1, fixed = last || (direct && count > 2 && i === count - 2); let r;
        if (last) { r = zone.radius; _c.copy(zone.center); } else if (fixed) { r = HOUSE.radius; _c.copy(HOUSE.center); } else { // bounding sphere of a view-depth slice, with a guard band so small camera moves cost nothing
          const n0 = i ? view.ends[i - 1] : view.first, f0 = view.ends[i]; r = quant(Math.min(fitSlice(view, n0, f0, _c) * GUARD, zone.radius * .9), q.r);
          if (direct && count > 2 && r > HOUSE.radius * .75) { q.valid = false; G.uShadowBox.value[i].z = 0; continue; } // from afar the map of the house is finer
        }
        const moved = q.sun.distanceToSquared(sunDir) > 1e-8;
        // light basis of this cascade; reuse the old one while the sun is unchanged
        _z.copy(sunDir).normalize(); _x.set(0, 1, 0).cross(_z); if (_x.lengthSq() < 1e-4) _x.set(1, 0, 0); _x.normalize(); _y.copy(_z).cross(_x);
        q.nx = _c.dot(_x); q.ny = _c.dot(_y); q.nr = r; const drift = Math.max(Math.abs(q.nx - q.cx), Math.abs(q.ny - q.cy)) > r * .18 || r !== q.r; // the view has left the guard band
        if (direct) { // phones: a map that covers its place stays, wherever the view goes; what it does not cover is found in a coarser one. Near ones follow when the view rests, one per picture
          if (!q.valid && fixed) place(i, sunDir, out); else if (q.valid && (moved || (pace > 1 ? q.dirty > 1 : q.dirty))) { stale.push(i); hurry ||= moved || q.dirty > 1; } else if ((!q.valid || drift) && pace < 2) { if (next < 0 && !out.length) next = i; else S.pending = true; } continue; }
        if (!q.valid || (drift && !moved)) place(i, sunDir, out); else if (moved || q.dirty) stale.push(i);
      }
      if (next >= 0) { if (out.length) S.pending = true; else place(next, sunDir, out); }
      if (direct && stale.length && (out.length || (pace && now - drew < (hurry ? CALM : SLOW)))) { S.pending = true; stale.length = 0; } if (direct && (stale.length || out.length)) drew = now;
      if (stale.length) { stale.sort((a, b) => state[a].age - state[b].age || a - b); const n = gfx.ctx.deterministic ? 4 : S.budget; for (let k = 0; k < stale.length; k++) if (k < n) place(stale[k], sunDir, out); else S.pending = true; }
      const dense = S.refine * count, s = still - 3, late = dense + (s - dense) / 4; // one per frame, then one every fourth until the average of the picture is full: the last offset alone would bring half of the steps back
      if (!out.length && s >= 0 && (s < dense || (still < 130 && Number.isInteger(late)))) { const j = s < dense ? s : late, i = j % count, k = 1 + Math.floor(j / count); place(i, sunDir, out, halton(k, 2) - .5, halton(k, 3) - .5); }
      return out;
    },
    /** draw cascade i: `draw(camera, planes, texel)` issues the casters */
    render(i, draw) {
      renderer.setRenderTarget(rts[i]); renderer.clear(false, true, false); draw(cams[i], state[i].planes, G.uShadowTexel.value.getComponent(i));
      compare(false); auxMat.uniforms.uLayer.value = i; auxMat.uniformsNeedUpdate = true; gfx.draw(auxMat, auxRts[i]); compare(true);
      state[i].dirty = false; state[i].valid = true; G.uShadowBox.value[i].z = 1;
    },
    dispose: free,
  };
  const halton = (i, b) => { let f = 1, r = 0; while (i > 0) { f /= b; r += f * (i % b); i = Math.floor(i / b); } return r; };
  function place(i, sunDir, out, jx = 0, jy = 0) { // snap to whole texels so edges do not crawl when the box moves
    const q = state[i], r = q.nr, texel = 2 * r / size, step = texel * Math.max(1, Math.round(size / 16)); q.cx = Math.round(q.nx / step) * step; q.cy = Math.round(q.ny / step) * step; q.r = r; q.jx = jx * texel; q.jy = jy * texel; q.sun.copy(sunDir); q.age = ++clock; setup(i, texel); out.push(i);
  }
  function quant(r, old) { const s = 9 * Math.pow(2, Math.ceil(Math.log2(r / 9) * 4 - .1) / 4); return old && r <= old * 1.02 && r > old * .7 ? old : s; } // quarter octaves with hysteresis
  function setup(i, texel) {
    const q = state[i], c = cams[i], b = S.bounds, zc = b.center.dot(_z), near = zc + b.radius, far = zc - b.radius, range = near - far;
    c.left = -q.r; c.right = q.r; c.top = q.r; c.bottom = -q.r; c.near = 0; c.far = range; c._reversedDepth = gfx.reversed; c.updateProjectionMatrix();
    _v.set(0, 0, 0).addScaledVector(_x, q.cx + q.jx).addScaledVector(_y, q.cy + q.jy).addScaledVector(_z, near);
    c.matrixWorld.makeBasis(_x, _y, _z).setPosition(_v); c.matrixWorldInverse.copy(c.matrixWorld).invert();
    _m.copy(c.projectionMatrix).multiply(c.matrixWorldInverse); const M = G.uShadowMat.value[i];
    // ndc -> uv, and ndc.z -> stored depth
    M.set(.5, 0, 0, .5, 0, .5, 0, .5, 0, 0, gfx.reversed ? 1 : .5, gfx.reversed ? 0 : .5, 0, 0, 0, 1).multiply(_m);
    G.uShadowTexel.value.setComponent(i, texel); const box = G.uShadowBox.value[i]; box.x = q.r; box.y = range;
    q.planes[0].set(_x.x, _x.y, _x.z, -q.cx + q.r); q.planes[1].set(-_x.x, -_x.y, -_x.z, q.cx + q.r); q.planes[2].set(_y.x, _y.y, _y.z, -q.cy + q.r); q.planes[3].set(-_y.x, -_y.y, -_y.z, q.cy + q.r);
  }
  const overlaps = (q, s) => { for (const p of q.planes) if (p.x * s.center.x + p.y * s.center.y + p.z * s.center.z + p.w < -s.radius) return false; return true; };
  return S;
}
