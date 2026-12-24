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
  const mat = gfx.material('probe', GRID, { uSrc: { value: null } }), px = new Uint8Array(N * 4), hist = new Float32Array(BINS), weight = new Float32Array(N), depth = new Float32Array(N).fill(50), zHist = new Uint16Array(168);
  for (let i = 0; i < N; i++) { const x = ((i % W) + .5) / W - .5, y = (Math.floor(i / W) + .5) / H - .5; weight[i] = .25 + Math.exp(-5 * (x * x + y * y * 1.4)); }
  const ring = Array.from({ length: 3 }, () => ({ buf: null, sync: null })); let head = 0, ev = null, seen = 0, rush = 0;
  const self = {
    /** metering + adaptation, all in stops */ settings: { lowCut: .22, highCut: .06, brighten: 1.5, darken: 4, min: -9.5, max: 7, white: 1.3 },
    grid, depth, W, H, mean: 0, get ev() { return ev; }, get frames() { return seen; },
    /** visible depth statistics in metres: nearest (2nd percentile), focus = centre, far = farthest non-sky */
    range: { near: 1, far: 100, centre: 10, valid: false },
    /** exposed mean as a function of the mean log2 luminance (knits): white walls in the sun come out white, the blue hour a little darker, below that night stays night */
    key(L) { return .32 * Math.pow(2, Math.max(-3, Math.min(0, (L + 5.5) * .75))); },
    /** log2 luminance of the brightest things that matter (95th percentile); they are held near `white` */ high: 0,
    resize() {}, /** the light itself was changed by the user: adapt fast for a moment */ hurry() { rush = 1; },
    render(src, dt, first) {
      mat.uniforms.uSrc.value = src.texture; mat.uniformsNeedUpdate = true; gfx.draw(mat, grid); const sync = first || ctx.deterministic || ev === null;
      if (sync) { gl.readPixels(0, 0, W, H, gl.RGBA, gl.UNSIGNED_BYTE, px); drop(); digest(); adapt(dt, true); }
      else {
        const s = ring[head]; if (!s.sync) { s.buf ??= gl.createBuffer(); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, s.buf); gl.bufferData(gl.PIXEL_PACK_BUFFER, px.byteLength, gl.STREAM_READ); /* orphan: keeps Chrome's read-back shadow copy valid */ gl.readPixels(0, 0, W, H, gl.RGBA, gl.UNSIGNED_BYTE, 0); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null); s.sync = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0); head = (head + 1) % 3; }
        for (let k = 0; k < 3; k++) { const q = ring[(head + k) % 3]; if (!q.sync) continue; const st = gl.clientWaitSync(q.sync, 0, 0); if (st === gl.TIMEOUT_EXPIRED) break; gl.deleteSync(q.sync); q.sync = null; if (st !== gl.WAIT_FAILED) { gl.bindBuffer(gl.PIXEL_PACK_BUFFER, q.buf); gl.getBufferSubData(gl.PIXEL_PACK_BUFFER, 0, px); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null); digest(); } }
        adapt(dt, false);
      }
    },
    lost() { for (const s of ring) s.buf = s.sync = null; grid.dispose(); ev = null; },
  };
  const fixed = ctx.params?.get('exposure'); // ?exposure=<EV>
  const drop = () => { for (const s of ring) if (s.sync) { gl.deleteSync(s.sync); s.sync = null; } };
  function zPercentile(n) { let a = 0; for (let b = 0; b < 168; b++) { a += zHist[b]; if (a > n) return Math.pow(2, b / 8) / 32; } return 1e4; }
  function digest() {
    hist.fill(0); zHist.fill(0); let sum = 0, nz = 0, zf = 0; seen++;
    for (let i = 0; i < N; i++) {
      const l = (px[i * 4] * 256 + px[i * 4 + 1]) / 65535 * BINS, b = Math.min(BINS - 1, l | 0), w = weight[i]; hist[b] += w; sum += w;
      const e = (px[i * 4 + 2] * 256 + px[i * 4 + 3]) / 65535 * 21, z = Math.pow(2, e) / 32; depth[i] = z; if (z < 4e4) { nz++; zHist[Math.min(167, e * 8 | 0)]++; if (z > zf) zf = z; } // 1/8 stop bins
    }
    const S = self.settings, lo = sum * S.lowCut, hi = sum * (1 - S.highCut), top = sum * .95; let acc = 0, m = 0, mw = 0;
    for (let b = 0; b < BINS; b++) { const a0 = acc, a1 = acc + hist[b], w = Math.max(0, Math.min(a1, hi) - Math.max(a0, lo)); acc = a1; if (a0 < top && a1 >= top) self.high = L0 + (b + .5) * (L1 - L0) / BINS; m += w * (L0 + (b + .5) * (L1 - L0) / BINS); mw += w; }
    self.mean = mw > 0 ? m / mw : 0; const R = self.range; R.valid = nz > 0; if (nz) { R.near = zPercentile(nz * .015); R.p90 = zPercentile(nz * .9); R.far = zf; const c = (H >> 1) * W + (W >> 1); R.centre = Math.min(depth[c], depth[c - 1], depth[c - W], depth[c - W - 1], 1e4); }
  }
  function adapt(dt, snap) {
    const S = self.settings, bias = +ctx.store?.get('ev') || 0, e0 = Math.log2(self.key(self.mean)) - self.mean, target = fixed ? +fixed : Math.min(S.max, Math.max(S.min, e0 - .6 * Math.max(0, e0 + self.high - Math.log2(S.white)))) + bias;
    if (snap || ev === null) ev = target; else ev += (target - ev) * (1 - Math.exp(-dt * (target < ev ? S.darken : S.brighten) * (1 + 5 * rush))); // eyes close faster than they open
    rush = Math.max(0, rush - dt * .8);
    G.uExposure.value = Math.pow(2, ev); self.target = target;
  }
  return self;
}

/**
 * Local exposure: what a photographer does with bracketing. The frame is toned at three exposures (shadows opened, as metered, highlights held back) and
 * fused in a Laplacian pyramid, each region taking most from the exposure that shows it best, so a view through the window and the room around it both
 * keep their detail without halos. The pyramid is a quarter of the picture; the grade gets a local linear model (gain in stops = a * tone + b) that follows
 * the edges of the full picture.
 */
export function createLocalExposure(gfx) {
  const { gl, renderer } = gfx, N = 5, FS = 'in vec2 vUv; layout(location=0) out', V4 = () => ({ value: new THREE.Vector4() }), range = V4();
  const base = gfx.material('local-tones', `${COMMON} uniform sampler2D uSrc; uniform vec4 uRange; uniform vec2 uPx; ${FS} vec4 o; layout(location=1) out vec4 o2;
    void main() { vec3 d = vec3(0.), ev = exp2(vec3(uRange.x, 0., -uRange.y)); for (int i = 0; i < 4; i++) { vec3 c = textureLod(uSrc, vUv + (vec2(i & 1, i >> 1) * 2. - 1.) * uPx, 0.).rgb, t = min(luma(c), 3e4) * uExposure * ev; d += t / (t + .18); }
      d *= .25; vec3 q = d - .5, w = exp(-12.5 * q * q) + 1e-4; o = vec4(d, 1.); o2 = vec4(w / (w.x + w.y + w.z), 1.); }`, { uSrc: { value: null }, uRange: range, uPx: { value: new THREE.Vector2() } });
  const fuse = gfx.material('local-fuse', `${COMMON} uniform sampler2D uTone, uWeight, uAcc; uniform int uLevel; ${FS} float o; void main() { float l = float(uLevel); vec3 d = textureLod(uTone, vUv, l).rgb, w = textureLod(uWeight, vUv, l).rgb; o = uLevel == ${N} ? dot(d, w) : textureLod(uAcc, vUv, 0.).r + dot(d - textureLod(uTone, vUv, l + 1.).rgb, w); }`, { uTone: { value: null }, uWeight: { value: null }, uAcc: { value: null }, uLevel: { value: 0 } });
  const model = gfx.material('local-model', `${COMMON} uniform sampler2D uTone, uAcc; ${FS} vec2 o;
    void main() { ivec2 p = ivec2(gl_FragCoord.xy), m = textureSize(uAcc, 0) - 1; vec4 s = vec4(0.); for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) { ivec2 q = clamp(p + ivec2(x, y), ivec2(0), m); float t = clamp(texelFetch(uTone, q, 0).g, 1e-4, .9999), f = clamp(texelFetch(uAcc, q, 0).r, .004, .996), g = log2(f / (1. - f) * (1. - t) / t); s += vec4(t, g, t * t, t * g) * float((2 - abs(x)) * (2 - abs(y))); }
      s /= 16.; float a = (s.w - s.x * s.y) / (s.z - s.x * s.x + 1e-3); o = vec2(a, s.y - a * s.x); }`, { uTone: { value: null }, uAcc: { value: null } });
  let tones = null, acc = [], ab = null;
  const free = () => { tones?.dispose(); ab?.dispose(); for (const t of acc) t.dispose(); tones = ab = null; acc = []; };
  const mips = tex => { const t = renderer.properties.get(tex).__webglTexture; if (!t) return; renderer.state.activeTexture(gl.TEXTURE0); renderer.state.bindTexture(gl.TEXTURE_2D, t); gl.generateMipmap(gl.TEXTURE_2D); };
  const self = {
    /** how far shadows may be opened / highlights held back, in stops; [0, 0] = off */ range: [.7, 1], result: null,
    resize(w, h) {
      free(); const a = Math.max(64, Math.round(w / 256) * 64), b = Math.max(64, Math.round(h / 128) * 32); // divisible by 2^N: every mip is an exact half
      tones = gfx.target(a, b, { count: 2, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter, name: 'localTones' }); ab = gfx.target(a, b, { format: THREE.RGFormat, name: 'localModel' });
      for (let i = 0; i <= N; i++) acc.push(gfx.target(a >> i, b >> i, { format: THREE.RedFormat, name: 'localAcc' + i }));
    },
    lost: free,
    render(src) {
      const [s, h] = self.range; self.result = null; if (!(s > 0 || h > 0) || !tones) return;
      range.value.set(s, h, 0, 0); base.uniforms.uSrc.value = src.texture; base.uniforms.uPx.value.set(.25 / tones.width, .25 / tones.height); base.uniformsNeedUpdate = true; gfx.draw(base, tones); mips(tones.textures[0]); mips(tones.textures[1]);
      const u = fuse.uniforms; u.uTone.value = model.uniforms.uTone.value = tones.textures[0]; u.uWeight.value = tones.textures[1];
      for (let i = N; i >= 0; i--) { u.uLevel.value = i; u.uAcc.value = acc[Math.min(N, i + 1)].texture; if (i === N) u.uAcc.value = ab.texture; fuse.uniformsNeedUpdate = true; gfx.draw(fuse, acc[i]); }
      model.uniforms.uAcc.value = acc[0].texture; model.uniformsNeedUpdate = true; gfx.draw(model, ab); self.result = ab.texture;
    },
  };
  return self;
}
