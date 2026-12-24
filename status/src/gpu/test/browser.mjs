// Small headless Chromium with WebGPU in software; one page, closed at the end. `mem`: names under /mem/ -> buffers that the page can fetch
import { createRequire } from 'node:module'; import http from 'node:http'; import { readFile } from 'node:fs/promises'; import { extname, join, normalize } from 'node:path';
const { chromium } = createRequire('/home/user/')('playwright');
const types = { '.js': 'text/javascript', '.mjs': 'text/javascript', '.wasm': 'application/wasm', '.json': 'application/json', '.html': 'text/html', '.png': 'image/png' };
export async function open(roots = {}, { log = true } = {}) { // roots: { '/prefix/': '/folder/' }
  const mem = new Map(), srv = http.createServer(async (q, r) => {
    const u = decodeURIComponent(q.url.split('?')[0]);
    if (u === '/') { r.setHeader('content-type', 'text/html'); return r.end('<canvas></canvas>'); }
    if (u.startsWith('/mem/')) { const b = mem.get(u.slice(5)); r.statusCode = b ? 200 : 404; return r.end(b); }
    for (const [p, dir] of Object.entries(roots)) if (u.startsWith(p)) { try { const f = join(dir, normalize(u.slice(p.length))); const d = await readFile(f); r.setHeader('content-type', types[extname(f)] || 'application/octet-stream'); return r.end(d); } catch { break; } }
    r.statusCode = 404; r.end('no');
  }).listen(0);
  const b = await chromium.launch({ args: ['--enable-unsafe-webgpu', '--use-webgpu-adapter=swiftshader', '--js-flags=--max-old-space-size=1024'] });
  const page = await b.newPage(); page.on('pageerror', e => console.log('PAGE', String(e.stack || e).slice(0, 1500))); if (log) page.on('console', m => console.log('>', m.text().slice(0, 3000)));
  await page.goto(`http://localhost:${srv.address().port}/`);
  return { page, mem, close: async () => { await b.close().catch(() => {}); srv.close(); } };
}
