// Phones: what a page sends to the graphics card goes to another process first (Safari: IPC/StreamClientConnection.h), and nothing holds the page up while that one is busy: whatever is sent meanwhile piles up in memory,
// and it counts as memory of the page. So after every few megabytes the page hands over what it has asked for and then asks something that only the other side can answer, and waits for the answer.
// Once the model is on show it asks at the beginning of the next picture: by then the other side is through with most of it, and nobody waits 30 ms in the middle of a movement.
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
  const stats = { sent: 0, waits: 0 }, ask = () => { gl.getError(); }; let way = 0;
  for (const [name, bytes] of Object.entries(SENDS)) { const send = gl[name]; if (typeof send !== 'function') continue; gl[name] = function () { send.apply(gl, arguments); const n = bytes(arguments); if (!(n > 0)) return; stats.sent += n; if ((way += n) > most) { way = 0; stats.waits++; gl.flush(); if (!flow.later(ask)) ask(); } }; }
  return stats;
}

/** How long a camera has stood still, in ms: one function per place that asks, once per picture */
export function stillness(clock = () => performance.now()) {
  const last = new Float32Array(18); let since = -1e9;
  return cam => { const M = cam?.matrixWorld?.elements, P = cam?.projectionMatrix?.elements; if (!M || !P) return 1e9; let d = Math.abs(P[0] - last[16]) + Math.abs(P[5] - last[17]); last[16] = P[0]; last[17] = P[5]; for (let i = 0; i < 16; i++) { d += Math.abs(M[i] - last[i]); last[i] = M[i]; } const t = clock(); if (d > 1e-4) since = t; return t - since; };
}
/** ms of rest after which the view does not count as moving any more: fingers come back within half a second */ export const CALM = 600;
/** bytes of one piece: one goes with a picture of a quick movement, a few with one of a slow movement, which then has at most 250 kB */ export const PIECE = 6.4e4;

/**
 * Phones, while the model is on show: what is not part of the picture itself (surfaces, light maps, room pictures, models) goes over in pieces, and with every picture only so many bytes of them as nobody notices. In Safari an upload is copied into
 * the other process and is taken in before the picture that it came with: 5 MB at once are a picture that is missing. Whoever has something large asks before each piece:
 *     const w = flow.room(bytes); if (w) await w;     null: send it now; a promise: when its turn has come. room(bytes, true): before all others
 *     await flow.turn();                              whoever has worked for some ms goes on with the next picture
 *     flow.each(f);                                   f runs at the very beginning of every picture: the place for questions to the graphics card, which has nothing else to do then
 * hasty, moving, resting: bytes per picture. hasty: of a quick movement, one piece, to begin with, and again after a late picture; 1 kB more with every one that is on time, up to `moving`: a fast phone has its files as soon as before, a slow one stays smooth. Such pictures need all of their time, and since release 44 the fine light maps and colours are four times as large, so files arrive in four times as many of them. (With as much as in a slow movement single
 * pictures were late, in every movement that opens something.) A finger that pauses gets the rest. (Not much more at rest: the first picture of a movement still counts as one of rest); at rest, below 50 pictures a second, more, or a slow phone would wait long for its files; in motion that would make late pictures even later. Behind the loading screen, and in pictures with a fixed number of frames (window.__READY comes last there), nobody waits. When no pictures are drawn, a timer keeps the line going
 */
export function createFlow({ hasty = PIECE, moving = 1.9e5, resting = 5e5, clock = () => performance.now(), free = () => !globalThis.__READY } = {}) {
  const line = [], ahead = [] /* served before the others */, early = new Set(); let left = 0, drawn = -1e9, timer = 0, debt = null, brisk = hasty /* bytes with a picture of a quick movement, just now */, pace = 17 /* ms from one picture to the next, over some ten of them: a single late one must not make the next one heavier */;
  const serve = () => { while ((ahead.length || line.length) && left > 0) { const [n, ok] = (ahead.length ? ahead : line).shift(); left -= n; ok(); } wind(); }, wind = () => { if ((ahead.length || line.length) && !timer) timer = setTimeout(() => { timer = 0; if (free() || clock() - drawn > 250) left = resting * 3; serve(); }, 50); };
  return {
    /** at the start of a picture. rest: ms since the view last moved, quick: the last picture was a quick one (render/quick.js; while files are missing that is so at rest as well, and then there is time). What was too much last time is missing now */ next(rest, quick = false) { const t = clock(); pace += (Math.min(200, Math.max(0, t - drawn)) * +(drawn > 0) - pace) * .1; const slow = Math.min(4, Math.max(1, pace / 20)) /* as much in a second as with 50 pictures: at rest they may be 45 ms apart */, late = t - drawn > 25; drawn = t; { const f = debt; debt = null; f?.(); } for (const f of early) f(rest); if (quick && rest < CALM) brisk = late ? Math.max(hasty, brisk / 2) : Math.min(moving, brisk + hasty / 64); const n = rest >= CALM ? resting * slow : quick ? brisk : moving; left = Math.min(n, Math.max(left, -2 * n) + n); if (ahead.length || line.length) serve(); },
    /** first: before all others. For things that are missing altogether (card.js: models, storeys); surfaces, light and pictures only make finer what is there */ room(n, first = false) { if (free()) return null; if (left > 0 && !ahead.length && (first || !line.length)) { left -= n; return null; } return new Promise(ok => { (first ? ahead : line).push([n, ok]); wind(); }); },
    each(f) { early.add(f); return () => early.delete(f); }, /** once, at the beginning of the next picture. false: none is drawn, or somebody is waiting for that already */ later(f) { if (debt || free() || clock() - drawn > 250) return false; debt = f; return true; },
    turn: () => (free() ? null : new Promise(ok => { line.push([0, ok]); wind(); })),
    /** something that does not wait has gone over with this picture */ spend(n) { left -= n; }, /** bytes of this picture that nobody has taken yet */ get left() { return free() ? Infinity : left; }, get waiting() { return ahead.length + line.length; }, /** ms from one picture to the next */ get pace() { return pace; },
  };
}
/**
 * Phones: what only an eye at rest can see (colours beyond 512 px, the finest models, the light maps of a storey beyond 512 px) comes last: when nothing else is on its way and nobody has moved for LATE ms. Until release 44 it came with everything else, and the first
 * movements of a visit lost 5 to 10 pictures a second to unpacking it. idle(ctx): is this such a moment? await rested(ctx, on): until it is; false when on() says that nobody wants it any more. alone = false: other files may still be on their way
 * (whoever holds a place in the line of core/gate.js must not wait for those behind)
 */
export const LATE = 1400, idle = ctx => !!globalThis.__READY && ctx.motion?.rest > LATE && !(ctx.assets?.pending > 0) && !(ctx.pipeline?.waiting > 0);
export async function rested(ctx, on = () => true, alone = true) { while (on()) { if (alone ? idle(ctx) : ctx.motion?.rest > CALM) return true; await new Promise(f => setTimeout(f, 150)); } return false; }
/** the one of this page */ export const flow = createFlow();
