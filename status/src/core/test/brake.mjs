// node src/core/test/brake.mjs: does the brake of the phones count what really leaves the page?
import { brake, SENDS } from '../brake.js';
let bad = 0; const is = (name, got, want) => { if (got !== want) { bad++; console.log('WRONG', name, got, want); } else console.log('ok', name, got); };
const calls = [], gl = Object.fromEntries([...Object.keys(SENDS), 'flush', 'getError'].map(k => [k, (...a) => { calls.push(k); return 0; }])), RGBA = 6408, RED = 6403, F = 5126, B = 5121, s = brake(gl, 1000);
const big = new Float32Array(4096 * 4);
gl.texSubImage2D(3553, 0, 0, 0, 4, 2, RGBA, F, big); is('rows of a float table', s.sent, 4 * 2 * 16);
gl.texSubImage2D(3553, 0, 0, 0, 4, 2, RGBA, F, null); is('null', s.sent, 128);
gl.bufferSubData(34962, 0, big, 4, 8); is('part of a buffer', s.sent, 160);
gl.bufferSubData(34962, 0, new Uint8Array(100)); is('whole buffer', s.sent, 260);
gl.bufferData(34962, 5000, 35044); is('a size is no data', s.sent, 260);
gl.bufferData(34962, new Uint16Array(50), 35044); is('bufferData', s.sent, 360);
gl.compressedTexSubImage3D(35866, 0, 0, 0, 0, 4, 4, 1, 0x9278, new Uint8Array(16)); is('compressed', s.sent, 376);
gl.compressedTexSubImage3D(35866, 0, 0, 0, 0, 4, 4, 1, 0x9278, 16, 0); is('compressed out of a buffer', s.sent, 376);
gl.texSubImage3D(35866, 0, 0, 0, 0, 8, 8, 1, RED, B, new Uint8Array(4096), 0); is('one channel', s.sent, 440); is('no wait yet', s.waits, 0);
gl.texImage2D(3553, 0, RGBA, 32, 32, 0, RGBA, B, new Uint8Array(4096)); is('first wait', s.waits, 1); is('flush before the question', calls.slice(-2).join(), 'flush,getError');
gl.texImage2D(3553, 0, RGBA, RGBA, B, { width: 4 }); is('a picture element counts nothing', s.sent, 440 + 4096); is('SharedArrayBuffer part', (() => { const a = new Uint32Array(new SharedArrayBuffer(4096)); gl.texSubImage2D(3553, 0, 0, 0, 16, 1, 36244, 5125, a); return s.sent; })(), 4536 + 64);
console.log(bad ? 'FAILED' : 'all right'); process.exit(bad ? 1 : 0);
