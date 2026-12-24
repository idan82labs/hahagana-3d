// Lat-long image of the sky for path tracers – the same atmosphere (and, on request, the same clouds) as the browser.
// usage: node status/src/render/sky/export.mjs --time 19.35 [--weather none|clear|clouds|wet] [--w 2048] [--sun 1] --out sky.hdr|sky.bin
//   none (default)     clear sky computed by model.js in node, no browser needed
//   clear|clouds|wet   the real-time sky incl. clouds, read back from headless Chromium (software GL works, ~20 s: run it under tools/heavy)
// Layout: row 0 = zenith, u = atan2(z, x) / 2 pi + 0.5 in the three.js world (y up, x = B.x, z = -B.y); radiance in kilonits, linear sRGB primaries.
// .hdr = Radiance RGBE, .bin = little-endian float32 rgb. The sun disc is left out unless --sun 1; its direction and illuminance (kilolux, on a plane
// facing it, clouds included) are printed as JSON, together with the irradiance of the image on the ground for checking.
import fs from 'node:fs'; import path from 'node:path'; import http from 'node:http'; import { fileURLToPath } from 'node:url';
import { ATMO, skyRGB, sunIlluminance } from './model.js';
import { sun, dirWorld } from './solar.js';

const arg = (k, d) => { const i = process.argv.indexOf('--' + k); return i < 0 ? d : process.argv[i + 1]; };
const time = +arg('time', 19.35), weather = arg('weather', 'none'), W = +arg('w', 1024), H = W / 2, out = arg('out', null), disc = !!+arg('sun', 0), s = sun(time), dir = dirWorld(s.az, s.el), E0 = s.el > -.35 ? sunIlluminance(s.el) : [0, 0, 0];

function clearSky() {
  const px = new Float32Array(W * H * 3);
  for (let j = 0; j < H; j++) { const e = (.5 - (j + .5) / H) * Math.PI, c = Math.cos(e); for (let i = 0; i < W; i++) { const a = ((i + .5) / W - .5) * 2 * Math.PI; px.set(skyRGB([c * Math.cos(a), Math.sin(e), c * Math.sin(a)], dir).map(v => Math.max(0, v)), (j * W + i) * 3); } }
  return { px, E: E0 };
}
async function browserSky() {
  const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../../..'), { launch, watch } = await import(root + '/status/tools/browser.mjs'), mime = { js: 'text/javascript', mjs: 'text/javascript', json: 'application/json' };
  const page = `<!doctype html><script type="importmap">{"imports":{"three":"/vendor/three/build/three.module.js"}}</script><script type="module">
    import * as THREE from 'three'; import { create } from '/status/src/render/sky.js'; const v = { time: ${time}, weather: '${weather}', lights: 'auto' }, r = new THREE.WebGLRenderer(); r.setSize(8, 8);
    const sky = create({ renderer: r, store: { get: k => v[k], on() {} }, quality: { name: 'high' }, params: new URLSearchParams('skyres=${W >= 2048 ? 2048 : 1024}'), deterministic: true }); sky.update(0);
    const f = sky.readLatLong(${W}, ${H}), o = new Float32Array(${W * H * 3}); for (let i = 0, k = 0; i < f.length; i += 4) { o[k++] = f[i]; o[k++] = f[i + 1]; o[k++] = f[i + 2]; }
    window.OUT = { E: sky.state.E, part: (a, n) => { const b = new Uint8Array(o.buffer, a, Math.min(n, o.byteLength - a)); let s = ''; for (let i = 0; i < b.length; i += 32768) s += String.fromCharCode(...b.subarray(i, i + 32768)); return btoa(s); } };</script>`;
  const srv = http.createServer((q, r) => { const u = decodeURIComponent(q.url.split('?')[0]), f = path.join(root, u); if (u === '/') { r.writeHead(200, { 'Content-Type': 'text/html' }).end(page); return; } if (!f.startsWith(root) || !fs.existsSync(f)) { r.writeHead(404).end(); return; } r.writeHead(200, { 'Content-Type': mime[f.split('.').pop()] || 'application/octet-stream' }); fs.createReadStream(f).pipe(r); });
  await new Promise(ok => srv.listen(0, '127.0.0.1', ok)); const b = await launch();
  // wait for 'commit', not for 'load': the page's own script holds that event back until the sky is finished
  try { const p = await b.newPage(); watch(p); await p.goto(`http://127.0.0.1:${srv.address().port}/`, { waitUntil: 'commit' }); await p.waitForFunction(() => window.OUT, null, { timeout: 240000 }); const bytes = W * H * 12, raw = Buffer.alloc(bytes); for (let a = 0; a < bytes; a += 3e6) Buffer.from(await p.evaluate(a => window.OUT.part(a, 3e6), a), 'base64').copy(raw, a);
    const f = new Float32Array(raw.buffer, raw.byteOffset, W * H * 3), px = new Float32Array(f.length); for (let j = 0; j < H; j++) px.set(f.subarray(j * W * 3, (j + 1) * W * 3), (H - 1 - j) * W * 3); return { px, E: await p.evaluate(() => window.OUT.E) };
  } finally { await b.close(); srv.close(); }
}
/** Radiance RGBE with new-style scanlines (literal runs) */
export function hdr(px, w, h) {
  const head = Buffer.from(`#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y ${h} +X ${w}\n`), rows = [head], line = [0, 1, 2, 3].map(() => Buffer.alloc(w));
  for (let j = 0; j < h; j++) { for (let i = 0; i < w; i++) { const o = (j * w + i) * 3, m = Math.max(px[o], px[o + 1], px[o + 2]); if (m < 1e-32) { for (const l of line) l[i] = 0; continue; } const e = Math.ceil(Math.log2(m) + 1e-9), k = 256 / 2 ** e; for (let c = 0; c < 3; c++) line[c][i] = Math.min(255, Math.floor(px[o + c] * k)); line[3][i] = e + 128; }
    rows.push(Buffer.from([2, 2, w >> 8, w & 255])); for (const l of line) for (let i = 0; i < w; i += 128) { const n = Math.min(128, w - i); rows.push(Buffer.from([n]), l.subarray(i, i + n).length === w ? Buffer.from(l) : Buffer.from(l.subarray(i, i + n))); } }
  return Buffer.concat(rows);
}
if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const { px, E } = weather === 'none' ? clearSky() : await browserSky(), sum = [0, 0, 0];
  for (let j = 0; j < H / 2; j++) { const e = (.5 - (j + .5) / H) * Math.PI, w = Math.sin(e) * Math.cos(e) * (Math.PI / H) * (2 * Math.PI / W); for (let i = 0; i < W; i++) for (let c = 0; c < 3; c++) sum[c] += px[(j * W + i) * 3 + c] * w; }
  if (disc && s.el > -.3) for (let j = 0; j < H; j++) for (let i = 0; i < W; i++) { const e = (.5 - (j + .5) / H) * Math.PI, a = ((i + .5) / W - .5) * 2 * Math.PI, dx = Math.cos(e) * Math.cos(a) - dir[0], dy = Math.sin(e) - dir[1], dz = Math.cos(e) * Math.sin(a) - dir[2]; if (dx * dx + dy * dy + dz * dz < (1.6 * Math.PI / H) ** 2 / 4) { const w = Math.PI * (.8 * Math.PI / H) ** 2; for (let c = 0; c < 3; c++) px[(j * W + i) * 3 + c] += E[c] / w; } }
  if (out) fs.writeFileSync(out, out.endsWith('.bin') ? Buffer.from(px.buffer) : hdr(px, W, H));
  console.log(JSON.stringify({ time, weather, width: W, height: H, out, sun: { bearing: +s.az.toFixed(3), elevation: +s.el.toFixed(3), dir: dir.map(v => +v.toFixed(6)), illuminance: E.map(v => +v.toPrecision(5)), radius: ATMO.sunR }, skyIrradiance: sum.map(v => +v.toPrecision(5)) }));
}
