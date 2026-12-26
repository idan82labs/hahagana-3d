// The picture on the screen as a PNG file, without asking the browser for a copy of the 3D canvas. canvas.toBlob gave Safari on a virtual Mac nothing, and once it waited 15 seconds, after which Safari dropped the 3D view (tools/iphone, round 23).
// Here the frame is drawn once more, its bytes come back from the graphics card, and the file is packed in the page. Tested by ./test/picture.mjs.

const TABLE = Uint32Array.from({ length: 256 }, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xEDB88320 ^ n >>> 1 : n >>> 1; return n >>> 0; });
const crc = (...parts) => { let c = -1; for (const p of parts) for (let i = 0; i < p.length; i++) c = TABLE[(c ^ p[i]) & 255] ^ c >>> 8; return (c ^ -1) >>> 0; };
const four = v => Uint8Array.of(v >>> 24, v >>> 16 & 255, v >>> 8 & 255, v & 255), chunk = (name, data) => { const n = Uint8Array.from(name, c => c.charCodeAt(0)); return [four(data.length), n, data, four(crc(n, data))]; };

/** rows for a PNG, three bytes per pixel, each row as the difference to what its neighbours foretell (filter 4, "Paeth"): photographs get about a third smaller by it. flip: the first row of `data` is the lowest one */
export function rows({ data, w, h, stride = w * 4, bgra = false, flip = false }) {
  const out = new Uint8Array((w * 3 + 1) * h), R = bgra ? 2 : 0, order = [R, 1, 2 - R]; let o = 0;
  for (let y = 0; y < h; y++) {
    const at = (flip ? h - 1 - y : y) * stride, up = y ? (flip ? at + stride : at - stride) : -1; out[o++] = 4;
    for (let x = 0; x < w; x++) for (let k = 0; k < 3; k++) {
      const i = x * 4 + order[k], v = data[at + i], a = x ? data[at + i - 4] : 0, b = up < 0 ? 0 : data[up + i], c = x && up >= 0 ? data[up + i - 4] : 0, p = a + b - c, pa = Math.abs(p - a), pb = Math.abs(p - b), pc = Math.abs(p - c);
      out[o++] = v - (pa <= pb && pa <= pc ? a : pb <= pc ? b : c);
    }
  }
  return out;
}
/** { data, w, h, stride, bgra, flip } -> Blob */
export async function png(p) {
  const packed = new Uint8Array(await new Response(new Blob([rows(p)]).stream().pipeThrough(new CompressionStream('deflate'))).arrayBuffer());
  return new Blob([Uint8Array.of(137, 80, 78, 71, 13, 10, 26, 10), ...chunk('IHDR', Uint8Array.of(...four(p.w), ...four(p.h), 8, 2, 0, 0, 0)), ...chunk('sRGB', Uint8Array.of(0)), ...chunk('IDAT', packed), ...chunk('IEND', new Uint8Array(0))], { type: 'image/png' });
}
/** draws the frame once more and reads it back */
export async function grab(ctx) {
  const P = ctx.pipeline, layer = ctx.wg?.layer, draw = () => (P?.render ? P.render(0, ctx) : ctx.renderer.render(ctx.scene, ctx.camera));
  if (layer) { await layer.test.picture(true); draw(); try { return await layer.test.picture(); } finally { await layer.test.picture(false); draw(); } } // a canvas that can be copied is slower to draw on: only for this one
  draw(); const gl = ctx.renderer.getContext(), { width: w, height: h } = ctx.canvas, data = new Uint8Array(w * h * 4); gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, data); ctx.renderer.resetState(); return { data, w, h, flip: true }; // within one task: the drawing buffer does not have to be preserved
}
export const picture = async ctx => (typeof CompressionStream === 'function' ? png(await grab(ctx)) : new Promise((ok, no) => { ctx.pipeline.render(0, ctx); ctx.canvas.toBlob(b => (b ? ok(b) : no(new Error('the browser made no PNG'))), 'image/png'); }));
