// Envelope composer for checking the facade against the reference views (dev only).
// usage: node preview_facade.mjs [--shot sw_facade | --cam x,y,z --look x,y,z --fov 40 | --ortho h] [--time day|dusk] [--geo dir] [--fill dir] [--parts typ,l01,ext,fill]
//        [--levels 2-10] [--clay] [--proxy] [--hide a,b] [--only a,b] [--sun x,y,z] [--shadow x,y,z,r] [--ev n] [--w 1280 --h 720] --out file.png   (several views: --views file.json)
import { launch, args, watch } from '../../tools/browser.mjs'; import { serve } from '../../tools/serve.mjs'; import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath } from 'node:url';
const HERE = path.dirname(fileURLToPath(import.meta.url)), ST = path.resolve(HERE, '../..'), ROOT = path.resolve(ST, '..'), base = args(), J = f => JSON.parse(fs.readFileSync(path.join(ST, 'data', f))), LV = Object.fromEntries(J('levels.json').levels.map(l => [l.id, l.ffl])), shots = J('shots.json');
const { server, port } = await serve(0), b = await launch(); let code = 0; const nums = v => v.split(',').map(Number), ext = {};
const views = base.views ? JSON.parse(fs.readFileSync(base.views)) : [{}];
try {
  for (const v of views) {
    const a = { ...base, ...v }, s = a.shot ? shots[a.shot] : null, w = +(a.w || (s?.size ? Math.min(1400, s.size[0]) : 1280)), h = +(a.h || (s?.size ? Math.round(w * s.size[1] / s.size[0]) : 720)), geo = path.resolve(a.geo || ST + '/assets/geo'), fill = a.fill ? path.resolve(a.fill) : null, parts = (a.parts || 'typ,l01,ext,fill').split(','), [l0, l1] = (a.levels || '2-10').split('-').map(Number), items = [];
    const add = (f, z) => { if (!fs.existsSync(f)) return; let u; if (f.startsWith(ROOT + '/')) u = '/' + path.relative(ROOT, f); else { u = '/__ext/' + f.replace(/\W/g, '_') + '.glb'; ext[u] = f; } items.push({ url: u, z }); }, lid = i => 'L' + String(i).padStart(2, '0');
    if (parts.includes('typ')) add(geo + '/bld_facade_typ.glb', Array.from({ length: l1 - l0 + 1 }, (_, i) => LV[lid(l0 + i)])); if (parts.includes('l01')) add(geo + '/bld_facade_L01.glb', [LV.L01]); if (parts.includes('ext')) add(geo + '/bld_exterior.glb', [0]);
    if (parts.includes('fill') && fill) for (let i = 0; i <= 11; i++) { const f = `${fill}/fill_${lid(i)}.glb`; if (i < l0 && i > 1) continue; if (i > l1 && i !== 11) continue; add(f, [LV[lid(i)]]); }
    for (const g of (a.add || '').split(',').filter(Boolean)) { const [f, z] = g.split('@'); add(path.resolve(f), [+(z || 0)]); }
    const cam = s ? { eye: s.eye, look: s.look, fov: s.fov, pp: s.pp, roll: s.roll } : { eye: nums(a.cam || '-30,-40,30'), look: nums(a.look || '30,10,22'), fov: +(a.fov || 40), ...(a.ortho ? { ortho: +a.ortho } : {}), ...(a.pp ? { pp: nums(a.pp) } : {}) };
    const o = { items, cam, time: a.time || (s && (s.time > 18.5) ? 'dusk' : 'day'), clay: !!a.clay, proxy: !!a.proxy, ...(a.hide ? { hide: a.hide.split(',') } : {}), ...(a.only ? { only: a.only.split(',') } : {}), ...(a.sun ? { sun: nums(a.sun) } : {}), ...(a.shadow ? { shadow: nums(a.shadow) } : {}), ...(a.ev ? { ev: +a.ev } : {}), ...(a.bg ? { bg: a.bg } : {}), ...(a.floor !== undefined ? { floor: +a.floor } : {}), ...(a.glass ? { glass: +a.glass } : {}) };
    const p = await b.newPage({ viewport: { width: w, height: h } }); watch(p); await p.route('**/__ext/*', r => r.fulfill({ body: fs.readFileSync(ext[new URL(r.request().url()).pathname]), contentType: 'model/gltf-binary' }));
    await p.goto(`http://127.0.0.1:${port}/status/pipeline/building/preview_facade.html?o=${encodeURIComponent(JSON.stringify(o))}`); await p.waitForFunction(() => window.__READY, null, { timeout: 170000, polling: 200 });
    const out = path.resolve(a.out || 'preview.png'); fs.mkdirSync(path.dirname(out), { recursive: true }); await p.screenshot({ path: out, timeout: 120000 }); console.log(out, JSON.stringify(await p.evaluate(() => window.__STATS))); await p.close();
  }
} catch (e) { console.error(String(e).slice(0, 1500)); code = 1; } finally { await b.close(); server.close(); }
process.exit(code);
