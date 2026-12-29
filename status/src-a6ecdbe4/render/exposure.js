// Auto exposure + depth probe. The GPU reduces the frame to a 64x36 grid of (log2 luminance, log2 nearest depth) packed into RGBA8; the CPU gets it
// through a pixel-pack buffer two or three frames later without stalling (synchronously after a cut and in ?frames mode, so shots are reproducible).
// Metering: centre-weighted histogram, the darkest and brightest tails are ignored, dark scenes keep some of their darkness (key curve). In the open the hour
// limits the exposure after sunset (settings.hour); in a room the room is metered and the view through the window may lie a good stop over.
// The depth half of the grid drives the shadow cascades and the autofocus of photo mode.
import * as THREE from 'three';
import { G } from './globals.js';
import { COMMON } from './glsl/common.glsl.js';
import { lite } from '../core/quality.js';

const W = 64, H = 36, N = W * H, BINS = 96, L0 = -16, L1 = 16; // log2 knits covered by the packing
const GRID = /* glsl */`${COMMON} uniform sampler2D uSrc; in vec2 vUv; layout(location=0) out vec4 o;
vec2 pack16(float x) { x = floor(saturate(x) * 65535. + .5); float h = floor(x / 256.); return vec2(h, x - h * 256.) / 255.; }
void main() {
  float s = 0., zn = 1e6; vec2 cell = 1. / vec2(${W}., ${H}.);
  for (int i = 0; i < 16; i++) { vec2 q = vUv + (vec2(i & 3, i >> 2) - 1.5) * .25 * cell; vec3 c = textureLod(uSrc, q, 0.).rgb; float l = luma(c); s += log2(clamp(l < 1e9 ? l : 0., 1.6e-5, 6e4)); float d = textureLod(uSceneDepth, q, 0.).r; zn = min(zn, isSkyDepth(d) ? 6e4 : linearDepth(d)); }
  o = vec4(pack16((s / 16. - (${L0}.)) / ${L1 - L0}.), pack16(log2(max(zn, .02) * 32.) / 21.));
}`;

/** Is a point in the room (true) or part of the view outside, seen from the floor the camera stands on? uHull: that floor as half planes, its outline a little wider; uNotch: two pockets of it that are open air (balconies, inner corner of the wing), three half planes each, w = distance of the eye from the plane: what is seen through one of them is outside. uPull: gain that holds the view through the windows
 *  back while the camera is in a room, else 1. In afterPrepass it is the gain in the last resolved picture, from afterOpaque on that of this frame: rays that reuse the last picture divide by it where !here(point),
 *  passes that add light to something outside multiply by it */
export const BEYOND = /* glsl */`uniform vec3 uHull[8]; uniform vec4 uNotch[6], uPane; uniform float uPull;
bool pocket(int k, vec2 p) { float t0 = 0., t1 = 1.; for (int i = k; i < k + 3; i++) { vec4 v = uNotch[i]; float b = dot(v.xy, p) - v.z; if (v.w <= 0. && b <= 0.) return false; if (v.w < 0.) t0 = max(t0, v.w / (v.w - b)); else if (b < 0.) t1 = min(t1, v.w / (v.w - b)); } return t0 < t1; }
bool here(vec3 w) { for (int i = 0; i < 8; i++) if (dot(uHull[i].xy, w.xz) > uHull[i].z) return false; return !pocket(0, w.xz) && !pocket(3, w.xz); }`;
G.uHull ??= { value: Array.from({ length: 8 }, () => new THREE.Vector3(0, 0, 1e9)) }; G.uNotch ??= { value: Array.from({ length: 6 }, () => new THREE.Vector4(0, 0, 1, -1)) }; G.uPull ??= { value: 1 };
/** phones: rgb what lies behind a pane is multiplied by (its tint, seen from a room also uPull), w 1: the eye is in the open and the rooms lie behind the panes, 0: it is in a room and the world outside does */ G.uPane ??= { value: new THREE.Vector4(1, 1, 1, 1) };
/** phones that draw straight into the canvas: there uPane.rgb takes all the light that such a pane keeps, before it becomes a colour of the screen, and the pane itself leaves that out. x 1 / its transmittance, y its kind (glass_optics.glsl.js) */ G.uPaneOf ??= { value: new THREE.Vector2(1, 0) };
/** for shaders of things that are never in a room (far view, sky): on phones they do that themselves, on computers a pass over the picture does (their output is called o) */
export const held = text => (lite ? `${text.replace(/void main\(\)/, 'uniform vec4 uPane; void heldMain()')}\nvoid main() { heldMain(); if (uPane.w < .5) o.rgb *= uPane.rgb; }` : text);
/** 1 where the depth buffer holds the view outside */
const VIEW = /* glsl */`${BEYOND} float beyond(vec2 uv) { float d = textureLod(uSceneDepth, uv, 0.).r; return isSkyDepth(d) || !here(worldFromDepth(uv, d)) ? 1. : 0.; }`;

export function createExposure(gfx) {
  const { gl, renderer, ctx } = gfx, grid = gfx.target(W, H, { type: THREE.UnsignedByteType, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, name: 'probe' });
  const mat = gfx.material('probe', GRID, { uSrc: { value: null } }), px = new Uint8Array(N * 4), hist = new Float32Array(BINS), weight = new Float32Array(N), depth = new Float32Array(N).fill(50), zHist = new Uint16Array(168);
  for (let i = 0; i < N; i++) { const x = ((i % W) + .5) / W - .5, y = (Math.floor(i / W) + .5) / H - .5; weight[i] = .25 + Math.exp(-5 * (x * x + y * y * 1.4)); }
  const ring = Array.from({ length: 3 }, () => ({ buf: null, sync: null })); let head = 0, ev = null, seen = 0, rush = 0, lift = 0, /** exposure of a room that lamps in the picture may not push below, and 0 .. 1 = the light at the camera is known and bright enough to say so */ least = 0, sure = 0;
  const self = {
    /** metering + adaptation, all in stops */ settings: { lowCut: .22, highCut: .06, brighten: 1.5, darken: 4, min: -9.5, max: 7, white: 1.3, edge: 1.15,
      /** exposure of the hour in the open: [daylight in lux, stops, stops that a picture in the shade may be opened further]. From sunset on nothing is left to the picture, so dusk stays dusk and looks the same from every side of the building.
       *  Last: what the measured exposure adds to it on average, for plain() */
      hour: [[.3, 5.2, 0, -.5], [3.4, 5, 0, -.4], [64, 4.35, 0, 0], [206, 3.1, 0, 0], [342, 2.5, 0, 0], [1000, 1.15, 0, 0], [3000, -.2, .2, .2], [9000, -1.3, 1, .4], [35000, -2.9, 1.7, .1], [95000, -3.3, 1.7, -.25]],
      /** in the open under the sun: the exposure moves this share of the way from what the picture asks for to what the light asks for (that of the hour plus `trim`, stops at 35 and at 95 kilolux). A dark road or a white wall that fills the picture must not change the brightness of everything else; places in the shade are left to the picture */ sun: { share: .65, trim: [0, -.3] },
      /** in a room: weight of the view outside, stops that it may lie above the exposure of the hour, stops that local exposure may hold it back at most, where white walls are put and what the middle of the picture (median) may reach at most, each [by daylight, by lamp light]: a room full of light wood and brick must not be exposed like a white wall */ outside: .1, over: 1.5, pull: 3, /** and stops that the exposure may rise further where no window is in the picture: corridors, stairs, the space under a desk */ closed: 3, wall: [.5, .54], middle: [.26, .24],
      /** lamps in a room may burn out: a picture full of them stays at most this many stops below the exposure for a white wall at the camera */ burn: 1, /** lobby and halls are shown so many stops deeper than a room to work in */ hall: -.2,
      /** plain(): stops for a room with one kilolux at the camera, [by daylight, by lamp light], and stops less for every doubling of it: most of a room lies further from the window than somebody who looks out of it. The same for lobby and halls. Fitted to
       *  what the measured exposure found in the lobby and in four offices, from noon to night; most of them lie within .8 of it */ room: [2.7, 2], fall: .68, halls: [.7, 1.18] },
    grid, depth, W, H, mean: 0, /** log2 luminance of the light surfaces of the picture, 80th percentile: in a room the white walls; and of half of the picture */ light: 0, middle: 0, get ev() { return ev; }, get frames() { return seen; },
    /** exposure that the view through a window should have, seen from a room (stops); share of the picture that it takes, 1 in the open */ view: 0, window: 1,
    /** visible depth statistics in metres: nearest (2nd percentile), focus = centre, far = farthest non-sky; hist = cells of the picture per eighth of an octave, from 1/32 m on */
    range: { near: 1, far: 100, centre: 10, valid: false, hist: zHist },
    /** exposed mean as a function of the mean log2 luminance (knits): .32, in the high sun .27, so that white walls keep their joints and the shade stays deep, the blue hour a little darker, below that night stays night */
    key(L) { const d = Math.min(1, Math.max(0, (L + 1) / 1.5)); return .32 * Math.pow(2, self.night(L) - .245 * (ctx.pipeline?.grade?.high ?? 0) * d * d * (3 - 2 * d)); }, /** stops that a dark scene stays below that */ night(L) { return Math.max(-3, Math.min(0, (L + 5.5) * .75)); },
    /** log2 luminance of the brightest things that matter: 95th percentile, held near `white`, and 98.5th, held near `edge` in the open (white profiles in the sun keep their shape) */ high: 0, peak: 0,
    resize() {}, /** the light itself was changed by the user: adapt fast for a moment */ hurry() { rush = 1; },
    /** pulled: gain that the view through the windows already has in this picture; it is metered as it was */
    render(src, dt, first, pulled = 1) {
      const fresh = first || ctx.deterministic || ev === null, sync = fresh && !ctx.wg; if (lite && !sync) { age++; if (fresh && ctx.wg) { snap = true; if (asked < 0) age = 99; } // WebGPU never waits: the table of the hour until the first answer arrives, then its value at once
        if (asked < 0 && age >= (rush > 0 ? 5 : self.calm ? 45 : 15)) { look(src, pulled); s0.buf ??= gl.createBuffer(); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, s0.buf); gl.bufferData(gl.PIXEL_PACK_BUFFER, px.byteLength, gl.STREAM_READ); gl.readPixels(0, 0, W, H, gl.RGBA, gl.UNSIGNED_BYTE, 0); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null); asked = 0; } adapt(dt, false); return; }
      look(src, pulled); asked = -1; age = 0;
      if (sync) { gl.readPixels(0, 0, W, H, gl.RGBA, gl.UNSIGNED_BYTE, px); drop(); digest(); adapt(dt, true); }
      else {
        const s = ring[head]; if (!s.sync) { s.buf ??= gl.createBuffer(); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, s.buf); gl.bufferData(gl.PIXEL_PACK_BUFFER, px.byteLength, gl.STREAM_READ); /* orphan: keeps Chrome's read-back shadow copy valid */ gl.readPixels(0, 0, W, H, gl.RGBA, gl.UNSIGNED_BYTE, 0); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null); s.sync = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0); head = (head + 1) % 3; }
        for (let k = 0; k < 3; k++) { const q = ring[(head + k) % 3]; if (!q.sync) continue; const st = gl.clientWaitSync(q.sync, 0, 0); if (st === gl.TIMEOUT_EXPIRED) break; gl.deleteSync(q.sync); q.sync = null; if (st !== gl.WAIT_FAILED) { gl.bindBuffer(gl.PIXEL_PACK_BUFFER, q.buf); gl.getBufferSubData(gl.PIXEL_PACK_BUFFER, 0, px); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null); digest(); } }
        adapt(dt, false);
      }
    },
    /** phones, at the very beginning of a frame: fetches the light that was measured four frames ago. There, every question to the graphics card makes the page wait for the graphics process until that has done everything asked for before; so
     *  the light is measured a few times a second, and asked for when it has long been ready and nothing else is under way */
    fetch() { if (asked < 0 || (ctx.wg ? !gl.arrived(s0.buf) : ++asked < 4)) return; asked = -1; age = 0; gl.bindBuffer(gl.PIXEL_PACK_BUFFER, s0.buf); gl.getBufferSubData(gl.PIXEL_PACK_BUFFER, 0, px); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null); digest(); if (snap) { snap = false; adapt(0, true); } }, /** the view rests: look less often */ calm: false,
    /** Phones that draw straight into the canvas (direct.js) have no picture to measure. There the exposure is that of the hour in the open. In a room it follows from the light at the camera, and the more of the picture the windows take, the more from the hour again */
    plain(dt, first) {
      const S = self.settings, n = indoors(), g = ctx.pipeline?.grade, w = g?.white, high = g?.high ?? 0, bias = +ctx.store?.get('ev') || 0, [e, , more] = hour(Math.max(daylight(), .3)), open = e + more + .4 * (w?.shade ?? 0) * high; let target = open; self.view = e + S.over + bias;
      if (n > 0) {
        const { d, a, day, wall } = atCamera(), x = Math.log2(Math.max(d + a, 1e-6)), office = S.room[1] + (S.room[0] - S.room[1]) * day - S.fall * x, seen = w.panes, room = ahead(wall) ?? office + (S.halls[0] - S.halls[1] * x - office) * w.common;
        const e0 = Math.min(room, e + S.over + S.pull + S.closed * (1 - smooth(seen / .08))), out = e + .9 * S.over; target += (e0 + (out < e0 ? out - e0 : .45 * Math.max(0, e - e0)) * smooth((seen - .55) / .35) - open) * n; // a picture full of the bright world outside is exposed for that, at dusk half of the way
      }
      follow(fixed ? +fixed : Math.min(S.max, Math.max(S.min, target)) + bias, dt, first || ev === null || ctx.deterministic);
    },
    lost() { asked = -1; for (const s of ring) s.buf = s.sync = null; grid.dispose(); ev = null; },
  };
  const fixed = ctx.params?.get('exposure'), s0 = ring[0], eye = new Float64Array(16), lens = new Float64Array(16); let asked = -1, age = 0, snap = false; // ?exposure=<EV>; asked: frames since the light was asked for, -1 = nothing is under way
  /** draws the grid, and remembers from where */
  function look(src, pulled) { lift = -Math.log2(pulled) * BINS / (L1 - L0); mat.uniforms.uSrc.value = src.texture; mat.uniformsNeedUpdate = true; gfx.draw(mat, grid); const c = ctx.camera; if (c) { eye.set(c.matrixWorld.elements); lens.set(c.projectionMatrix.elements); } }
  const drop = () => { for (const s of ring) if (s.sync) { gl.deleteSync(s.sync); s.sync = null; } };
  function zPercentile(n) { let a = 0; for (let b = 0; b < 168; b++) { a += zHist[b]; if (a > n) return Math.pow(2, b / 8) / 32; } return 1e4; }
  function digest() {
    hist.fill(0); zHist.fill(0); let out = 0, all = 0, sum = 0, nz = 0, zf = 0; seen++; const S = self.settings, room = indoors(), white = ctx.pipeline?.grade?.white, away = 1 + (S.outside - 1) * room, V = room > 0 && ctx.camera ? (lite ? eye : ctx.camera.matrixWorld.elements) : null, Q = V && (lite ? lens : ctx.camera.projectionMatrix.elements);
    for (let i = 0; i < N; i++) {
      let l = (px[i * 4] * 256 + px[i * 4 + 1]) / 65535 * BINS; const e = (px[i * 4 + 2] * 256 + px[i * 4 + 3]) / 65535 * 21, z = Math.pow(2, e) / 32; let w = weight[i]; all += w; if (V) { const X = (((i % W) + .5) / W * 2 - 1 + Q[8]) / Q[0], Y = ((Math.floor(i / W) + .5) / H * 2 - 1 + Q[9]) / Q[5]; if (white.beyond(V[12] + z * (X * V[0] + Y * V[4] - V[8]), V[14] + z * (X * V[2] + Y * V[6] - V[10]))) { out += w; w *= away; l += lift; } } hist[Math.min(BINS - 1, l | 0)] += w; sum += w; depth[i] = z; if (z < 4e4) { nz++; zHist[Math.min(167, e * 8 | 0)]++; if (z > zf) zf = z; } // 1/8 stop bins
    }
    self.window = V ? out / all : 1; const lo = sum * S.lowCut, hi = sum * (1 - S.highCut), top = sum * .95, tip = sum * .985, lit = sum * .8, half = sum * .5; let acc = 0, m = 0, mw = 0;
    for (let b = 0; b < BINS; b++) { const a0 = acc, a1 = acc + hist[b], w = Math.max(0, Math.min(a1, hi) - Math.max(a0, lo)); acc = a1; if (a0 < half && a1 >= half) self.middle = L0 + (b + (half - a0) / Math.max(hist[b], 1e-9)) * (L1 - L0) / BINS; if (a0 < lit && a1 >= lit) self.light = L0 + (b + (lit - a0) / Math.max(hist[b], 1e-9)) * (L1 - L0) / BINS; if (a0 < top && a1 >= top) self.high = L0 + (b + .5) * (L1 - L0) / BINS; if (a0 < tip && a1 >= tip) self.peak = L0 + (b + .5) * (L1 - L0) / BINS; m += w * (L0 + (b + .5) * (L1 - L0) / BINS); mw += w; }
    self.mean = mw > 0 ? m / mw : 0; const R = self.range; R.valid = nz > 0; if (nz) { R.near = zPercentile(nz * .015); R.p90 = zPercentile(nz * .9); R.far = zf; const c = (H >> 1) * W + (W >> 1); R.centre = Math.min(depth[c], depth[c - 1], depth[c - W], depth[c - W - 1], 1e4); }
  }
  const smooth = x => { x = Math.min(1, Math.max(0, x)); return x * x * (3 - 2 * x); };
  const indoors = () => ctx.pipeline?.grade?.white?.inside ?? 0; // 0 in the open … 1 in a room (grade.balance runs before this)
  /** row of settings.hour for the daylight `lux`, without the lux */
  function hour(lux) { const D = self.settings.hour; let i = 1; while (i < D.length - 1 && lux > D[i][0]) i++; const a = D[i - 1], b = D[i], t = Math.min(1, Math.max(0, Math.log(lux / a[0]) / Math.log(b[0] / a[0]))); return [1, 2, 3].map(k => a[k] + (b[k] - a[k]) * t); }
  /** daylight on open ground, lux. sky.js gives that of the clear sky, on which the rows of settings.hour for the evening are built; under a high sun clouds count too */
  function daylight() {
    const lux = ctx.sun?.lux ?? 0, high = ctx.pipeline?.grade?.high ?? 0, S = G.uSkySH.value, E = G.uSunE.value; if (!(lux > 0 && high > 0)) return lux;
    const at = c => S[0][c] + S[1][c] - S[6][c] - S[8][c] + E[c] * Math.max(0, G.uSunDir.value.y); return lux * Math.pow(Math.min(1, Math.max(.02, 1000 * (.2126 * at('x') + .7152 * at('y') + .0722 * at('z')) / lux)), high);
  }
  /** highest exposure for this hour and place */
  function ceiling() {
    const S = self.settings, lux = daylight(), n = indoors(); self.view = S.max; if (!(lux > 0)) return S.max; const [e, more] = hour(lux), open = e + more; self.view = e + S.over; const t = Math.min(1, self.window / .08); return open + (Math.min(S.max, e + S.over + S.pull + S.closed * (1 - t * t * (3 - 2 * t))) - open) * n;
  }
  /** the light at the camera (white.js): d of the day, a of lamps, day: 0 lamps .. 1 daylight, here: log2 luminance of a white wall in it; wall, middle: what settings.wall and .middle say for this mixture. .27 = reflectance of a white wall / pi */
  function atCamera() {
    const S = self.settings, L = ctx.pipeline?.grade?.white?.light, lum = c => .2126 * c[0] + .7152 * c[1] + .0722 * c[2], d = L ? lum(L.day) : 1, a = L ? lum(L.lamp) : 0, day = smooth((d / Math.max(d + a, 1e-9) - .25) / .5), by = v => v[1] + (v[0] - v[1]) * day;
    return { L, d, a, day, wall: by(S.wall), middle: by(S.middle), here: Math.log2(Math.max((d + a) * .27, 1e-6)) };
  }
  /** exposure of a room in stops: its light surfaces (80th percentile) where white walls belong, by the share of daylight in the light at the camera (white.js), but the middle of the picture not above
   *  `middle`, unless the light at the camera tells that the middle really is white, as in an empty white room. The lower one counts, with a soft change-over. What is two to four stops brighter than a
   *  white wall can be in the light at the camera is a lamp: it burns out, as in every photograph, and the room around it keeps its exposure */
  function roomEv() {
    const S = self.settings, { L, d, a, wall, middle, here } = atCamera(), w = Math.log2(wall) - self.light, white = Math.log2(wall) - here, m = Math.max(Math.log2(middle) - self.middle, white), k = Math.max(0, .5 - Math.abs(w - m)), e = Math.min(w, m) - k * k * .5;
    least = white - S.burn; sure = L ? smooth((d + a - .01) / .03) : 0; return e + S.hall * (ctx.pipeline?.grade?.white?.common ?? 0) + Math.min(4.5, Math.max(0, least - e)) * smooth((self.light - here - 2) / 2) * sure; // in the dark (below 10 lux) nobody can tell a lamp from a wall
  }
  /** stops from the exposure `e` that the picture asks for towards the one that is right for things in the sun, see settings.sun */
  function sunny(e) {
    const S = self.settings.sun, g = ctx.pipeline?.grade, k = S.share * (g?.high ?? 0) * (1 - (g?.white?.shade ?? 0)) * Math.min(1, G.uSunE.value.y / 60), lux = daylight(); if (!(k > 0 && lux > 0)) return 0;
    const d = hour(lux)[0] + S.trim[0] + (S.trim[1] - S.trim[0]) * Math.min(1, Math.max(0, Math.log(lux / 35e3) / Math.log(95 / 35))) - e, t = Math.min(1, Math.max(0, Math.abs(d) - .7)); return d * k * (1 - t * t * (3 - 2 * t));
  }
  /** plain(): exposure at which a white wall in the light that really falls on what stands in view, four probes from the camera on, comes out as settings.wall says; null without probes. (Only by the light at the camera,
   *  a room with wide windows was shown a stop and a half brighter than on computers: until release 44 floors and desks of the offices burnt out on phones) */
  const STEPS = [0, 1.5, 3, 5];
  function ahead(wall) {
    const w = ctx.pipeline.grade.white, c = ctx.camera?.matrixWorld.elements, at = ctx.materials?.lightAt; if (!c || !at || !(w.level >= 0)) return null; const l = Math.max(Math.hypot(c[8], c[10]), .3); let s = 0, n = 0;
    for (const m of STEPS) { const x = c[12] - c[8] / l * m, y = c[10] / l * m - c[14]; if (m && w.level > (ctx.house?.at.last ?? 99) && !ctx.materials.light.inside(w.level, x, y)) break; /* a room on the roof: behind its wall is the terrace */ const q = at(w.level, x, y), E = q ? q[0] + q[1] * w.dim : 0; if (E > 1e-6) { s += Math.log2(E); n++; } } return n ? Math.log2(wall / .27) - s / n + self.settings.hall * w.common : null;
  }
  function adapt(dt, snap) {
    const S = self.settings, n = indoors(), bias = +ctx.store?.get('ev') || 0, top = ceiling(), key = self.key(self.mean), dark = self.night(self.mean), free = Math.log2(key) - self.mean, open = free + sunny(free); let e0 = open;
    if (n > 0) e0 += (dark + roomEv() - open) * n;
    const over = (h, w) => Math.max(0, e0 + h - Math.log2(w)), hold = Math.max(.6 * over(self.high, S.white * (1 + n)), .7 * over(self.peak, S.edge) * (1 - n)), held = e0 - hold, target = fixed ? +fixed : Math.min(S.max, top, Math.max(S.min, held + Math.max(0, Math.min(e0, dark + least) - held) * sure * n)) + bias; self.view += bias;
    follow(target, dt, snap || ev === null);
  }
  function follow(target, dt, snap) {
    const S = self.settings; if (snap) ev = target; else ev += (target - ev) * (1 - Math.exp(-dt * (target < ev ? S.darken : S.brighten) * (1 + 5 * rush))); // eyes close faster than they open
    rush = Math.max(0, rush - dt * .8);
    G.uExposure.value = Math.pow(2, ev); self.target = target;
  }
  return self;
}

/** Stops that light of the exposed value 2^l is held back in a room. uBurn: x value from which on (log2), y stops per stop above it, z stops at most, w > 0 = on */
export const HOLD = /* glsl */`uniform vec4 uBurn; float hold(float l) { l -= uBurn.x; return -min(.5 * uBurn.y * (l + sqrt(l * l + .06)), uBurn.z); }`;

/**
 * Local exposure: what a photographer does with bracketing.
 * In the open the frame is toned at three exposures (shadows opened, as metered, highlights held back) and fused in a Laplacian pyramid, each region taking
 * most from the exposure that shows it best, without halos. The pyramid is a quarter of the picture; the grade gets a local linear model (gain in stops =
 * a * tone + b) that follows the edges of the full picture.
 * In a room the view through the windows gets the exposure of a picture taken outside (exposure.view), one gain for all of it, so it keeps its contrast, as if
 * the panes had a grey filter. The gain goes into the scene itself, behind the glass (pull): every sample is weighted before anything is averaged, so window
 * frames, leaves and blinds have clean edges against the sky, frosted glass blurs the view as it is shown, and what the panes mirror keeps the exposure of the
 * room. A picture from elsewhere (photo mode) is finished: there the mask is fitted to its edges by the same kind of linear model as in the open.
 * The room itself gets a soft shoulder in the grade. A region that lies above it, a white desk or a cushion in the sun, is held back as a whole (burn): it stays
 * the brightest thing in the room and still shows its fabric. A lamp is much brighter than that and burns out as before.
 */
export function createLocalExposure(gfx) {
  const { gl, renderer } = gfx, N = 5, FS = 'in vec2 vUv; layout(location=0) out', V4 = () => ({ value: new THREE.Vector4() }), range = V4(), burnt = V4();
  const mask = gfx.material('view-mask', `${COMMON} ${VIEW} ${FS} vec4 o; void main() { o = vec4(beyond((floor(gl_FragCoord.xy) + .5) / uResolution)); }`, {});
  const pull = gfx.material('view-gain', `${COMMON} uniform sampler2D uMask; uniform float uPull; ${FS} vec4 o; void main() { if (texelFetch(uMask, ivec2(gl_FragCoord.xy), 0).r < .5) discard; o = vec4(uPull); }`, { uMask: { value: null } }); Object.assign(pull, { blending: THREE.CustomBlending, blendSrc: THREE.ZeroFactor, blendDst: THREE.SrcColorFactor, blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.OneFactor });
  const base = gfx.material('local-tones', `${COMMON} uniform sampler2D uSrc; uniform vec4 uRange; uniform vec2 uPx; ${VIEW} ${FS} vec4 o; layout(location=1) out vec4 o2;
    void main() { vec3 d = vec3(0.), ev = exp2(vec3(uRange.x, 0., -uRange.y)); for (int i = 0; i < 4; i++) { vec3 c = textureLod(uSrc, vUv + (vec2(i & 1, i >> 1) * 2. - 1.) * uPx, 0.).rgb, t = min(luma(c), 3e4) * uExposure * ev; d += t / (t + .18); }
      d *= .25; vec3 q = d - .5, w = exp(-12.5 * q * q) + 1e-4; float m = 0.; if (uRange.z > 0.) for (int i = 0; i < 16; i++) m += beyond(vUv + (vec2(i & 3, i >> 2) - 1.5) * uPx); o = vec4(d, m / 16.); o2 = vec4(w / (w.x + w.y + w.z), 1.); }`, { uSrc: { value: null }, uRange: range, uPx: { value: new THREE.Vector2() } });
  const fuse = gfx.material('local-fuse', `${COMMON} uniform sampler2D uTone, uWeight, uAcc; uniform int uLevel; ${FS} float o; void main() { float l = float(uLevel); vec3 d = textureLod(uTone, vUv, l).rgb, w = textureLod(uWeight, vUv, l).rgb; o = uLevel == ${N} ? dot(d, w) : textureLod(uAcc, vUv, 0.).r + dot(d - textureLod(uTone, vUv, l + 1.).rgb, w); }`, { uTone: { value: null }, uWeight: { value: null }, uAcc: { value: null }, uLevel: { value: 0 } });
  const model = gfx.material('local-model', `${COMMON} ${HOLD} uniform sampler2D uTone, uAcc; uniform vec4 uRange; uniform float uRaise; ${FS} vec4 o;
    vec2 line(vec4 s) { float a = (s.w - s.x * s.y) / (s.z - s.x * s.x + 1e-3); return vec2(a, s.y - a * s.x); } // s: means of x, y, x x, x y
    void main() { ivec2 p = ivec2(gl_FragCoord.xy), m = textureSize(uTone, 0) - 1; vec4 s = vec4(0.), r = s; for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) { ivec2 q = clamp(p + ivec2(x, y), ivec2(0), m); vec4 c = texelFetch(uTone, q, 0); float k = float((2 - abs(x)) * (2 - abs(y))) / 16., t = clamp(c.g, 1e-4, .9999);
        if (uRange.z < 1.) { float f = clamp(texelFetch(uAcc, q, 0).r, .004, .996), g = log2(f / (1. - f) * (1. - t) / t); s += vec4(t, g, t * t, t * g) * k; }
        if (uRange.z > 0.) { float e = .18 * t / (1. - t), u = e / (e + 1.); r += vec4(u, c.a, u * u, u * c.a) * k; } else if (uBurn.w > 0.) { float g = hold(log2(.18 * t / (1. - t))); r.xz += vec2(g, g * g) * k; } }
      vec2 q = line(r); if (uRange.z <= 0.) { float v = max(r.z - r.x * r.x, 0.); q.x = (v - uRaise * .02) / (v + .02); q.y = r.x * (1. - q.x); } // mean of the region where it is flat (its texture raised by uRaise), the pixel's own value at an edge
      o = vec4(line(s), q); }`, { uTone: { value: null }, uAcc: { value: null }, uRange: range, uBurn: burnt, uRaise: { value: 0 } }); model.blendSrc = THREE.ConstantAlphaFactor; model.blendDst = THREE.OneMinusConstantAlphaFactor;
  let tones = null, acc = [], ab = null, turn = 0, share = 1 /* of the stops: see bloom.js */;
  const free = () => { self.result = null; tones?.dispose(); ab?.dispose(); for (const t of acc) t.dispose(); tones = ab = null; acc = []; };
  const mips = tex => { const t = renderer.properties.get(tex).__webglTexture; if (!t) return; renderer.state.activeTexture(gl.TEXTURE0); renderer.state.bindTexture(gl.TEXTURE_2D, t); gl.generateMipmap(gl.TEXTURE_2D); };
  const self = {
    /** in the open: how far shadows may be opened / highlights held back, in stops, under a high sun (the shade stays deep) and in the evening; fixed = the same for both, [0, 0] = off */ day: [.2, 1], dusk: [.7, 1], fixed: null, /** what holds in this frame */ range: [.7, 1],
    /** in a room: pivot (stops above or below white = 1) and slope of the shoulder, pivot and lift of the shadows. A gentle shoulder and no lift: light walls near 190 of 255, the darkest tenth near 65, lamps and sunny spots clearly above the walls, 3 to 3.5 stops in the picture (fitted to path traced rooms) */ room: [-.2, .55, -2.3, 0],
    /** in a room: exposed value from which a whole region is held back, stops per stop above it, stops at most, share by which its texture is raised */ burn: [1.1, .75, 1.8, 1], /** for the grade, see HOLD */ burnt: burnt.value,
    /** for the grade: x share of the room, y gain of the view outside in stops, 0 when the picture already has it */ state: new THREE.Vector4(), result: null,
    resize(w, h) {
      free(); const a = Math.max(64, Math.round(w / 256) * 64), b = Math.max(64, Math.round(h / 128) * 32); // divisible by 2^N: every mip is an exact half
      tones = gfx.target(a, b, { count: 2, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter, name: 'localTones' }); ab = gfx.target(a, b, { name: 'localModel' });
      for (let i = 0; i <= N; i++) acc.push(gfx.target(a >> i, b >> i, { format: THREE.RedFormat, name: 'localAcc' + i }));
    },
    lost: free,
    /** stops that the view through the windows is held back in this frame */
    stops(exposure) { return exposure.ev === null ? 0 : (gfx.ctx.pipeline?.grade?.white?.inside ?? 0) * Math.min(0, Math.max(-exposure.settings.pull - 1, exposure.view - exposure.ev)); },
    /** holds the view back in the scene (T.hdr) before the glass is drawn; T.view keeps the mask */
    pull(T) { mask.uniformsNeedUpdate = pull.uniformsNeedUpdate = true; gfx.draw(mask, T.view); pull.uniforms.uMask.value = T.view.texture; gfx.draw(pull, T.hdr); },
    /** still: frames the view has rested; the model is averaged over them, because depth and picture are sampled at other points every frame. pulled: the picture already has the gain */
    render(src, exposure, still, pulled) {
      const high = gfx.ctx.pipeline?.grade?.high ?? 0, R = self.range; for (let i = 0; i < 2; i++) R[i] = self.fixed ? self.fixed[i] : self.dusk[i] + (self.day[i] - self.dusk[i]) * high; const there = gfx.there(/^local-/); share = !there ? 0 : gfx.ctx.deterministic ? 1 : Math.min(1, share + .05); if (share < 1) for (let i = 0; i < 2; i++) R[i] *= share; const [s, h] = R; let n = gfx.ctx.pipeline?.grade?.white?.inside ?? 0; n = n < .001 ? 0 : n > .999 ? 1 : n; const [from, slope, most, raise] = self.burn, on = n > 0 && pulled && slope > 0 && tones; burnt.value.set(Math.log2(from), slope, most, on ? 1 : 0); model.uniforms.uRaise.value = raise / Math.max(slope, .01);
      const was = self.result, rest = lite && was && still > 0 ? (still > 40 ? 8 : 2) : lite && was ? 2 : 1; self.result = null; self.state.set(n, pulled || !n ? 0 : self.stops(exposure) / n, 0, 0); if (!there || !(s > 0 || h > 0) || !tones || (n === 1 && pulled && !on)) return;
      range.value.set(s, h, pulled ? 0 : n, 0); if (rest > 1 && ++turn % rest) { self.result = was; return; } // phones: every second frame, at rest every eighth
      base.uniforms.uSrc.value = src.texture; base.uniforms.uPx.value.set(.25 / tones.width, .25 / tones.height); base.uniformsNeedUpdate = true; gfx.draw(base, tones); const u = fuse.uniforms; u.uTone.value = model.uniforms.uTone.value = tones.textures[0]; u.uWeight.value = tones.textures[1];
      if (n < 1) { mips(tones.textures[0]); mips(tones.textures[1]); for (let i = N; i >= 0; i--) { u.uLevel.value = i; u.uAcc.value = acc[Math.min(N, i + 1)].texture; if (i === N) u.uAcc.value = ab.texture; fuse.uniformsNeedUpdate = true; gfx.draw(fuse, acc[i]); } }
      const k = Math.max(1 / (still + 1), n < 1 ? .25 : .04 /* in the open cars drive past: their brightness must not stay behind on the road */); model.blending = k < 1 ? THREE.CustomBlending : THREE.NoBlending; model.blendAlpha = k; model.uniforms.uAcc.value = acc[0].texture; model.uniformsNeedUpdate = true; gfx.draw(model, ab); self.result = ab.texture;
    },
  };
  return self;
}
