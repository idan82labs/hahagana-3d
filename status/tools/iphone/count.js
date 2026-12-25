// Goes into the page before everything else (measure.mjs): adds up what the page asks of the graphics card, tells the server every second, and carries out the steps the server names.
(() => {
  const G = window.__GPU = { live: 0, peak: 0, sent: 0, tex: new Map(), buf: new Map(), rb: new Map() }, P = WebGL2RenderingContext.prototype, V = self => self.__v ||= { t: {}, b: {}, unit: 0, r: null };
  const BPP = { 0x8058: 4, 0x8C43: 4, 0x881A: 8, 0x8814: 16, 0x822D: 2, 0x822F: 4, 0x822E: 4, 0x8230: 8, 0x8229: 1, 0x822B: 2, 0x8C3A: 4, 0x8C3D: 4, 0x81A6: 4, 0x81A5: 2, 0x88F0: 4, 0x8CAC: 4, 0x8CAD: 8, 0x8236: 4, 0x93B0: 1, 0x93D0: 1, 0x93B4: 16 / 36, 0x93D4: 16 / 36, 0x93B7: .25, 0x93D7: .25, 0x9278: 1, 0x9279: 1, 0x9274: .5, 0x9275: .5, 0x9270: .5, 0x9272: 1 };
  const put = (M, k, n, name) => { const o = M.get(k); G.live += n - (o?.n || 0); if (G.live > G.peak) G.peak = G.live; if (n) M.set(k, { n, name: name || o?.name || '?' }); else M.delete(k); };
  const hook = (n, f) => { const o = P[n]; if (o) P[n] = function (...a) { const r = o.apply(this, a); try { f.call(this, V(this), ...a); } catch { /* counting must never disturb */ } return r; }; };
  const key = t => (t >= 0x8515 && t <= 0x851A ? 0x8513 : t), vol = (w, h, d, l, k3) => { let s = 0; for (let i = 0; i < l; i++) s += Math.max(1, w >> i) * Math.max(1, h >> i) * (k3 ? Math.max(1, d >> i) : d); return s; };
  hook('activeTexture', function (v, u) { v.unit = u; }); hook('bindTexture', function (v, t, x) { v.t[v.unit + ':' + t] = x; });
  hook('texStorage2D', function (v, t, l, f, w, h) { put(G.tex, v.t[v.unit + ':' + t], vol(w, h, t === 0x8513 ? 6 : 1, l) * (BPP[f] ?? 4), `${w}x${h}${t === 0x8513 ? 'x6' : ''} f${f.toString(16)}`); });
  hook('texStorage3D', function (v, t, l, f, w, h, d) { put(G.tex, v.t[v.unit + ':' + t], vol(w, h, d, l, t === 0x806F) * (BPP[f] ?? 4), `${w}x${h}x${d} f${f.toString(16)}`); });
  hook('texImage2D', function (v, t, l, f, w, h) { if (l || typeof h !== 'number') return; put(G.tex, v.t[v.unit + ':' + key(t)], w * h * (t >= 0x8515 && t <= 0x851A ? 6 : 1) * (BPP[f] ?? 4), `${w}x${h} f${f.toString(16)}`); });
  hook('texImage3D', function (v, t, l, f, w, h, d) { if (!l) put(G.tex, v.t[v.unit + ':' + t], w * h * d * (BPP[f] ?? 4), `${w}x${h}x${d} f${f.toString(16)}`); });
  hook('generateMipmap', function (v, t) { const k = v.t[v.unit + ':' + t], o = G.tex.get(k); if (o && !o.m) { put(G.tex, k, o.n * 4 / 3); G.tex.get(k).m = 1; } });
  hook('bindBuffer', function (v, t, x) { v.b[t] = x; }); hook('bufferData', function (v, t, d) { const n = typeof d === 'number' ? d : d?.byteLength || 0; if (typeof d !== 'number') G.sent += n; put(G.buf, v.b[t], n, 'buffer'); });
  hook('bufferSubData', function (v, t, o, d) { G.sent += d?.byteLength || 0; }); for (const n of ['texSubImage2D', 'texSubImage3D', 'compressedTexSubImage2D', 'compressedTexSubImage3D']) hook(n, function (v, ...a) { for (const x of a) if (ArrayBuffer.isView(x)) G.sent += x.byteLength; });
  hook('bindRenderbuffer', function (v, t, x) { v.r = x; }); hook('renderbufferStorage', function (v, t, f, w, h) { put(G.rb, v.r, w * h * (BPP[f] ?? 4), `${w}x${h}`); });
  hook('deleteTexture', function (v, x) { if (G.tex.has(x)) put(G.tex, x, 0); }); hook('deleteBuffer', function (v, x) { if (G.buf.has(x)) put(G.buf, x, 0); }); hook('deleteRenderbuffer', function (v, x) { if (G.rb.has(x)) put(G.rb, x, 0); });
  G.programs = 0; hook('linkProgram', function () { G.programs++; });
  const MB = n => Math.round(n / 1e6), sum = M => { let s = 0; for (const o of M.values()) s += o.n; return s; }; let step = 0, lost = 0; const errors = [];
  addEventListener('error', e => errors.push(String(e.message).slice(0, 200))); addEventListener('unhandledrejection', e => errors.push(String(e.reason).slice(0, 200))); addEventListener('webglcontextlost', () => lost++, true);
  const tell = async () => {
    const S = window.__STATUS, c = document.querySelector('canvas'); try {
      const r = await fetch('/log', { method: 'POST', body: JSON.stringify({ t: Math.round(performance.now() / 100) / 10, graphics: MB(G.live), top: MB(G.peak), textures: MB(sum(G.tex)), buffers: MB(sum(G.buf)), sent: MB(G.sent), programs: G.programs, tier: S?.quality?.name, canvas: c && c.width + 'x' + c.height, dpr: devicePixelRatio, ready: !!window.__READY, open: S?.assets?.waiting?.length, still: S?.pipeline?.stats?.still, lost, step, errors: errors.splice(0), problems: window.__PROBLEMS?.length }) });
      const q = await r.json(); if (q.js) { step = q.step; try { (0, eval)(q.js); } catch (e) { errors.push('step ' + q.step + ': ' + e.message); } } if (q.list) fetch('/list', { method: 'POST', body: JSON.stringify([...G.tex.values()].concat([...G.rb.values()]).reduce((A, o) => { const k = o.name; A[k] = (A[k] || 0) + o.n; return A; }, {})) });
    } catch { /* the server is gone */ } setTimeout(tell, 1000); };
  addEventListener('DOMContentLoaded', () => setTimeout(tell, 200));
})();
