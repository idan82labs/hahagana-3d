// Static file server for the repo root. usage: node status/tools/serve.mjs [port] [--coi]
import http from 'node:http'; import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath } from 'node:url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const MIME = { html: 'text/html; charset=utf-8', js: 'text/javascript', mjs: 'text/javascript', css: 'text/css', json: 'application/json', wasm: 'application/wasm', glb: 'model/gltf-binary', ktx2: 'image/ktx2', bin: 'application/octet-stream', png: 'image/png', jpg: 'image/jpeg', webp: 'image/webp', svg: 'image/svg+xml', woff2: 'font/woff2' };
export function serve(port = 0, { coi = false } = {}) {
  const s = http.createServer((q, r) => {
    let f = path.join(ROOT, decodeURIComponent(new URL(q.url, 'http://x').pathname));
    if (!f.startsWith(ROOT) || f.includes('/.git')) { r.writeHead(403).end(); return; }
    if (fs.existsSync(f) && fs.statSync(f).isDirectory()) f = path.join(f, 'index.html');
    if (!fs.existsSync(f)) { r.writeHead(404).end('404'); return; }
    const h = { 'Content-Type': MIME[f.split('.').pop()] || 'application/octet-stream', 'Cache-Control': 'no-store', 'Content-Length': fs.statSync(f).size };
    if (coi) { h['Cross-Origin-Opener-Policy'] = 'same-origin'; h['Cross-Origin-Embedder-Policy'] = 'require-corp'; }
    r.writeHead(200, h); fs.createReadStream(f).pipe(r);
  });
  return new Promise(ok => s.listen(port, '127.0.0.1', () => ok({ server: s, port: s.address().port })));
}
if (process.argv[1] === fileURLToPath(import.meta.url)) serve(+process.argv[2] || 8080, { coi: process.argv.includes('--coi') }).then(x => console.log(`http://127.0.0.1:${x.port}/status/`));
