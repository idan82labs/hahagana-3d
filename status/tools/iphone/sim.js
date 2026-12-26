// Goes into the page before the other scripts, for Apple's simulator only (window.__SIM, set by measure.mjs): there a compressed picture that comes straight out of the page's memory ends the graphics process (ANGLE reads behind its end, TextureMtl.mm, setPerSliceSubImage). Out of a
// buffer it arrives in one piece. Real phones and Macs do not have that fault.
(() => { const P = WebGL2RenderingContext.prototype;
  const raw = { bind: P.bindBuffer, data: P.bufferData }; for (const [n, i] of [['compressedTexSubImage2D', 7], ['compressedTexSubImage3D', 9]]) { const o = P[n]; P[n] = function (...a) { let d = a[i]; if (!window.__SIM || !ArrayBuffer.isView(d)) return o.apply(this, a);
    const from = a[i + 1] || 0, count = a[i + 2] || 0; if (from || count) d = d.subarray(from, count ? from + count : undefined); const was = this.getParameter(0x88EF), b = this.createBuffer(); raw.bind.call(this, 0x88EC, b); raw.data.call(this, 0x88EC, d, 0x88E0); o.call(this, ...a.slice(0, i), d.byteLength, 0); raw.bind.call(this, 0x88EC, was); this.deleteBuffer(b); }; }
})();
