// One page, many pictures. usage: tools/heavy node src/render/test/rtfx/live.mjs dir   dir/page.json: { q: 'scene=street&wet=1', w, h, idle: seconds, app: true = the real page with its query, step: file with extra page functions }
// Then put dir/1.json, 2.json … there: { reload: n } or { shots: [{ out, … see lab.js }], eval: 'code' }; answers in dir/n.log. Ends when dir/stop appears or after `idle` seconds without work. Drafts: STATUS_OVERLAY (tools/serve.mjs).
import fs from 'node:fs'; import path from 'node:path'; import { serve } from '../../../../tools/serve.mjs'; import { launch, watch } from '../../../../tools/browser.mjs';
const dir = process.argv[2], read = f => JSON.parse(fs.readFileSync(path.join(dir, f), 'utf8')), first = read('page.json'), { server, port } = await serve(0), b = await launch(), log = path.join(dir, 'page.log'), done = new Set(); fs.writeFileSync(log, '');
let p, sink; async function open(j) {
  p = await b.newPage({ viewport: { width: j.w || 480, height: j.h || 270 } }); const t0 = Date.now(); watch(p, s => { if (!/404/.test(s)) sink(s.slice(0, 2500)); }); await p.goto(`http://127.0.0.1:${port}/status/${j.app ? 'index.html' : 'src/render/test/rtfx/index.html'}?${j.q || ''}`, { waitUntil: 'load', timeout: 120000 });
  await p.waitForFunction(() => window.__READY === true || window.__FATAL, null, { timeout: 1000 * (j.timeout || 500), polling: 200 }); if (j.step) await p.addScriptTag({ path: j.step }); const f = await p.evaluate(() => window.__FATAL); sink(`# ${j.q || ''} ${((Date.now() - t0) / 1000).toFixed(1)}s ${f ? 'FATAL ' + f : JSON.stringify(await p.evaluate(() => window.__STATS))}`);
}
try {
  sink = s => fs.appendFileSync(log, s + '\n'); await open(first); fs.writeFileSync(path.join(dir, 'ready'), ''); let last = Date.now();
  while (Date.now() - last < 1000 * (first.idle || 240) && !fs.existsSync(path.join(dir, 'stop'))) {
    const f = fs.readdirSync(dir).filter(f => /^\d+\.json$/.test(f) && !done.has(f)).sort((a, b) => parseInt(a) - parseInt(b))[0]; if (!f) { await new Promise(r => setTimeout(r, 150)); continue; }
    done.add(f); const out = []; sink = s => out.push(s); try { const j = read(f); if (j.page) { await p.close(); await open({ ...first, ...j.page }); } if (j.reload) sink(await p.evaluate(v => window.__reload(v), j.reload));
      for (const s of j.shots || []) { const t0 = Date.now(), r = await p.evaluate(o => window.__shot(o), s); if (s.out) { fs.mkdirSync(path.dirname(s.out), { recursive: true }); await p.screenshot({ path: s.out, timeout: 180000 }); } sink(`${path.basename(s.out || '-')} ${((Date.now() - t0) / 1000).toFixed(1)}s ${JSON.stringify(r)}`); if (s.dump) fs.writeFileSync(s.dump, Buffer.from(await p.evaluate(() => window.__dump()), 'base64')); if (s.eval) sink('eval ' + JSON.stringify(await p.evaluate(s.eval))); }
      if (j.eval) sink('eval ' + JSON.stringify(await p.evaluate(j.eval))); } catch (e) { sink('ERROR ' + String(e).slice(0, 2500)); }
    fs.writeFileSync(path.join(dir, f.replace('.json', '.part')), out.join('\n') + '\n'); fs.renameSync(path.join(dir, f.replace('.json', '.part')), path.join(dir, f.replace('.json', '.log'))); last = Date.now();
  }
} catch (e) { fs.appendFileSync(log, 'ERROR ' + String(e).slice(0, 2500) + '\n'); } finally { fs.rmSync(path.join(dir, 'ready'), { force: true }); await b.close(); server.close(); } process.exit(0);
