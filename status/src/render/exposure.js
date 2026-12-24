// Auto exposure + depth probe. The GPU reduces the frame to a 64x36 grid of (log2 luminance, log2 nearest depth) packed into RGBA8; the CPU gets it
// through a pixel-pack buffer two or three frames later without stalling (synchronously after a cut and in ?frames mode, so shots are reproducible).
// Metering: centre-weighted histogram, the darkest and brightest tails are ignored, dark scenes keep some of their darkness (key curve).
// The depth half of the grid drives the shadow cascades and the autofocus of photo mode.
import * as THREE from 'three';
import { G } from './globals.js';
import { COMMON } from './glsl/common.glsl.js';

const W = 64, H = 36, N = W * H, BINS = 96, L0 = -16, L1 = 16; // log2 knits covered by the packing
const GRID = /* glsl */`${COMMON} uniform sampler2D uSrc; uniform vec2 uSpread; in vec2 vUv; layout(location=0) out vec4 o;
vec2 pack16(float x) { x = floor(saturate(x) * 65535. + .5); float h = floor(x / 256.); return vec2(h, x - h * 256.) / 255.; }
void main() {
  float s = 0., zn = 1e6; vec2 cell = 1. / vec2(${W}., ${H}.);
  for (int i = 0; i < 16; i++) { vec2 q = vUv + (vec2(i & 3, i >> 2) - 1.5) * .25 * cell; vec3 c = textureLod(uSrc, q, 0.).rgb; float l = luma(c); s += log2(clamp(l < 1e9 ? l : 0., 1.6e-5, 6e4)); float d = textureLod(uSceneDepth, q, 0.).r; zn = min(zn, isSkyDepth(d) ? 6e4 : linearDepth(d)); }
  o = vec4(pack16((s / 16. - (${L0}.)) / ${L1 - L0}.), pack16(log2(max(zn, .02) * 32.) / 21.));
}`;

export function createExposure(gfx) {
  const { gl, renderer, ctx } = gfx, grid = gfx.target(W, H, { type: THREE.UnsignedByteType, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, name: 'probe' });
  const mat = gfx.material('probe', GRID, { uSrc: { value: null } }), px = new Uint8Array(N * 4), hist = new Float32Array(BINS), weight = new Float32Array(N), depth = new Float32Array(N).fill(50), sorted = new Float32Array(N);
  for (let i = 0; i < N; i++) { const x = ((i % W) + .5) / W - .5, y = (Math.floor(i / W) + .5) / H - .5; weight[i] = .25 + Math.exp(-5 * (x * x + y * y * 1.4)); }
  const ring = Array.from({ length: 3 }, () => ({ buf: null, sync: null })); let head = 0, ev = null, seen = 0;
  const self = {
    /** metering + adaptation, all in stops */ settings: { lowCut: .22, highCut: .06, brighten: 1.5, darken: 4, min: -9.5, max: 7 },
    grid, depth, W, H, mean: 0, get ev() { return ev; }, get frames() { return seen; },
    /** visible depth statistics in metres: nearest (2nd percentile), focus = centre, far = farthest non-sky */
    range: { near: 1, far: 100, centre: 10, valid: false },
    /** middle grey as a function of the mean log2 luminance (knits): daylight is exposed neutrally, dusk and night stay darker than day */
    key(L) { const t = L > 1 ? 0 : L > -4.5 ? (1 - L) * -.09 : -.495 - (-4.5 - L) * .34; return .19 * Math.pow(2, Math.max(-3, t)); },
    resize() {},
    render(src, dt, first) {
      mat.uniforms.uSrc.value = src.texture; mat.uniformsNeedUpdate = true; gfx.draw(mat, grid); const sync = first || ctx.deterministic || ev === null;
      if (sync) { gl.readPixels(0, 0, W, H, gl.RGBA, gl.UNSIGNED_BYTE, px); drop(); digest(); adapt(dt, true); }
      else {
        const s = ring[head]; if (!s.sync) { s.buf ??= gl.createBuffer(); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, s.buf); if (!s.size) { gl.bufferData(gl.PIXEL_PACK_BUFFER, px.byteLength, gl.STREAM_READ); s.size = 1; } gl.readPixels(0, 0, W, H, gl.RGBA, gl.UNSIGNED_BYTE, 0); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null); s.sync = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0); head = (head + 1) % 3; }
        for (let k = 0; k < 3; k++) { const q = ring[(head + k) % 3]; if (!q.sync) continue; const st = gl.clientWaitSync(q.sync, 0, 0); if (st === gl.TIMEOUT_EXPIRED) break; gl.deleteSync(q.sync); q.sync = null; if (st !== gl.WAIT_FAILED) { gl.bindBuffer(gl.PIXEL_PACK_BUFFER, q.buf); gl.getBufferSubData(gl.PIXEL_PACK_BUFFER, 0, px); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null); digest(); } }
        adapt(dt, false);
      }
    },
    restore() { for (const s of ring) { s.buf = s.sync = null; s.size = 0; } ev = null; },
  };
  const drop = () => { for (const s of ring) if (s.sync) { gl.deleteSync(s.sync); s.sync = null; } };
  function digest() {
    hist.fill(0); let sum = 0, nz = 0, zf = 0; seen++;
    for (let i = 0; i < N; i++) {
      const l = (px[i * 4] * 256 + px[i * 4 + 1]) / 65535 * BINS, b = Math.min(BINS - 1, l | 0), w = weight[i]; hist[b] += w; sum += w;
      const z = Math.pow(2, (px[i * 4 + 2] * 256 + px[i * 4 + 3]) / 65535 * 21) / 32; depth[i] = z; if (z < 4e4) { sorted[nz++] = z; if (z > zf) zf = z; }
    }
    const S = self.settings, lo = sum * S.lowCut, hi = sum * (1 - S.highCut); let acc = 0, m = 0, mw = 0;
    for (let b = 0; b < BINS; b++) { const a0 = acc, a1 = acc + hist[b], w = Math.max(0, Math.min(a1, hi) - Math.max(a0, lo)); acc = a1; m += w * (L0 + (b + .5) * (L1 - L0) / BINS); mw += w; }
    self.mean = mw > 0 ? m / mw : 0; const R = self.range; R.valid = nz > 0; if (nz) { const a = sorted.subarray(0, nz).sort(); R.near = a[Math.floor(nz * .015)]; R.far = zf; R.p90 = a[Math.floor(nz * .9)]; const c = (H >> 1) * W + (W >> 1); R.centre = Math.min(depth[c], depth[c - 1], depth[c - W], depth[c - W - 1], 1e4); }
  }
  function adapt(dt, snap) {
    const S = self.settings, bias = +ctx.store?.get('ev') || 0, fixed = ctx.params?.get('exposure'), target = fixed ? +fixed : Math.min(S.max, Math.max(S.min, Math.log2(self.key(self.mean)) - self.mean)) + bias;
    if (snap || ev === null) ev = target; else ev += (target - ev) * (1 - Math.exp(-dt * (target < ev ? S.darken : S.brighten))); // eyes close faster than they open
    G.uExposure.value = Math.pow(2, ev); self.target = target;
  }
  return self;
}
