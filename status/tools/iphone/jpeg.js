// Safari on GitHub's virtual Macs shows an empty window, and every 2D canvas there hands out an empty picture ("data:,"). What the graphics card has drawn can be read back all the same: this turns the bytes into a JPEG without any canvas.
// Baseline JPEG, 4:4:4, standard Huffman tables. Used by perf.js, tour.js and the page of the path tracer (all with measure.mjs --spy jpeg.js,…).
(() => {
  const ZZ = [0, 1, 8, 16, 9, 2, 3, 10, 17, 24, 32, 25, 18, 11, 4, 5, 12, 19, 26, 33, 40, 48, 41, 34, 27, 20, 13, 6, 7, 14, 21, 28, 35, 42, 49, 56, 57, 50, 43, 36, 29, 22, 15, 23, 30, 37, 44, 51, 58, 59, 52, 45, 38, 31, 39, 46, 53, 60, 61, 54, 47, 55, 62, 63];
  const QY = [16, 11, 10, 16, 24, 40, 51, 61, 12, 12, 14, 19, 26, 58, 60, 55, 14, 13, 16, 24, 40, 57, 69, 56, 14, 17, 22, 29, 51, 87, 80, 62, 18, 22, 37, 56, 68, 109, 103, 77, 24, 35, 55, 64, 81, 104, 113, 92, 49, 64, 78, 87, 103, 121, 120, 101, 72, 92, 95, 98, 112, 100, 103, 99];
  const QC = [17, 18, 24, 47, 99, 99, 99, 99, 18, 21, 26, 66, 99, 99, 99, 99, 24, 26, 56, 99, 99, 99, 99, 99, 47, 66, 99, 99, 99, 99, 99, 99, ...Array(32).fill(99)];
  const DC = [[0, 1, 5, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0], [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]], DCC = [[0, 3, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0], DC[1]];
  const hex = s => s.match(/../g).map(x => parseInt(x, 16));
  const AC = [[0, 2, 1, 3, 3, 2, 4, 3, 5, 5, 4, 4, 0, 0, 1, 125], hex('01020300041105122131410613516107227114328191a1082342b1c11552d1f02433627282090a161718191a25262728292a3435363738393a434445464748494a535455565758595a636465666768696a737475767778797a838485868788898a92939495969798999aa2a3a4a5a6a7a8a9aab2b3b4b5b6b7b8b9bac2c3c4c5c6c7c8c9cad2d3d4d5d6d7d8d9dae1e2e3e4e5e6e7e8e9eaf1f2f3f4f5f6f7f8f9fa')];
  const ACC = [[0, 2, 1, 2, 4, 4, 3, 4, 7, 5, 4, 4, 0, 1, 2, 119], hex('000102031104052131061241510761711322328108144291a1b1c109233352f0156272d10a162434e125f11718191a262728292a35363738393a434445464748494a535455565758595a636465666768696a737475767778797a82838485868788898a92939495969798999aa2a3a4a5a6a7a8a9aab2b3b4b5b6b7b8b9bac2c3c4c5c6c7c8c9cad2d3d4d5d6d7d8d9dae2e3e4e5e6e7e8e9eaf2f3f4f5f6f7f8f9fa')];
  const codes = ([n, v]) => { const c = new Uint32Array(256), l = new Uint8Array(256); let k = 0, code = 0; for (let i = 0; i < 16; i++) { for (let j = 0; j < n[i]; j++) { c[v[k]] = code++; l[v[k++]] = i + 1; } code <<= 1; } return { c, l }; };
  const T = [codes(DC), codes(AC), codes(DCC), codes(ACC)], COS = new Float32Array(64); for (let u = 0; u < 8; u++) for (let x = 0; x < 8; x++) COS[u * 8 + x] = Math.cos((2 * x + 1) * u * Math.PI / 16) * (u ? .5 : Math.SQRT1_2 / 2);
  /** rgba: 4 bytes per pixel. flip: first row is the lowest one (gl.readPixels); bgra: order of the bytes; stride: bytes per row */
  self.jpeg = (rgba, w, h, quality = 80, { flip = false, bgra = false, stride = w * 4 } = {}) => {
    const s = quality < 50 ? 5000 / quality : 200 - 2 * quality, q = [QY, QC].map(t => t.map(v => Math.min(255, Math.max(1, Math.floor((v * s + 50) / 100))))); let out = new Uint8Array(1 << 18), n = 0;
    const need = k => { if (n + k > out.length) { const o = new Uint8Array(out.length * 2 + k); o.set(out); out = o; } }, b = (...v) => { need(v.length); for (const x of v) out[n++] = x; };
    b(0xff, 0xd8, 0xff, 0xe0, 0, 16, 74, 70, 73, 70, 0, 1, 1, 0, 0, 1, 0, 1, 0, 0); q.forEach((t, i) => b(0xff, 0xdb, 0, 67, i, ...ZZ.map(z => t[z]))); b(0xff, 0xc0, 0, 17, 8, h >> 8, h & 255, w >> 8, w & 255, 3, 1, 0x11, 0, 2, 0x11, 1, 3, 0x11, 1);
    for (const [id, [c, v]] of [[0, DC], [0x10, AC], [1, DCC], [0x11, ACC]]) b(0xff, 0xc4, 0, 19 + v.length, id, ...c, ...v); b(0xff, 0xda, 0, 12, 3, 1, 0, 2, 0x11, 3, 0x11, 0, 63, 0);
    let acc = 0, bits = 0; const put = (code, len) => { for (let i = len - 1; i >= 0; i--) { acc = acc << 1 | (code >> i & 1); if (++bits === 8) { need(2); out[n++] = acc; if (acc === 255) out[n++] = 0; acc = 0; bits = 0; } } };
    const last = [0, 0, 0], P = [0, 1, 2].map(() => new Float32Array(64)), m = new Float32Array(64), z = new Int32Array(64), R = bgra ? 2 : 0, B = 2 - R;
    const value = (v, tab, run) => { const a = Math.abs(v), len = a ? 32 - Math.clz32(a) : 0, k = run << 4 | len; put(tab.c[k], tab.l[k]); if (len) put(v < 0 ? v + (1 << len) - 1 : v, len); };
    for (let by = 0; by < h; by += 8) for (let bx = 0; bx < w; bx += 8) {
      for (let y = 0; y < 8; y++) { const yy = Math.min(by + y, h - 1), row = (flip ? h - 1 - yy : yy) * stride; for (let x = 0; x < 8; x++) { const i = row + Math.min(bx + x, w - 1) * 4, r = rgba[i + R], g = rgba[i + 1], l = rgba[i + B], k = y * 8 + x; P[0][k] = .299 * r + .587 * g + .114 * l - 128; P[1][k] = -.168736 * r - .331264 * g + .5 * l; P[2][k] = .5 * r - .418688 * g - .081312 * l; } }
      for (let c = 0; c < 3; c++) {
        const p = P[c], t = q[c ? 1 : 0], dc = T[c ? 2 : 0], ac = T[c ? 3 : 1]; for (let y = 0; y < 8; y++) for (let u = 0; u < 8; u++) { let v = 0; for (let x = 0; x < 8; x++) v += p[y * 8 + x] * COS[u * 8 + x]; m[y * 8 + u] = v; }
        for (let k = 0; k < 64; k++) { const o = ZZ[k], u = o >> 3, x = o & 7; let v = 0; for (let y = 0; y < 8; y++) v += m[y * 8 + x] * COS[u * 8 + y]; z[k] = Math.round(v / t[o]); }
        value(z[0] - last[c], dc, 0); last[c] = z[0]; let run = 0, end = 63; while (end && !z[end]) end--; for (let k = 1; k <= end; k++) { if (!z[k]) { run++; continue; } while (run > 15) { put(ac.c[0xf0], ac.l[0xf0]); run -= 16; } value(z[k], ac, run); run = 0; } if (end < 63) put(ac.c[0], ac.l[0]);
      }
    }
    if (bits) put((1 << (8 - bits)) - 1, 8 - bits); b(0xff, 0xd9); return out.slice(0, n);
  };
  /** half, a third … of the size, mean of each block */
  self.shrink = (a, w, h, k, stride = w * 4) => { if (k < 2) return { a, w, h, stride }; const W = Math.floor(w / k), H = Math.floor(h / k), o = new Uint8Array(W * H * 4), d = 1 / (k * k); for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) for (let c = 0; c < 4; c++) { let v = 0; for (let j = 0; j < k; j++) for (let i = 0; i < k; i++) v += a[(y * k + j) * stride + (x * k + i) * 4 + c]; o[(y * W + x) * 4 + c] = v * d + .5; } return { a: o, w: W, h: H, stride: W * 4 }; };
  /** the picture of the app as it is now, posted under `name`: drawn once more and read back from the card, with WebGPU and with WebGL. most: rows of the picture that is sent */
  self.shot = async (c, name, most = 1100, quality = 82) => {
    const P = c.pipeline, wg = c.wg, held = P.hold, gl = c.renderer.getContext(); let p; if (wg) await wg.layer.test.picture(true); P.hold = false; P.render(1 / 60, c); P.hold = held;
    if (wg) p = await wg.layer.test.picture(); else { const w = c.canvas.width, h = c.canvas.height, data = new Uint8Array(w * h * 4); gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, data); p = { data, w, h, stride: w * 4, flip: true }; }
    const s = shrink(p.data, p.w, p.h, Math.max(1, Math.ceil(p.h / most)), p.stride), j = jpeg(s.a, s.w, s.h, quality, { stride: s.stride, bgra: p.bgra, flip: p.flip }); await fetch('/picture', { method: 'POST', body: JSON.stringify({ name, jpeg: dataUrl(j) }) }).catch(() => {}); return { w: s.w, h: s.h, bytes: j.length };
  };
  self.dataUrl = u8 => { let s = ''; for (let i = 0; i < u8.length; i += 32768) s += String.fromCharCode(...u8.subarray(i, i + 32768)); return 'data:image/jpeg;base64,' + btoa(s); };
})();
