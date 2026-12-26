// Will it run on real graphics cards? The software renderer used for tests allows more than most of them. This check opens the app, collects every shader
// program it links and compares it with the limits that hold everywhere (Windows/D3D11, macOS/Metal, iOS, Android): 16 textures per fragment stage, 16 per
// vertex stage, 32 together, 16 attributes, uniform and varying budgets. It also records texture sizes, layers and formats, and draws a list of what is used.
// usage: node tools/limits.mjs [--dir DIR (default: this folder)] [--path index.html] [--params "q=high&time=19.4"] [--out report.json] [--wait 15]
import path from 'node:path'; import fs from 'node:fs'; import { fileURLToPath } from 'node:url';
import { launch, watch, args } from './browser.mjs'; import { serve } from './serve.mjs';
const A = args(), root = path.resolve(A.dir || path.join(path.dirname(fileURLToPath(import.meta.url)), '../..')), page0 = A.path || (A.dir ? 'index.html' : 'status/index.html');
const { server, port } = await serve(0, { root }), b = await launch(); let bad = 0;
try {
  const p = await b.newPage({ viewport: { width: 480, height: 270 } }); watch(p, s => { if (!/404|requestfailed|dynamically/.test(s)) console.log(s.slice(0, 300)); });
  await p.addInitScript(() => {
    const P = (window.__PROG = new Map()), T = (window.__TEX = new Map()), W = WebGL2RenderingContext.prototype, src = new WeakMap(), sh = new WeakMap(), bound = {};
    const wrap = (k, f) => { const o = W[k]; W[k] = function (...a) { const r = o.apply(this, a); try { f.call(this, a, r); } catch { } return r; }; };
    wrap('shaderSource', ([s, t]) => src.set(s, t)); wrap('attachShader', ([g, s]) => { const l = sh.get(g) || []; l.push(src.get(s) || ''); sh.set(g, l); });
    wrap('linkProgram', function ([g]) { P.set(g, this); }); let unit = 0; wrap('activeTexture', ([u]) => { unit = u; }); wrap('bindTexture', ([t, x]) => { bound[unit + '|' + t] = x; });
    const face = t => (t >= 0x8515 && t <= 0x851a ? 0x8513 : t), note = (t, o) => { const x = bound[unit + '|' + face(t)]; if (x) T.set(x, { ...(T.get(x) || {}), ...o, target: face(t) }); };
    wrap('texStorage2D', ([t, l, f, w, h]) => note(t, { l, f, w, h, d: 1 })); wrap('texStorage3D', ([t, l, f, w, h, d]) => note(t, { l, f, w, h, d })); wrap('texImage2D', (a) => { if (a[1] === 0 && a.length >= 9) note(a[0], { l: 1, f: a[2], w: a[3], h: a[4], d: 1 }); }); wrap('texImage3D', (a) => { if (a[1] === 0) note(a[0], { l: 1, f: a[2], w: a[3], h: a[4], d: a[5] }); });
    window.__LIMITS = () => {
      const S = new Set([0x8B5E, 0x8B5F, 0x8B60, 0x8B62, 0x8DC1, 0x8DC4, 0x8DC5, 0x8DCA, 0x8DCB, 0x8DCC, 0x8DCF, 0x8DD2, 0x8DD3, 0x8DD4, 0x8DD7]), out = [];
      const vecs = { 0x1406: 1, 0x8B50: 1, 0x8B51: 1, 0x8B52: 1, 0x1404: 1, 0x8B53: 1, 0x8B54: 1, 0x8B55: 1, 0x8B5A: 2, 0x8B5B: 3, 0x8B5C: 4 };
      for (const [g, gl] of P) {
        if (!gl.isProgram(g)) continue; const [a = '', c = ''] = sh.get(g) || [], fs = /gl_Position/.test(a) ? c : a, vs = fs === a ? c : a, name = (fs.match(/#define SHADER_NAME (\S+)/) || [])[1] || '?';
        if (!gl.getProgramParameter(g, gl.LINK_STATUS)) { out.push({ name, failed: (gl.getProgramInfoLog(g) || '').slice(0, 300) }); continue; }
        const n = gl.getProgramParameter(g, gl.ACTIVE_UNIFORMS); let sf = 0, sv = 0, uf = 0, uv = 0; const names = [];
        for (let i = 0; i < n; i++) { const u = gl.getActiveUniform(g, i), id = u.name.replace(/\[0\]$/, ''), re = new RegExp('\\b' + id.split('.')[0] + '\\b', 'g'), inF = (fs.match(re) || []).length > 1, inV = (vs.match(re) || []).length > 1;
          if (S.has(u.type)) { if (inF || !inV) { sf += u.size; names.push(id); } if (inV) sv += u.size; } else { const k = (vecs[u.type] || 1) * u.size; if (inF) uf += k; if (inV) uv += k; } }
        const vary = new Set([...fs.matchAll(/^\s*(?:flat\s+|smooth\s+|centroid\s+)*in\s+(?:(?:highp|mediump|lowp)\s+)?(\w+)\s+([^;]+);/gm)].flatMap(m => m[2].split(',').map(q => `${m[1]} ${q.trim()}`)));
        out.push({ name, sf, sv, uf, uv, attr: gl.getProgramParameter(g, gl.ACTIVE_ATTRIBUTES), vary: vary.size, len: fs.length, names });
      }
      const gl = [...P.values()][0], q = k => gl.getParameter(gl[k]);
      return { out, here: { units: q('MAX_TEXTURE_IMAGE_UNITS'), combined: q('MAX_COMBINED_TEXTURE_IMAGE_UNITS'), fvec: q('MAX_FRAGMENT_UNIFORM_VECTORS'), varying: q('MAX_VARYING_VECTORS'), size: q('MAX_TEXTURE_SIZE'), layers: q('MAX_ARRAY_TEXTURE_LAYERS') }, tex: [...T].filter(([x]) => gl.isTexture(x)).map(([, t]) => t), ext: gl.getSupportedExtensions() };
    };
  });
  await p.goto(`http://127.0.0.1:${port}/${page0}?${/lean=/.test(A.params || '') ? '' : 'lean=0&' /* or this browser, which has no graphics card, would get the fast version */}${A.params || ''}`, { waitUntil: 'load', timeout: 60000 }); await p.waitForFunction(() => window.__READY === true || window.__FATAL, null, { timeout: 600000, polling: 500 });
  await p.waitForTimeout((+A.wait || 15) * 1000); const r = await p.evaluate(() => window.__LIMITS());
  const L = { sf: 16, sv: 16, attr: 16, uf: 224, uv: 256, vary: 15 }, hard = { sf: 16, sv: 16, attr: 16, uf: 1024, uv: 1024, vary: 30 }, rows = r.out.sort((a, b) => (b.sf || 99) - (a.sf || 99));
  console.log('this renderer allows', JSON.stringify(r.here)); console.log(`${rows.length} programs`);
  for (const q of rows) { const over = q.failed ? ['DOES NOT LINK ' + q.failed] : [...Object.keys(hard).filter(k => q[k] > hard[k]).map(k => `${k} ${q[k]} > ${hard[k]}`), ...(q.sf + q.sv > 32 ? ['more than 32 textures together'] : [])], warn = q.failed ? [] : Object.keys(L).filter(k => q[k] > L[k] && q[k] <= hard[k]); if (over.length) bad++;
    if (over.length || warn.length || q.sf > 11) console.log(over.length ? 'FAIL' : warn.length ? 'phone?' : 'ok', q.name, `fragment textures ${q.sf}, vertex textures ${q.sv}, attributes ${q.attr}, uniform vectors ${q.uf}/${q.uv}, varyings ${q.vary}`, over.join('; '), over.length || q.sf > 13 ? '[' + q.names?.join(' ') + ']' : ''); }
  const big = r.tex.filter(t => t.w > 4096 || t.h > 4096 || t.d > 256), mb = r.tex.reduce((s, t) => s + bytes(t), 0) / 1e6; console.log(`${r.tex.length} textures, about ${mb.toFixed(0)} MB on the card (uncompressed fallback formats of this machine counted as they are)`); for (const t of r.tex.sort((a, b) => bytes(b) - bytes(a)).slice(0, 14)) console.log('  ', `${t.w}x${t.h}x${t.d}`, 'mips', t.l, 'format 0x' + (t.f || 0).toString(16), (bytes(t) / 1e6).toFixed(1) + ' MB'); if (big.length) console.log('larger than 4096 or more than 256 layers:', big.map(t => `${t.w}x${t.h}x${t.d}`).join(' '));
  if (A.out) fs.writeFileSync(A.out, JSON.stringify(r, null, 1)); console.log(bad ? `${bad} programs break a hard limit` : 'all programs inside the hard limits');
} finally { await b.close(); server.close(); }
function bytes(t) { const k = { 0x8058: 4, 0x8C43: 4, 0x881A: 8, 0x8814: 16, 0x822F: 4, 0x8230: 8, 0x822D: 2, 0x822E: 4, 0x8229: 1, 0x822B: 2, 0x8C3A: 4, 0x8CAC: 4, 0x81A6: 4, 0x81A5: 2, 0x9278: 1, 0x9279: 1, 0x93B0: 1, 0x93D0: 1, 0x8E8C: 1, 0x8E8D: 1, 0x9274: .5, 0x9275: .5, 0x83F3: 1, 0x83F0: .5, 0x8C4F: 1, 0x8C4C: .5 }[t.f] || 4; return (t.w || 0) * (t.h || 0) * (t.d || 1) * k * (t.target === 0x8513 ? 6 : 1) * (t.l > 1 ? 1.33 : 1); }
process.exit(bad ? 1 : 0);
