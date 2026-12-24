// Many pictures from few page loads. usage: node batch.mjs jobs.json   jobs: [{ page: 'index.html', q: 'scene=office', w, h, eval, shots: [{ out, cam, look, fov, time, wet, ev, frames, js }] }]
// jobs with run: [script, ...arguments] start these programs one after the other instead (their page takes this job's place in the queue)
// root (first job): serve another copy of the project; once: name of a directory that is made when the job starts, the job is skipped when it exists (several waiting batches, one of them does it)
import { serve } from '../../../../tools/serve.mjs'; import { launch, watch } from '../../../../tools/browser.mjs'; import fs from 'node:fs'; import path from 'node:path'; import { spawnSync } from 'node:child_process';
const jobs = JSON.parse(fs.readFileSync(process.argv[2], 'utf8')); if (jobs[0].run) { for (const j of jobs) spawnSync(process.execPath, j.run, { stdio: 'inherit', timeout: 1000 * (j.timeout || 600) }); process.exit(0); }
const { server, port } = await serve(0, jobs[0].root ? { root: jobs[0].root } : {}), b = await launch(); let code = 0;
for (const j of jobs) {
  if (j.once) try { fs.mkdirSync(j.once); } catch { console.log('done elsewhere', j.once); continue; }
  const p = await b.newPage({ viewport: { width: j.w || 960, height: j.h || 540 } }), t0 = Date.now(), T = () => `${((Date.now() - t0) / 1000).toFixed(1)}s`; watch(p, s => { if (!/404|glass\.js/.test(s)) console.log(s.slice(0, 1800)); });
  try {
    await p.goto(`http://127.0.0.1:${port}/status/src/render/test/mat/${j.page || 'index.html'}?${j.q || ''}`, { waitUntil: 'load', timeout: 60000 }); await p.waitForFunction(() => window.__READY === true || window.__FATAL, null, { timeout: 1000 * (j.timeout || 240), polling: 200 });
    const f = await p.evaluate(() => window.__FATAL); if (f) { console.log('FATAL', f); code = 1; await p.close(); continue; } console.log(`# ${j.q} ${T()}`, JSON.stringify(await p.evaluate(() => window.__STATS))); if (j.eval) console.log('eval', JSON.stringify(await p.evaluate(j.eval)));
    for (const s of j.shots || []) { const r = s.cam || s.js || s.time !== undefined ? await p.evaluate(o => window.__shot(o), s) : null; if (s.w) await p.setViewportSize({ width: s.w, height: s.h }); fs.mkdirSync(path.dirname(s.out), { recursive: true }); await p.screenshot({ path: s.out, timeout: 120000 }); console.log(path.basename(s.out), T(), JSON.stringify(r)); if (s.eval) console.log('eval', JSON.stringify(await p.evaluate(s.eval))); }
  } catch (e) { console.log('ERROR', String(e).slice(0, 1200)); code = 1; } await p.close();
}
await b.close(); server.close(); process.exit(code);
