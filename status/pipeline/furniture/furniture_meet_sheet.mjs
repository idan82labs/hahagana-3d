// Contact sheets of the furniture_meet assets (one browser, many views). Uses tools/preview.html, i.e. the runtime loader, materials.json and textures.
// node furniture_meet_sheet.mjs --out sheet.png --cols 4 --w 480 --h 400 [--extra "sun=0.7,0.5,0.8&lod=0"] "<label>|<glb>[,glb]|cx,cy,cz>lx,ly,lz@fov[|query]" …
// --all [--ids a,b]: every entry of data/furniture.d/furniture_meet.json from two sides, 12 assets per sheet (<out>_1.png, <out>_2.png …)
// view "auto:<azimuth>,<elevation>" frames the asset automatically (azimuth 90 = seen from the front, +y).
import { launch, args, watch } from '../../tools/browser.mjs'; import { serve } from '../../tools/serve.mjs'; import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath } from 'node:url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../..'), argv = process.argv.slice(2), a = {}; let jobs = [];
for (let i = 0; i < argv.length; i++) if (argv[i] === '--all') a.all = 1; else if (argv[i].startsWith('--')) a[argv[i].slice(2)] = argv[++i]; else jobs.push(argv[i]);
if (a.jobs) jobs.push(...fs.readFileSync(a.jobs, 'utf8').split('\n').filter(Boolean));
if (a.all) for (const [id, e] of Object.entries(JSON.parse(fs.readFileSync(path.join(ROOT, 'status/data/furniture.d/furniture_meet.json'), 'utf8')))) if (e.glb && (!a.ids || a.ids.split(',').includes(id))) {
  const f = path.join(ROOT, 'status', e.glb), flat = e.size[2] < .05, wall = /tv_wall|whiteboard|acoustic/.test(id); jobs.push(`${id}|${f}|auto:${flat ? '60,42' : '58,20'}`, `${id}|${f}|auto:${flat ? '100,75' : wall ? '118,8' : '-125,30'}|${flat || wall ? '' : 'sun=-.55,-.6,.85'}`);
}
const W = +(a.w || 480), H = +(a.h || 400), cols = Math.min(jobs.length, +(a.cols || (a.all ? 6 : 4))), { server, port } = await serve(0), b = await launch(); let code = 0;
try {
  const p = await b.newPage({ viewport: { width: W, height: H } }); watch(p, m => { if (!/404|favicon/.test(m)) console.error(m); }); const ext = {}; let ne = 0, shots = [];
  await p.route('**/__ext/*', r => r.fulfill({ body: fs.readFileSync(ext[new URL(r.request().url()).pathname]), contentType: 'model/gltf-binary' }));
  for (const j of jobs) {
    const [label, glb, view, extra] = j.split('|'), q = new URLSearchParams('floor=1&bg=%23d9d5cd&sun=0.55,0.62,0.85'); for (const [k, v] of new URLSearchParams(`${a.extra || ''}&${extra || ''}`)) q.set(k, v);
    q.set('glb', glb.split(',').map(g => { const f = path.resolve(g); if (f.startsWith(ROOT + '/')) return '/' + path.relative(ROOT, f); const k = `/__ext/${ne++}.glb`; ext[k] = f; return k; }).join(','));
    if (view?.startsWith('auto:')) { const [az, el] = view.slice(5).split(',').map(Number), A = az * Math.PI / 180, E = el * Math.PI / 180; q.set('dir', [Math.cos(A) * Math.cos(E), Math.sin(A) * Math.cos(E), Math.sin(E)].join(',')); q.set('fov', '26'); }
    else if (view) { const [c, r] = view.split('>'), [l, f] = r.split('@'); q.set('cam', c); q.set('look', l); q.set('fov', f || 34); }
    await p.goto(`http://127.0.0.1:${port}/status/tools/preview.html?${q}`); await p.waitForFunction(() => window.__READY, null, { timeout: 120000, polling: 100 });
    const st = await p.evaluate(() => window.__STATS); if (st.missingMaterials.length) console.log(label, 'MISSING', st.missingMaterials); shots.push([label, st, (await p.screenshot({ timeout: 60000 })).toString('base64')]);
  }
  const per = a.all ? 24 : shots.length, base = path.resolve(a.out || 'sheet.png');
  for (let k = 0; k * per < shots.length; k++) { const part = shots.slice(k * per, (k + 1) * per), s = await b.newPage({ viewport: { width: cols * W, height: Math.ceil(part.length / cols) * H } });
  await s.setContent(`<style>*{margin:0}body{background:#fff}div{position:relative;float:left;width:${W}px;height:${H}px;outline:1px solid #fff}span{position:absolute;left:8px;top:6px;font:13px sans-serif;color:#222;background:#fffc;padding:1px 5px;border-radius:3px}</style>` + part.map(([l, t, d]) => `<div><img src="data:image/png;base64,${d}">${l ? `<span>${l} · ${t.tris} tris</span>` : ''}</div>`).join(''));
  await s.waitForTimeout(150); const out = a.all ? base.replace(/\.png$/, `_${k + 1}.png`) : base; fs.mkdirSync(path.dirname(out), { recursive: true }); await s.screenshot({ path: out }); console.log('SHEET', out, `${part.length} views`); await s.close(); }
} catch (e) { console.error(String(e).slice(0, 1500)); code = 1; } finally { await b.close(); server.close(); }
process.exit(code);
