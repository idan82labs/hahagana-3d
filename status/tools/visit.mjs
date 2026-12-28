// Opens a finished showcase like a visitor and looks at every part of it: on a computer (full version, one page for every picture) and on a phone (one visit from the loading screen through every floor and an office to the end of a tour).
// Pictures, what is wrong (red) and what only a slow machine or a draft does (grey) go to report/visit: index.html shows them all, visit.json is for programs. Exit code 1 when something is wrong.
// usage: node tools/visit.mjs [--root DIR] [--only desk,phone] [--floors L01,L02] [--tour ID|0] [--q medium: quality on the computer, else low] [--lang en] [--out DIR] [--release DIR: this folder instead of the building's] [--framed: inside another page, without an address of its own]
import fs from 'node:fs'; import path from 'node:path';
import { PAGE, ROOT, levels, read, spare } from './root.mjs'; import { serve } from './serve.mjs'; import { launch, args } from './browser.mjs';
const a = args(), OUT = path.resolve(a.out || path.join(ROOT, 'report/visit')), only = a.only ? String(a.only).split(',') : ['desk', 'phone'], nap = ms => new Promise(r => setTimeout(r, ms)), clock = () => new Date().toTimeString().slice(0, 8);
const L = levels().filter(l => !a.floors || String(a.floors).split(',').includes(l.id)), O = read('data/offices.json', []), shots = read('data/shots.json', {}), facts = read('data/building.json', {}), tours = read('data/tours.json', {}).tours || [];
const start = facts.start && shots[facts.start] ? facts.start : Object.keys(shots).find(k => shots[k]?.eye), of = l => O.filter(o => o.level === l), size = o => o.area || o.poly?.reduce((s, p, i, q) => { const n = q[(i + 1) % q.length]; return s + p[0] * n[1] - n[0] * p[1]; }, 0) / 2 || 0;
/** the office that is entered: the largest on the middle office floor */ const mid = L.filter(l => l.role === 'office' && of(l.id).length), office = mid.length ? of(mid[mid.length >> 1].id).sort((x, y) => size(y) - size(x))[0] : null;
const HOST = '/__host', { server, port } = await serve(0, a.release ? { root: path.resolve(a.release) } : {}), base = `http://127.0.0.1:${port}${a.release ? '/' : PAGE}`, browser = await launch(), list = [];
let before = []; try { before = JSON.parse(fs.readFileSync(path.join(OUT, 'visit.json'))).pictures.filter(e => !only.some(k => e.name.startsWith(`${k}_`)) && fs.existsSync(path.join(OUT, `${e.name}.jpg`))); } catch { /* first visit */ } // --only phone: the pictures of the computer stay in the report
fs.mkdirSync(OUT, { recursive: true }); for (const f of fs.readdirSync(OUT)) if (/\.(jpg|json|html)$/.test(f) && (only.some(k => f.startsWith(`${k}_`)) || !f.includes('_'))) fs.unlinkSync(path.join(OUT, f));

/** a page that writes down everything that goes wrong */
async function open(o) {
  const context = await browser.newContext({ deviceScaleFactor: 1, ...o }), page = await context.newPage(), notes = new Set(), add = t => notes.add(t.replaceAll(base, '').replace(/\s+/g, ' ').slice(0, 260)); page.setDefaultTimeout(60000);
  page.on('pageerror', e => add(`error: ${e.message}`)); page.on('response', r => { if (r.status() >= 400) add(`${r.status()} ${new URL(r.url()).pathname}`); }); page.on('requestfailed', r => { if (r.failure()?.errorText !== 'net::ERR_ABORTED') add(`not loaded: ${r.url()}`); });
  page.on('console', m => { if (['error', 'warning'].includes(m.type()) && !/GPU stall|Failed to load resource|GL Driver Message|GroupMarkerNotSet|Automatic fallback to software|can escape its sandboxing|Clipboard API|Multiple active KTX2 loaders|READ-usage buffer was read back/.test(m.text())) add(`${m.type()}: ${m.text()}`); });
  if (!a.framed) return { page, frame: page, notes, go: q => page.goto(`${base}?${q}`, { waitUntil: 'load', timeout: 90000 }), done: () => context.close() };
  const free = { 'access-control-allow-origin': '*' }; // the hosts of such frames send this header: a page without an address of its own may not even read its own files without it
  await page.route('**/*', async r => { const q = await r.fetch(); await r.fulfill({ response: q, headers: { ...q.headers(), ...free } }); }); let src = '';
  await page.route(`**${HOST}`, r => r.fulfill({ contentType: 'text/html', body: `<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><style>html,body,iframe{margin:0;width:100%;height:100%;border:0;display:block;overflow:hidden}</style><iframe sandbox="allow-scripts" src="${src}"></iframe>` }));
  const P = { page, frame: null, notes, done: () => context.close() }; P.go = async q => { src = `${base}index.html?${q}`; await page.goto(`http://127.0.0.1:${port}${HOST}`); P.frame = await (await page.waitForSelector('iframe')).contentFrame(); }; return P;
}
/** seconds for one picture. A page that gives up says so at once; what takes long is a machine without a graphics card: 6.5 minutes for a picture of the finished version were measured */ const PATIENCE = 1200;
const ready = async (P, s) => { await P.frame.waitForFunction(() => window.__READY === true || window.__FATAL, null, { timeout: s * 1000, polling: 250 }); const f = await P.frame.evaluate(() => window.__FATAL); if (f) throw new Error(`the page gave up: ${f}`); };

/** how bright and how varied a picture is: a black or an empty one is a mistake that no message tells */
let judge = null;
async function look(jpg) {
  judge ??= await (await browser.newContext()).newPage();
  return judge.evaluate(async b => { const i = await createImageBitmap(await (await fetch(`data:image/jpeg;base64,${b}`)).blob()), c = new OffscreenCanvas(96, 54), g = c.getContext('2d'); g.drawImage(i, 0, 0, 96, 54); const d = g.getImageData(0, 0, 96, 54).data; let s = 0, q = 0; const n = d.length / 4; for (let k = 0; k < d.length; k += 4) { const y = .3 * d[k] + .59 * d[k + 1] + .11 * d[k + 2]; s += y; q += y * y; } return { mean: Math.round(s / n), spread: Math.round(Math.sqrt(Math.max(0, q / n - (s / n) ** 2))) }; }, jpg.toString('base64'));
}
/** hard cuts happen behind a short dark veil: a machine that draws a picture every few seconds needs far longer than the visitor to lift it */
const unveiled = P => P.frame.waitForFunction(() => { const v = document.querySelector('#nav-layer .veil'); return !v || +getComputedStyle(v).opacity < .02; }, null, { timeout: 90000, polling: 250 }).catch(() => 0);
/** picture, statistics and everything that went wrong since the last one */
async function note(P, name, title, t0, more = {}) {
  await unveiled(P); const jpg = await P.page.screenshot({ type: 'jpeg', quality: 82, timeout: 120000 }); fs.writeFileSync(path.join(OUT, `${name}.jpg`), jpg); const v = await look(jpg), st = await P.frame.evaluate(() => { const s = window.__STATS || {}, off = []; window.__STATUS?.scene?.traverse(o => { const m = /^(.+)\/(inner\+ceiling|facade)$/.exec(o.name || ''), y = m && o.geometry?.boundingBox?.min.y; if (m && y !== undefined && (y < -1.5 || y > .3)) off.push(`the ${m[2] === 'facade' ? 'façade' : 'storey'} ${m[1]} stands about ${Math.round(Math.abs(y))} m too ${y < 0 ? 'low' : 'high'}`); }); /* a storey's model begins at its slab, its façade at its floor */ const c = window.__STATUS, on = c?.store?.get('cutaway'), bare = [...(c?.interiors?.rooms?.values() || [])].filter(r => r.level === on && !r.bare && r.layout !== 'shell' && !r.sets.length).map(r => r.id); if (bare.length) off.push(`${bare.length} offices of the opened storey ${on} have no furniture: ${bare.slice(0, 6).join(' ')}`);
    return { tris: s.tris, calls: s.calls, problems: [...new Set([...off, ...(window.__PROBLEMS || []).map(p => String(p?.message || p).split('\n')[0].slice(0, 260))])], mb: +(performance.getEntriesByType('resource').reduce((n, r) => n + (r.encodedBodySize || 0), 0) / 1e6).toFixed(1) }; });
  const all = [...st.problems, ...P.notes].filter(p => !P.told?.has(p)); P.told = new Set([...(P.told || []), ...all]); P.notes.clear(); const bad = all.filter(p => spare(p) === null), also = [...new Set(all.map(spare).filter(Boolean)), ...(more.also || [])]; if (v.mean < 5) bad.push('the picture is black'); else if (v.spread < 4) bad.push('the picture is empty: one colour all over'); if (more.bad) bad.push(...more.bad);
  const e = { name, title, seconds: Math.round((Date.now() - t0) / 1000), tris: st.tris, calls: st.calls, mb: st.mb, ...v, bad, also }; list.push(e); console.log(`${clock()}  ${name.padEnd(24)} ${String(e.seconds).padStart(4)} s  ${bad.length ? bad.join(' | ').slice(0, 300) : 'fine'}${also.length ? `  (${also.join('; ').slice(0, 160)})` : ''}`); return e;
}
const failed = (name, title, t0, e) => { const bad = [String(e.message || e).split('\n')[0].slice(0, 300)]; list.push({ name, title, seconds: Math.round((Date.now() - t0) / 1000), bad }); console.log(`${clock()}  ${name.padEnd(24)} FAILED: ${bad[0]}`); };

// --- a computer: the full version, every picture from an address of its own, reproducible
async function desk() {
  const lang = a.lang || 'en', q = a.q || 'low', V = [[`desk_1_opening`, 'the first picture', start ? `shot=${start}` : ''], ...['front', 'rear', 'aerial_day', 'lobby'].filter(k => shots[k]?.eye && k !== start).map(k => [`desk_2_${k}`, shots[k].title_en || k, `shot=${k}`]), ...L.map(l => [`desk_3_${l.id}`, `floor ${l.id}, opened`, `level=${l.id}&cutaway=${l.id}&time=11`])];
  if (office) V.push(['desk_4_office_day', `office ${office.id} at noon`, `mode=office&level=${office.level}&office=${office.id}&time=12.5`], ['desk_4_office_night', `office ${office.id} in the evening`, `mode=office&level=${office.level}&office=${office.id}&time=20.5`]);
  for (const [name, title, params] of V) {
    const t0 = Date.now(), P = await open({ viewport: { width: 1280, height: 720 } });
    try { await P.go(`${params}&q=${q}&lang=${lang}&frames=6${a.params ? `&${a.params}` : ''}`); await ready(P, PATIENCE); await note(P, name, title, t0); } catch (e) { failed(name, title, t0, e); } finally { await P.done(); }
  }
}

// --- a phone: one visit, as the visitor's fingers would make it
async function phone() {
  const P = await open({ viewport: { width: 390, height: 780 }, isMobile: true, hasTouch: true, userAgent: 'Mozilla/5.0 (Linux; Android 16; Pixel 9) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Mobile Safari/537.36' }), at = f => P.frame.evaluate(f);
  /** until the camera stands still, nothing is loaded any more, nothing waits for its shader and the full picture is there (a moving view has fewer pixels: render/quick.js); drawn by a processor that takes its time */
  const rest = async (most = 90) => { const t = Date.now(); let calm = 0; while (calm < 4 && Date.now() - t < most * 1000) { await nap(350); calm = await at(() => { const c = window.__STATUS; return !c.nav?.moving && c.assets.pending === 0 && !(c.pipeline?.waiting > 0); }) ? calm + 1 : 0; }
    let full = false; for (let k = 0; k < 80 && !full; k++) { full = await at(() => { const p = window.__STATUS.pipeline?.pair; return !p || (p.kind === 'full' && p.mix >= 1 && p.motion.rest > 700); }); if (!full) await nap(500); }
    await nap(600); return calm < 4 ? [`still loading or moving after ${most} s: slow without a graphics card`] : full ? [] : ['not yet the full picture, but the one of a moving view: slow without a graphics card']; };
  let t0 = Date.now(), name = 'phone_1_opening', title = 'the first picture'; const act = (f, x) => P.frame.evaluate(`window.__STATUS.ui.act.${f}(${x === undefined ? '' : JSON.stringify(x)})`);
  try {
    await P.go(`lang=${a.lang || 'en'}${a.params ? `&${a.params}` : ''}`); await ready(P, PATIENCE); { const also = await rest(60); await note(P, name, title, t0, { also }); }
    for (const l of L) {
      t0 = Date.now(); [name, title] = [`phone_2_${l.id}`, `floor ${l.id}, opened`]; await act('floor', l.id); const also = await rest(), bad = [], n = await at(() => new Set([...document.querySelectorAll('.plan .of')].filter(e => e.getClientRects().length).map(e => e.dataset.id)).size), want = of(l.id).length;
      if (l.role === 'office' && n !== want) bad.push(`${n} of ${want} offices on the little plan`); await note(P, name, title, t0, { bad, also });
    }
    if (office) { t0 = Date.now(); [name, title] = ['phone_3_office', `inside office ${office.id}`]; await act('office', office.id); await rest(30); await act('enter', office.id); const also = await rest(), bad = []; if (await at(() => window.__STATUS.store.get('mode')) !== 'office') bad.push('the visitor did not get into the office'); await note(P, name, title, t0, { bad, also }); await act('leave'); await rest(30); }
    const T = a.tour === '0' ? null : await P.frame.evaluate(id => { const l = window.__STATUS.nav?.tours || [], t = l.find(x => x.id === id) || l[0]; return t && { id: t.id, name: t.name_en || t.id, steps: t.steps.map(s => s.title_en || '') }; }, a.tour || tours[0]?.id);
    if (T) {
      await act('tour', T.id); for (let i = 0; i < T.steps.length; i++) {
        t0 = Date.now(); [name, title] = [`phone_4_tour_${i + 1}`, `tour "${T.name}", ${i + 1}: ${T.steps[i]}`]; const seen = await P.frame.waitForFunction(i => { const t = window.__STATUS.nav.tour; return !t || t.index >= i && !t.moving; }, i, { timeout: 240000, polling: 250 }).then(() => at(() => !!window.__STATUS.nav.tour), () => false);
        if (!seen) { failed(name, title, t0, new Error('the tour did not get to this step')); break; } await nap(3500); await at(() => window.__STATUS.nav.pauseTour(true)); /* the camera glides on at every stop */ const also = await rest(60); await note(P, name, title, t0, { also }); if (i < T.steps.length - 1) await at(() => { const n = window.__STATUS.nav; n.pauseTour(false); n.nextStep(); });
      } await at(() => window.__STATUS.nav.stopTour?.());
    }
  } catch (e) { failed(name, title, t0, e); await P.page.screenshot({ path: path.join(OUT, `${name}.jpg`), type: 'jpeg', quality: 80 }).catch(() => 0); } finally { await P.done(); }
}

try { if (only.includes('desk')) await desk(); if (only.includes('phone')) await phone(); } finally { await browser.close(); server.close(); }
const mine = list.length; list.push(...before); list.sort((x, y) => (x.name < y.name ? -1 : 1)); const bad = list.filter(e => e.bad.length), esc = t => String(t).replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' })[c]), name = facts.name?.en || path.basename(ROOT);
fs.writeFileSync(path.join(OUT, 'visit.json'), `${JSON.stringify({ building: path.basename(ROOT), office: office?.id, pictures: list }, null, 1)}\n`);
fs.writeFileSync(path.join(OUT, 'index.html'), `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${esc(name)}: a visit</title>
<style>body{margin:24px;font:15px/1.45 system-ui,sans-serif;background:#14181f;color:#e8ecf2}h1{font-size:22px}main{display:grid;grid-template-columns:repeat(auto-fill,minmax(340px,1fr));gap:18px}figure{margin:0;background:#1d232d;border-radius:8px;overflow:hidden}img{display:block;width:100%;max-height:460px;object-fit:contain;background:#000}figcaption{padding:10px 12px}small{color:#9aa7b8}ul{margin:6px 0 0;padding-inline-start:18px;color:#ffb4a2}p.also{margin:6px 0 0;color:#9aa7b8;font-size:13px}</style>
<h1>${esc(name)}: a visit</h1><p>${list.length} pictures, ${bad.length ? `something is wrong in ${bad.length} of them` : 'nothing wrong that a program can see'}. Look at every one of them all the same.</p><main>
${list.map(e => `<figure><a href="${e.name}.jpg"><img src="${e.name}.jpg" alt="" loading="lazy"></a><figcaption><b>${esc(e.title)}</b><br><small>${e.name} · ${e.seconds} s${e.tris ? ` · ${(e.tris / 1e6).toFixed(1)} million triangles, ${e.calls} calls` : ''}</small>${e.bad.length ? `<ul>${e.bad.map(b => `<li>${esc(b)}</li>`).join('')}</ul>` : ''}${e.also?.length ? `<p class="also">${e.also.map(esc).join('<br>')}</p>` : ''}</figcaption></figure>`).join('\n')}
</main></html>\n`);
const now = bad.filter(e => !before.includes(e)); console.log(`${mine} pictures, ${now.length ? `something is wrong in ${now.length}: ${now.map(e => e.name).join(' ')}` : 'nothing wrong'}: ${path.join(OUT, 'index.html')}`); process.exit(now.length ? 1 : 0);
