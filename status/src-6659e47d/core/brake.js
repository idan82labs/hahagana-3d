// Phones: what a page sends to the graphics card goes to another process first (Safari: IPC/StreamClientConnection.h), and nothing holds the page up while that one is busy: whatever is sent meanwhile piles up in memory,
// and it counts as memory of the page. So after every few megabytes the page hands over what it has asked for and then asks something that only the other side can answer, and waits for the answer.
const PER = { 6408: 4, 6407: 3, 33319: 2, 6403: 1, 36249: 4, 36248: 3, 33320: 2, 36244: 1, 6402: 1, 6409: 1, 6406: 1, 6410: 2 }; // numbers per texel: RGBA RGB RG RED, the same for whole numbers, depth, the old formats
const part = (v, from, count) => (v?.BYTES_PER_ELEMENT ? Math.max(0, count ? count * v.BYTES_PER_ELEMENT : v.byteLength - (from || 0) * v.BYTES_PER_ELEMENT) : v?.byteLength || 0), area = (n, format, v) => Math.min(v?.byteLength || 0, n * (PER[format] || 4) * (v?.BYTES_PER_ELEMENT || 1));
/** bytes that a call takes out of the array it is given: often a few rows of a large table. a = the arguments; 0 = nothing leaves the page (null, a size, a place in a buffer) */
export const SENDS = {
  bufferData: a => (typeof a[1] === 'number' ? 0 : part(a[1], a[3], a[4])), bufferSubData: a => part(a[2], a[3], a[4]),
  texImage2D: a => (a.length > 8 ? area(a[3] * a[4], a[6], a[8]) : 0), texImage3D: a => area(a[3] * a[4] * a[5], a[7], a[9]), texSubImage2D: a => (a.length > 8 ? area(a[4] * a[5], a[6], a[8]) : 0), texSubImage3D: a => area(a[5] * a[6] * a[7], a[8], a[10]),
  compressedTexImage2D: a => part(a[6], a[7], a[8]), compressedTexImage3D: a => part(a[7], a[8], a[9]), compressedTexSubImage2D: a => part(a[7], a[8], a[9]), compressedTexSubImage3D: a => part(a[9], a[10], a[11]),
};
/** gl: the context; most: bytes that may be on their way */
export function brake(gl, most = 6e6) {
  const stats = { sent: 0, waits: 0 }; let way = 0;
  for (const [name, bytes] of Object.entries(SENDS)) { const send = gl[name]; if (typeof send !== 'function') continue; gl[name] = function () { send.apply(gl, arguments); const n = bytes(arguments); if (!(n > 0)) return; stats.sent += n; if ((way += n) > most) { way = 0; stats.waits++; gl.flush(); gl.getError(); } }; }
  return stats;
}
