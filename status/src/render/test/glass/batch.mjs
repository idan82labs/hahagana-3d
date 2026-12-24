// Pictures from few page loads. usage: node batch.mjs jobs.json   jobs: [{ q: 'time=19.3', w, h, files: { 'x.glb': path }, patch: { file: [[old, new]] }, eval, shots: [{ out, view | cam, look, fov, time, frames, … }] }]
// live mode: node batch.mjs --live dir [q] keeps one page open, runs dir/*.json (lists of shots, or { reload: n }) as they appear, answers in dir/*.log, ends after 60 s without work or when dir/stop appears
import fs from 'node:fs'; import path from 'node:path';
const live0 = process.argv[2] === '--live', firstJob = JSON.parse(fs.readFileSync(live0 ? path.join(process.argv[3], 'page.json') : process.argv[2], 'utf8')), over = (live0 ? firstJob : firstJob[0])?.overlay; if (over) process.env.STATUS_OVERLAY = over; // folders with drafts, see tools/serve.mjs
const { serve } = await import('../../../../tools/serve.mjs'), { launch, watch } = await import('../../../../tools/browser.mjs');
const { server, port } = await serve(0), b = await launch(), live = process.argv[2] === '--live' ? process.argv[3] : null; let code = 0;
async function open(j, log) {
  const p = await b.newPage({ viewport: { width: j.w || 640, height: j.h || 360 } }), t0 = Date.now(); watch(p, s => { if (!/404/.test(s)) log(s.slice(0, 1800)); });
  const files = j.files || {}; await p.route('**/__file/**', r => { const f = files[r.request().url().split('/__file/')[1]]; f ? r.fulfill({ path: f }) : r.fulfill({ status: 404 }); });
  for (const [k, list] of Object.entries(j.patch || {})) await p.route('**/status/' + k + '*', r => { let t = fs.readFileSync(path.resolve(import.meta.dirname, '../../../..', k), 'utf8'); for (const [a, b] of list) { if (!t.includes(a)) log('patch not found', k, a.slice(0, 60)); t = t.replace(a, b); } r.fulfill({ body: t, contentType: 'text/javascript' }); }); // try a change in somebody else's file
  if (j.rt) await p.route('**/src/rt/*.js', r => { const f = path.join(j.rt, path.basename(new URL(r.request().url()).pathname)); fs.existsSync(f) ? r.fulfill({ path: f, contentType: 'text/javascript' }) : r.continue(); });
  await p.goto(`http://127.0.0.1:${port}/status/src/render/test/glass/index.html?${j.q || ''}`, { waitUntil: 'load', timeout: 60000 }); await p.waitForFunction(() => window.__READY === true || window.__FATAL, null, { timeout: 1000 * (j.timeout || 400), polling: 200 });
  const f = await p.evaluate(() => window.__FATAL); if (f) throw new Error('FATAL ' + f); log(`# ${j.q || ''} ${((Date.now() - t0) / 1000).toFixed(1)}s`, JSON.stringify(await p.evaluate(() => window.__STATS))); return p;
}
async function shoot(p, s, log) {
  const t0 = Date.now(), r = await p.evaluate(o => window.__shot(o), s); if (s.w) await p.setViewportSize({ width: s.w, height: s.h }); if (s.out) { fs.mkdirSync(path.dirname(s.out), { recursive: true }); await p.screenshot({ path: s.out, timeout: 120000 }); }
  log(path.basename(s.out || '-'), `${((Date.now() - t0) / 1000).toFixed(1)}s`, JSON.stringify(r)); if (s.eval) log('eval', JSON.stringify(await p.evaluate(s.eval)));
}
try {
  if (live) {
    fs.mkdirSync(live, { recursive: true }); const first = JSON.parse(fs.readFileSync(path.join(live, 'page.json'), 'utf8')), all = path.join(live, 'page.log'), log = (...a) => fs.appendFileSync(all, a.join(' ') + '\n'); fs.writeFileSync(all, ''); let p = await open(first, log), last = Date.now(); fs.writeFileSync(path.join(live, 'ready'), ''); const done = new Set(), idle = +(first.idle || 60) * 1000;
    while (Date.now() - last < idle && !fs.existsSync(path.join(live, 'stop'))) {
      const f = fs.readdirSync(live).filter(f => /^\d+\.json$/.test(f) && !done.has(f)).sort((a, b) => parseInt(a) - parseInt(b))[0]; if (!f) { await new Promise(r => setTimeout(r, 150)); continue; }
      done.add(f); const out = [], l = (...a) => { out.push(a.join(' ')); }; try { const job = JSON.parse(fs.readFileSync(path.join(live, f), 'utf8')); p.removeAllListeners('console'); watch(p, s => l(s.slice(0, 1800))); if (job.page) { await p.close(); p = await open({ ...first, ...job.page }, l); } if (job.reload) l(await p.evaluate(v => window.__reload(v), job.reload)); for (const s of job.shots || (Array.isArray(job) ? job : [])) await shoot(p, s, l); } catch (e) { l('ERROR', String(e).slice(0, 1500)); }
      fs.writeFileSync(path.join(live, f.replace('.json', '.log')), out.join('\n') + '\n'); last = Date.now();
    }
    fs.rmSync(path.join(live, 'ready'), { force: true });
  } else for (const j of JSON.parse(fs.readFileSync(process.argv[2], 'utf8'))) { try { const p = await open(j, console.log); if (j.eval) console.log('eval', JSON.stringify(await p.evaluate(j.eval))); for (const s of j.shots || []) await shoot(p, s, console.log); await p.close(); } catch (e) { console.log('ERROR', String(e).slice(0, 1500)); code = 1; } }
} finally { await b.close(); server.close(); } process.exit(code);
