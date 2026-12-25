// Phones: what a page sends to the graphics card goes to another process first (Safari: IPC/StreamClientConnection.h), and nothing holds the page up while that one is busy: whatever is sent meanwhile piles up in memory,
// and it counts as memory of the page. So after every few megabytes the page asks something that only the other side can answer, and waits for the answer.
const SENDS = ['bufferData', 'bufferSubData', 'texImage2D', 'texImage3D', 'texSubImage2D', 'texSubImage3D', 'compressedTexImage2D', 'compressedTexImage3D', 'compressedTexSubImage2D', 'compressedTexSubImage3D'];
/** gl: the context; most: bytes that may be on their way */
export function brake(gl, most = 6e6) {
  const stats = { sent: 0, waits: 0 }; let way = 0;
  for (const name of SENDS) { const send = gl[name]; if (typeof send !== 'function') continue; gl[name] = function () { send.apply(gl, arguments); for (let i = arguments.length - 1; i >= 0; i--) { const n = arguments[i]?.byteLength; if (n > 0) { stats.sent += n; if ((way += n) > most) { way = 0; stats.waits++; gl.getError(); } break; } } }; }
  return stats;
}
