// Release folder of the viewer: the page with everything it loads, models compressed (pack.mjs), all data gathered in JSON packs, one record per line (read by src/core/unpack.js).
// usage: node tools/release.mjs --out DIR [--check [--shot picture.png] [--params "q=medium"]] [--head tags.html]      --check opens the result in a browser and fails on any problem
// STATUS_OVERLAY (see serve.mjs) adds draft folders. The folder runs from any static server and as a hosted page: only relative paths, no query string needed.
import fs from 'node:fs'; import path from 'node:path'; import zlib from 'node:zlib'; import { createHash } from 'node:crypto'; import { fileURLToPath } from 'node:url';
import { cut, read as ktx } from './ktx2.mjs'; import { notes } from './notes.mjs'; import { finest, keepNodes, pack } from './pack.mjs'; import { serve, overlay } from './serve.mjs'; import { launch, args, watch } from './browser.mjs';
const HERE = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..'), REPO = path.resolve(HERE, '..'), a = args(), OUT = path.resolve(a.out || ''); if (!a.out || a.out === true || OUT === HERE || HERE.startsWith(OUT + path.sep)) { console.error('usage: release.mjs --out DIR'); process.exit(2); }
const put = (p, b) => { const f = path.join(OUT, p); fs.mkdirSync(path.dirname(f), { recursive: true }); fs.writeFileSync(f, b); }, src = p => fs.readFileSync(overlay(path.join(HERE, p)));
const DROP = [/(^|\/)(test|tests|__pycache__)\//, /^data\/(gaps\/|credits\/|materials\.d|furniture\.d|site\/(ground|levels|objects))/, /^data\/(photogrammetry|furniture_catalog)\.json$/, /^data\/plan\/registration\.json$/, /\.(md|py|txt|csv|png|jpg)$/];
/** every file under status/<dir>, drafts included */
const walk = dir => { const S = new Set(), go = (root, pre) => { const d = path.join(root, pre); if (fs.existsSync(d)) for (const f of fs.readdirSync(d, { recursive: true })) { const p = path.posix.join(pre, String(f).split(path.sep).join('/')); if (fs.statSync(path.join(root, p)).isFile() && !DROP.some(r => r.test(p))) S.add(p); } }; go(HERE, dir); for (const o of (process.env.STATUS_OVERLAY || '').split(':').filter(Boolean)) { if (!o.includes('=')) go(path.resolve(o), dir); else { const [pre, root] = o.split('='); if (pre.startsWith(dir) || dir.startsWith(pre)) for (const f of fs.existsSync(root) ? fs.readdirSync(root) : []) if (fs.statSync(path.join(root, f)).isFile()) S.add(`${pre}/${f}`); } } return [...S].sort(); };

// --- 1. modules: follow the imports from the page's entry points
const html = fs.readFileSync(path.join(HERE, 'index.html'), 'utf8'), mods = new Set(), three = path.join(REPO, 'vendor/three');
const resolve = (spec, from) => spec === 'three' ? path.join(three, 'build/three.module.js') : spec.startsWith('three/addons/') ? path.join(three, 'examples/jsm', spec.slice(13)) : spec.startsWith('.') ? path.resolve(path.dirname(from), spec) : null;
const visit = f => { if (!f || mods.has(f) || !/\.m?js$/.test(f)) return; if (!fs.existsSync(f)) { if (!f.includes('/world/') && !f.includes('/rt/')) console.warn('missing module', path.relative(REPO, f)); return; } mods.add(f); const t = fs.readFileSync(f, 'utf8').replace(/^\s*\/\/.*$/gm, ''); for (const m of t.matchAll(/(?:\bfrom\s*|\bimport\s*\(?\s*|\boptional\(\s*|new URL\(\s*)['"]([^'"\n]+\.m?js|three)['"]/g)) visit(resolve(m[1], f)); if (f.endsWith('src/main.js')) for (const m of t.matchAll(/\['\w+', '(\.\/[^']+)'(?:, \w+)?\]/g)) { const g = resolve(m[1], f); if (!fs.existsSync(g)) throw new Error(`module of main.js missing: ${m[1]}`); visit(g); } };
for (const m of html.matchAll(/<script type="module" src="([^"]+)"/g)) visit(path.join(HERE, m[1])); const rel = f => path.relative(HERE, f).split(path.sep).join('/').replace(/^\.\.\/vendor/, 'vendor');
for (const f of mods) put(rel(f), fs.readFileSync(f)); for (const f of ['basis_transcoder.js', 'basis_transcoder.wasm']) put(`vendor/three/examples/jsm/libs/basis/${f}`, fs.readFileSync(path.join(three, 'examples/jsm/libs/basis', f))); if (fs.existsSync(path.join(three, 'LICENSE'))) put('vendor/three/LICENSE', fs.readFileSync(path.join(three, 'LICENSE')));

// --- 2. files: data, models, textures and computed light into packs; modules, fonts and logos stay as they are.
// The packs are JSON because hosts treat unknown binary types as downloads, and visitors of a public link do not get those. Their names carry a hash of the content: a new version can be uploaded beside the running one.
for (const [f, l] of Object.entries(notes())) fs.writeFileSync(path.join(HERE, f), `[\n${l.map(x => JSON.stringify(x)).join(',\n')}\n]\n`); // lists of assumptions and credits for the information panel
const cat = JSON.parse(src('data/furniture.json')), files = [...walk('data'), ...walk('assets')], packs = new Map(), loose = [], size = {}, bad = [];
const groupOf = p => { const n = path.basename(p, path.extname(p)); if (p.startsWith('assets/wg/')) return null; /* only pages that draw with WebGPU fetch it, and before there is a loader */ if (p.endsWith('.json')) return p.startsWith('data/layouts/') || p.startsWith('data/instances/site') ? 'layouts' : 'data'; if (p.endsWith('.ktx2')) { const d = p.split('/'); return d[1] === 'tex' ? `tex-${d[2]}` : d[1] === 'plants' ? n.replace(/_[a-z]+$/, '') : d[1]; } if (p.endsWith('.lm')) return `light-${n.slice(0, 3)}`; if (p.startsWith('assets/bake/') && p.endsWith('.bin')) return 'light-volume'; if (/\.(bin|gz)$/.test(p)) return p.split('/')[1]; if (!p.endsWith('.glb')) return null; if (p.startsWith('assets/furniture/')) return `furniture-${cat[n]?.group || 'other'}`; const d = p.split('/')[1]; if (d !== 'geo') return d; return /^bld_(exterior|facade)/.test(n) ? 'envelope' : /^bld_L0[1-6]/.test(n) ? 'floors' : /^bld_L/.test(n) ? n : n.startsWith('bld_') ? 'doors' : n; };
/** Large textures become two files → [[group, name, content] …]: X.ktx2 holds the levels from half the size down, X.hi.ktx2 the largest one alone, so nothing is there twice. Computers read both, phones only the first:
 *  src/render/mat_textures.js for the sets of the material system, assets.tex in src/core/assets.js for the pictures of the distance and the leaf atlases */
function parts(g, p, b) {
  if (fine) return [[g, p, b], [`${g}-fine`, p.replace(/\.glb$/, '.hi.glb'), fine]];
  if (!p.endsWith('.ktx2') || a.whole) return [[g, p, b]]; const { width, levels } = ktx(b), as = x => p.replace(/\.ktx2$/, `.${x}.ktx2`); if (levels < 3) return [[g, p, b]];
  const two = name => [[g, p, cut(b, 1)], [name, as('hi'), cut(b, 0, 1)]]; if (g.startsWith('tex-')) return width > 512 ? two(g.replace('tex-', 'texhi-')) : [[g, p, b]];
  return width >= 2048 && (g.startsWith('atlas') || /far\/gnd/.test(p)) ? two(`${g}-fine`) : [[g, p, b]];
}
/** Models with detail levels: X.glb without the finest one, X.hi.glb with the finest one alone, wherever phones start without it (the rule of src/render/instancer.js: everything outside, and furniture of more than 4000
 *  triangles); assets.glb puts the two together again on computers */
let fine = null; const top = (p, f) => { const d = p.split('/')[1]; return a.whole || !/^(plants|vehicles|street|furniture)$/.test(d) ? null : finest(f, d === 'furniture' ? 4000 : 0); };
let before = 0; const seen = new Set(files), gone = [];
for (let i = 0; ; i++) { // files that other programs replace meanwhile: what vanished is left out, what is new is added at the end
  if (i === files.length) { for (const q of [...walk('data'), ...walk('assets')]) if (!seen.has(q)) { seen.add(q); files.push(q); } if (i === files.length) break; }
  const p = files[i]; let b; fine = null; try { b = src(p); } catch (e) { if (e.code !== 'ENOENT') throw e; gone.push(p); continue; } const g = groupOf(p); before += b.length; if (p.endsWith('.json')) b = Buffer.from(JSON.stringify(JSON.parse(b))); else if (p.endsWith('.gz')) b = zlib.gunzipSync(b); else if (p.endsWith('.glb')) try { const f = overlay(path.join(HERE, p)), l = top(p, f), r = pack(f, l && (j => keepNodes(j, l, true))); b = r.data || r.same; if (l) fine = pack(f, j => keepNodes(j, l)).data; } catch (e) { bad.push(`${p}: ${e.message}`); } if (g) for (const [n, name, c] of parts(g, p, b)) (packs.get(n) || packs.set(n, []).get(n)).push([name, c]); else { loose.push(p); put(p, b); } const k = (g?.startsWith('tex-') ? 'textures' : g?.startsWith('atlas') ? 'plant atlases' : g) || (p.endsWith('.ktx2') ? p.split('/').slice(1, 3).join('/').replace(/^tex\/.*/, 'textures').replace(/^plants\/.*/, 'plant atlases') : p.split('/').slice(0, 2).join('/')); size[k] = size[k] || { files: 0, raw: 0, out: 0 }; size[k].files++; size[k].raw += b.length + (fine?.length || 0); if (!g) size[k].out += b.length; }
const I = { packs: [], files: {}, loose }, MAX = 6e6, TYPE = { glb: 'model/gltf-binary', ktx2: 'image/ktx2', json: 'application/json' }, label = g => (/^tex(hi)?-/.test(g) ? 'textures' : g.startsWith('atlas') ? 'plant atlases' : g.startsWith('far') ? 'far' : g);
const ABOUT = JSON.stringify({ about: 'Data of the 3D model on this page. One file per line: name, type, size in bytes, content. JSON stands as it is; models (glTF), textures (KTX2) and computed light are base64, where "deflate" is true compressed with deflate (zlib) before.' });
/** order on a slow line: 0 what the page needs to start, 1 building, ground and basic light, 2 rooms and street, 3 everything around, 4 distant view and fine textures */
const prio = g => (/^(data|layouts)$/.test(g) ? 0 : /^(envelope|floors|bld_L|site_ground_lo|site_plaza|light-volume|tex_lo)/.test(g) ? 1 : /^(doors|light-|fitout_|site_ground|street|atlas_low|atlas_people$|furniture-outdoor)/.test(g) ? 2 : /^(far|tex-|texhi-)/.test(g) ? 4 : 3);
/** how a file is written: [kind as in src/core/unpack.js, content]; textures are compressed already */
const store = (p, b) => { if (p.endsWith('.json')) return [0, b]; const z = p.endsWith('.ktx2') && b.readUInt32LE(44) ? null : zlib.deflateSync(b, { level: 9 }), k = z && z.length < b.length * .97 ? 2 : 1; return [k, Buffer.from((k === 2 ? z : b).toString('base64'))]; };
const same = new Map(); // files with the same content share one record
for (const [g, list] of packs) for (let i = 0, part = 0; i < list.length; part++) {
  const out = [Buffer.from(`[\n${ABOUT}`)]; let at = out[0].length, n = 0;
  while (i < list.length && (!n || at + list[i][1].length < MAX)) {
    const [p, b] = list[i++], id = `${path.extname(p)}${createHash('sha256').update(b).digest('hex')}`, twin = b.length > 2000 && same.get(id);
    if (twin) { I.files[p] = twin.at; if (twin.at[0] === I.packs.length) n++; else I.packs[twin.at[0]].count++; const l = Buffer.from(`,\n{"name":${JSON.stringify(p)},"sameAs":${JSON.stringify(twin.p)}}`); out.push(l); at += l.length; continue; }
    const [kind, v] = store(p, b), pre = Buffer.from(`,\n{"name":${JSON.stringify(p)},"type":"${TYPE[path.extname(p).slice(1)] || 'application/octet-stream'}","bytes":${b.length},${kind ? `${kind === 2 ? '"deflate":true,' : ''}"base64":"` : '"json":'}`), post = Buffer.from(kind ? '"}' : '}');
    I.files[p] = [I.packs.length, at + pre.length, v.length, kind]; same.set(id, { p, at: I.files[p] }); out.push(pre, v, post); at += pre.length + v.length + post.length; n++;
  }
  out.push(Buffer.from('\n]\n')); const z = Buffer.concat(out), f = `assets/packs/${g}${part ? `-${part + 1}` : ''}.${createHash('sha256').update(z).digest('hex').slice(0, 8)}.json`; put(f, z); I.packs.push({ file: f, count: n, bytes: z.length, prio: prio(g) }); (size[label(g)] ??= { files: 0, raw: 0, out: 0 }).out += z.length;
}
put('assets/packs/index.json', JSON.stringify(I)); put('style.css', src('style.css'));

// --- 3. page
const pre = [...mods].map(rel).filter(p => !p.endsWith('main.js') && !p.endsWith('boot.js')).map(p => `<link rel="modulepreload" href="${p}">`).join('\n');
const extra = a.head ? fs.readFileSync(path.resolve(String(a.head)), 'utf8').trim() + '\n' : ''; // --head FILE: more tags for a hosted copy, placed right after the title
put('index.html', html.replace(/(<title>[^<]*<\/title>\n)/, (m) => m + extra).replace(/<html /, '<html data-packs="assets/packs/index.json" ').replaceAll('"../vendor/three/', '"./vendor/three/').replace('<script type="module"', `${pre}\n<script type="module"`));
if (gone.length) console.warn('replaced while packing:', gone.join(' '));
const mb = b => (b / 1e6).toFixed(2).padStart(7), all = fs.readdirSync(OUT, { recursive: true }).map(f => path.join(OUT, String(f))).filter(f => fs.statSync(f).isFile()), total = all.reduce((s, f) => s + fs.statSync(f).size, 0);
for (const [k, v] of Object.entries(size).sort((x, y) => y[1].out - x[1].out)) console.log(`${mb(v.out)} MB  ${String(v.files).padStart(4)} files  ${k}`); console.log(`${mb([...mods].reduce((s, f) => s + fs.statSync(f).size, 0))} MB  ${String(mods.size).padStart(4)} files  javascript\n${mb(total)} MB in ${all.length} files (working tree ${mb(before).trim()} MB in ${files.length}) → ${OUT}`); const big = all.filter(f => fs.statSync(f).size > 20e6); if (big.length) bad.push('over 20 MB: ' + big.map(f => path.relative(OUT, f)).join(', ')); for (const b of bad) console.error('PROBLEM', b);

// --- 4. does it run?
if (a.check) {
  const { server, port } = await serve(0, { root: OUT }), b = await launch(); try {
    const p = await b.newPage({ viewport: { width: +(a.w || 480), height: +(a.h || 300) } }), miss = []; watch(p); p.on('response', r => { if (r.status() >= 400) miss.push(`${r.status()} ${new URL(r.url()).pathname}`); }); const t0 = Date.now(); let net = 0; p.on('requestfinished', async r => { try { net += (await r.sizes()).responseBodySize; } catch { /* closed */ } });
    await p.goto(`http://127.0.0.1:${port}/?${a.params || 'shot=dusk_corner&q=low&frames=2'}`, { waitUntil: 'load', timeout: 60000 }); await p.waitForFunction(() => window.__READY === true || window.__FATAL, null, { timeout: 1000 * (a.timeout || 300), polling: 250 });
    const s = await p.evaluate(() => ({ fatal: window.__FATAL, problems: window.__PROBLEMS, stats: window.__STATS })); if (a.shot) await p.screenshot({ path: a.shot, timeout: 120000 }); console.log(`opened in ${((Date.now() - t0) / 1000).toFixed(1)} s, ${mb(net).trim()} MB loaded`, JSON.stringify(s.stats || null).slice(0, 600)); if (s.fatal) bad.push('FATAL ' + s.fatal); for (const x of s.problems || []) bad.push(x.slice(0, 300)); for (const m of miss) bad.push(m); for (const x of [...(s.problems || []), ...miss]) console.error('PROBLEM', x.slice(0, 300));
  } finally { await b.close(); server.close(); } }
process.exit(bad.length ? 1 : 0);
