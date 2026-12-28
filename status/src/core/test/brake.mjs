// node src/core/test/brake.mjs: does the brake of the phones count what really leaves the page?
import { CALM, brake, createFlow, SENDS, stillness } from '../brake.js';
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
// what goes over in pieces while the model is on show
{ let t = 0, open = false; const nap = ms => new Promise(r => setTimeout(r, ms)), q = createFlow({ hasty: 50, moving: 100, resting: 1000, clock: () => t, free: () => !open }), log = [], take = (k, n) => { const w = q.room(n); if (!w) { log.push(k); return; } w.then(() => log.push(k)); };
  is('nobody waits behind the loading screen', q.room(1e9), null); is('no limit there', q.left, Infinity); open = true; q.next(0); is('first piece', q.room(60), null); is('second piece, over the limit', q.room(60), null); take('a', 60); take('b', 60); take('c', 60); is('the others wait', q.waiting, 3);
  t += 16; q.next(0); await nap(0); is('in the order in which they came, what was too much is missing', log.join(''), 'ab'); t += 16; q.next(0); await nap(0); is('all there', log.join(''), 'abc'); q.spend(500); t += 16; q.next(0); is('something large counts for the pictures after it', q.left < 0, true); for (let i = 0; i < 3; i++) q.next(0); is('but not for long', q.left > 0, true); t += 16; q.next(CALM + 1); is('more at rest', q.left, 1000); t += 16; q.next(0, true); is('one piece with a picture of a quick movement', q.left, 50); q.next(0); is('more with one of a slow one', q.left, 100);
  q.spend(5000); take('d', 10); t += 1000; await nap(140); is('without pictures a timer keeps the line going', log.at(-1), 'd'); const cam = { matrixWorld: { elements: new Float32Array(16) }, projectionMatrix: { elements: new Float32Array(16) } }, still = stillness(() => t); still(cam); cam.matrixWorld.elements[12] = 1; is('moves', still(cam), 0); t += 40; is('rests', still(cam), 40); cam.projectionMatrix.elements[0] = 2; is('another lens is a movement', still(cam), 0); is('no camera', still(null) > CALM, true); let n = 0; const stop = q.each(() => n++); t += 16; q.next(0); q.next(0); stop(); q.next(0); is('at the beginning of every picture', n, 2); is('once, with the next one', q.later(() => { n = 9; }) && !q.later(() => {}) && n === 2, true); q.next(0); is('that one', n, 9); t += 1000; is('not when none is drawn', q.later(() => {}), false); }
console.log(bad ? 'FAILED' : 'all right'); process.exit(bad ? 1 : 0);
