// Opens the app for interface work. By default the render and world modules are replaced by empty stand-ins, so that a page is ready in about a
// second on a machine without a GPU; `real: true` loads everything. Data are the files on disk; `sample: true` puts an invented house of the same storeys in their place (fixture.js). `bg` is a picture (outside the repo) or 'day' | 'dusk' | 'night' gradient behind the panels.
import fs from 'node:fs';
import { serve } from '../../../tools/serve.mjs';
import { launch, watch } from '../../../tools/browser.mjs';
import { makeFixture } from './fixture.js';

export const SIZES = { desk: [1440, 900], full: [1920, 1080], hd: [1366, 768], laptop: [1280, 720], tablet: [1024, 768], small: [940, 700], port: [390, 844], land: [844, 390] };
const GRAD = {
  dusk: 'linear-gradient(#22406f 0%, #5d6f9d 34%, #d99a72 58%, #8a5f4d 66%, #2b2a2e 78%, #1b1c22 100%)', night: 'linear-gradient(#070b16 0%, #101a31 60%, #1b1c22 76%, #0c0d11 100%)',
  day: 'linear-gradient(#8fb9e6 0%, #cfe2f3 44%, #f6f3ea 60%, #d9d5c9 70%, #b9b4a6 100%)', white: '#fff',
};
/** back to the state of a fresh page */
export const RESET = () => {
  const c = window.__STATUS, u = c.ui.state; u.set({ start: false, end: null, tab: null, snap: 'half', sheet: null, hidden: false, big: false, viewIndex: 0, hoverLevel: null, hoverOffice: null, compare: {}, home: null, before: null, place: null, lift: null, shot: null, photo: 'idle', spp: 256, hint: false, traced: false, bench: null }); c.nav?.stopTour?.();
  c.store.set({ mode: 'orbit' }); c.store.set({ time: 19.35, level: null, office: null, layouts: {}, palettes: {}, cutaway: null, explode: 0, lights: 'auto', weather: 'clear', ev: 0, rays: 'auto' }); delete c.photo; c.rtfx = {}; c.ladder = { on: false }; delete document.getElementById('ui').dataset.idle; document.querySelector('.toasts').replaceChildren(); c.emit('hover', {}); document.activeElement?.blur?.();
};
/** a stand-in for the ray tracing module, and a usual graphics card */
export const TRACE = (stats = {}) => {
  const g = WebGL2RenderingContext.prototype, f = g.getParameter; if (!g.__card) { g.__card = true; g.getParameter = function (k) { return k === 37446 ? 'ANGLE (NVIDIA, NVIDIA GeForce RTX 3060 (0x00002504) Direct3D11 vs_5_0 ps_5_0, D3D11)' : f.call(this, k); }; }
  window.__STATUS.rtfx = { enabled: true, settings: { average: [48, 1024, 8] }, stats: { rate: 1, gatherRate: 1, step: 7, perPixel: 1, collected: 128, mraysPerSecond: 124.4, raysPerFrame: 2073600, ...stats } };
};
/** a stand-in for the automatic quality: these rungs, this many pictures a second */
export const LADDER = ({ n = 10, of = 14, group = 'high', rays = [4, 4], fps = 47 } = {}) => { window.__STATUS.ladder = { on: true, n, of, fps, rung: { group, rays }, waiting: false, hold() {} }; };
/** an invented result of the performance test: slow | fine | room | all */
export const BENCH = async kind => {
  const { verdict, choose } = await import(new URL('src/ui/benchmark.js', location.origin + location.pathname)), part = (id, fps, gpu, rayGpu, drawn, more = {}) => ({ id, frames: Math.round(fps * 5), seconds: 5, fps, low: fps * .82, worst: 1400 / fps, late: fps < 23 ? .984 : .003, long: .4, gpu, rayGpu, perPixel: 1.42, rays: 124e6, drawn, canvas: [1920, 1080], open: 0, rung: [10, 14, 'high'], passes: { shadows: gpu * .12, prepass: gpu * .1, gtao: gpu * .06, afterPrepass: rayGpu, opaque: gpu * .3, glass: gpu * .08, taa: gpu * .05 }, ...more }), rest = part('rest', 26.1, 36.2, 17.5, [1920, 1080], { perPixel: 6.8, rays: 372e6 });
  const slow = [part('outside', 30.2, 32.4, 9.4, [1824, 1026]), part('lobby', 17.8, 55.4, 21.1, [1824, 1026]), part('office', 26.9, 36.1, 11, [1824, 1026])], fine = slow.map((p, i) => ({ ...p, fps: [31, 27, 29][i], low: [28, 24, 27][i], late: [0, .007, 0][i], gpu: [31.1, 36.8, 33.4][i] })), room = fine.map(p => ({ ...p, fps: 60, low: 58, gpu: p.gpu / 3, drawn: [1920, 1080], rung: null })), facts = { kind: 'one', speed: 1, card: 'NVIDIA GeForce RTX 3060', browser: 'Google Chrome 143', screen: [1536, 864], ratio: 1.25, load: { first: 9.4, all: 14.8, start: { modules: 2.1, files: 6.1, shaders: 8.8, shown: 9.2, picture: 9.4 } }, quality: 'high', auto: kind === 'fine', rays: 'auto', hz: 60, goal: 24, canvas: [1920, 1080] };
  const sets = [['low', 60, 60, 60], ['medium', 60, 49.6, 56], ['high', 38.7, 25.8, 32.9], ['ultra', 21.2, 11.1, 17.3]].map(([quality, ...f]) => ({ quality, rows: ['outside', 'lobby', 'office'].map((id, i) => part(id, f[i], 900 / f[i], 4, [1920, 1080])), rest })), R = kind === 'all' ? { ...facts, kind, canvas: null, sets, ...choose(sets, 'medium', 24) } : (l => ({ ...facts, parts: [...l, rest], ...verdict({ rows: l, quality: 'high', goal: 24, auto: facts.auto }) }))({ slow, fine, room }[kind]);
  window.__STATUS.ui.bench.result = R; window.__STATUS.ui.act.sheet('bench');
};
/** draws bands of sky and street, so that a saved picture shows something */
const BANDS = `export const create = ctx => ({ render() { const g = ctx.renderer.getContext(), W = g.drawingBufferWidth, H = g.drawingBufferHeight; g.bindFramebuffer(g.FRAMEBUFFER, null); g.enable(g.SCISSOR_TEST); [[.13,.25,.44],[.25,.33,.56],[.46,.46,.62],[.74,.54,.5],[.85,.6,.45],[.42,.3,.26],[.17,.16,.18],[.11,.11,.13]].forEach((c, i) => { g.scissor(0, H - Math.round(H * (i + 1) / 8), W, Math.ceil(H / 8) + 1); g.clearColor(...c, 1); g.clear(g.COLOR_BUFFER_BIT); }); g.disable(g.SCISSOR_TEST); ctx.renderer.resetState(); } });`;
const STUB = /\/src\/(render\/(pipeline|materials|sky|instancer|rtfx)|rt\/(index|photo)|gpu\/index|world\/\w+)\.js/;

const invented = () => { const F = makeFixture(), of = (k, l) => Object.fromEntries(Object.entries(l).map(([id, v]) => [`data/${k}/${id}.json`, v])); return { 'data/offices.json': F.offices, 'data/palettes.json': F.palettes, ...of('plan', F.plans), ...of('layouts', F.layouts) }; };

/** root, site: another building: a folder on the server's root that has the structure of status/ and links to this code, like buildings/ID in the repository */
export async function session({ real = false, sample = false, root, site = 'status' } = {}) {
  const { server, port } = await serve(0, root ? { root } : {}), browser = await launch(), errors = []; const base = `http://127.0.0.1:${port}/${site}/`;
  async function open({ w = 1440, h = 900, lang = 'he', params = '', touch = false, bg = 'dusk', live = false, dpr = 1, reduced = false, stub = {}, files = {}, contrast = null, init = null /* runs in the page before anything else */ } = {}) {
    const context = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: dpr, hasTouch: touch, isMobile: touch, reducedMotion: reduced ? 'reduce' : 'no-preference', ...(contrast ? { contrast } : {}), permissions: ['clipboard-read', 'clipboard-write'] }), page = await context.newPage(); page.setDefaultTimeout(20000); if (init) await page.addInitScript(init);
    watch(page, m => { if (!/404 \(Not Found\)|Failed to load resource|GL Driver Message|GroupMarkerNotSet/.test(m)) errors.push(m); });
    if (!real) await page.route(STUB, r => { const name = STUB.exec(r.request().url())[0]; const own = Object.entries(stub).find(([k]) => name.includes(k)); return r.fulfill({ contentType: 'text/javascript', body: own ? own[1] : 'export const create = () => ({});' }); });
    for (const [f, v] of Object.entries({ ...(sample ? invented() : {}), ...files })) await page.route(`**/${site}/${f}`, r => r.fulfill({ contentType: 'application/json', body: typeof v === 'string' ? v : JSON.stringify(v) })); // other data than on disk
    if (bg && !GRAD[bg]) await page.route('**/__bg', r => r.fulfill({ contentType: 'image/jpeg', body: fs.readFileSync(bg) }));
    const q = new URLSearchParams(params); if (!q.has('lang')) q.set('lang', lang); if (!live) q.set('frames', '1'); else if (!q.has('lean') && !q.has('card')) q.set('lean', '0'); /* this browser draws without a graphics card: it would get the fast version (core/version.js) */ await page.goto(`${base}?${q}`, { waitUntil: 'load', timeout: 60000 });
    if (!real && bg) await page.addStyleTag({ content: `#view{opacity:0} body{background:${GRAD[bg] || 'url(__bg) center / cover'} !important}` });
    await page.waitForFunction(() => window.__READY === true || window.__FATAL, null, { timeout: 120000, polling: 100 }); const f = await page.evaluate(() => window.__FATAL); if (f) throw new Error(f); await page.evaluate(() => document.fonts.ready);
    return Object.assign(page, {
      /** run code with the app at hand, then let layout and drawings settle */
      app: async (fn, arg) => { const r = await page.evaluate(fn, arg); await page.evaluate(async () => { const c = window.__STATUS; for (let i = 0; i < 3; i++) { await new Promise(q => setTimeout(q, 40)); if (c.deterministic) c.ui.update(.6); } }); return r; }, errors, done: () => context.close(),
    });
  }
  /** the app inside another page, without an address of its own. strict: opaque origin, where storage throws and the clipboard is closed; downloads,
   *  new windows and dialogs are forbidden in both. Returns { page, frame } */
  async function framed({ w = 1440, h = 900, touch = false, strict = true } = {}) {
    const context = await browser.newContext({ viewport: { width: w, height: h }, hasTouch: touch, isMobile: touch, permissions: ['clipboard-read', 'clipboard-write'] }), page = await context.newPage(), open = { 'access-control-allow-origin': '*' }; page.setDefaultTimeout(20000);
    watch(page, m => { if (!/404 \(Not Found\)|Failed to load resource|GL Driver Message|GroupMarkerNotSet|Clipboard API has been blocked|can escape its sandboxing/.test(m)) errors.push(`framed: ${m}`); });
    if (strict) await page.route('**/*', async r => { const q = await r.fetch(); await r.fulfill({ response: q, headers: { ...q.headers(), ...open } }); }); // everything through here: an opaque origin may load its own files only with this header
    if (!real) await page.route(STUB, r => r.fulfill({ contentType: 'text/javascript', headers: open, body: r.request().url().includes('/pipeline.js') ? BANDS : 'export const create = () => ({});' }));
    await page.route('**/__host', r => r.fulfill({ contentType: 'text/html', body: `<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><title>host</title><style>html,body,iframe{margin:0;width:100%;height:100%;border:0;display:block;overflow:hidden}</style><iframe title="model" sandbox="allow-scripts${strict ? '' : ' allow-same-origin'}" src="/${site}/index.html"></iframe>` }));
    await page.goto(`http://127.0.0.1:${port}/__host`); await page.waitForSelector('iframe'); const frame = await (await page.$('iframe')).contentFrame(); await frame.waitForFunction(() => window.__READY === true || window.__FATAL, null, { timeout: 120000, polling: 100 });
    const f = await frame.evaluate(() => window.__FATAL); if (f) throw new Error(f); await frame.evaluate(() => document.fonts.ready); return { page, frame, done: () => context.close() };
  }
  return { open, framed, errors, base, close: async () => { await browser.close(); server.close(); } };
}
