// The crash guard of phones (core/guard.js) without a browser: what a visit does after earlier ones broke off, ended well, or are long ago.   node src/core/test/guard.mjs
import assert from 'node:assert/strict';
const store = new Map(), on = {}; let clock = 1e12, reloads = 0, blocked = false; const real = Date.now; Date.now = () => clock;
const ls = { getItem: k => { if (blocked) throw new Error('blocked'); return store.get(k) ?? null; }, setItem: (k, v) => { if (blocked) throw new Error('blocked'); store.set(k, String(v)); }, removeItem: k => { if (blocked) throw new Error('blocked'); store.delete(k); } };
const doc = { hidden: false, addEventListener: (t, f) => (on['doc:' + t] ||= []).push(f) };
let state = null; const put = (k, v) => Object.defineProperty(globalThis, k, { value: v, configurable: true, writable: true });
put('location', { search: '?lean=1', reload: () => reloads++ }); put('localStorage', ls); put('document', doc); put('history', { get state() { return state; }, replaceState(s) { state = s; } }); put('addEventListener', (t, f) => (on[t] ||= []).push(f)); put('setInterval', () => 1); put('clearInterval', () => {});
let n = 0; async function visit() { for (const k of Object.keys(on)) delete on[k]; n++; const q = await import(`../quality.js`), g = await import(`../guard.js?v=${n}`); q.TIERS.low.texSize = 512; q.TIERS.low.px = 1.3; q.TIERS.medium ??= {}; Object.assign(q.TIERS.medium, { texSize: 1024 }); const level = g.begin(); return { g, level, tier: q.TIERS.low, full: q.TIERS.medium, tight: q.tight, whole: 'medium' in q.TIERS, first: q.guessTier({ getExtension: () => null }), ended: g.ended, bye: () => on.pagehide.forEach(f => f()) }; }
let done = 0; const ok = (a, b, what) => { assert.deepEqual(a, b, what); console.log('  ok   ', what); done++; };

let v = await visit(); ok([v.level, v.ended, v.tight, v.first], [0, null, false, 'medium'], 'first visit: everything, no notice'); v.g.step('far'); v.bye(); ok(store.size, 0, 'a normal goodbye leaves nothing behind');
v = await visit(); ok(v.level, 0, 'the visit after it is a full one'); v.g.step('far'); clock += 40e3; // breaks off: no goodbye
v = await visit(); ok([v.level, v.ended.at, v.tight, v.whole, v.first, v.full.texSize], [1, 'far', false, true, 'medium', 512], 'after a break: the same with smaller textures, and it knows where'); v.g.step('L04'); clock += 30e3; // breaks off again
v = await visit(); ok([v.level, v.ended.at, v.tight, v.whole, v.first, v.tier.texSize], [2, 'L04', true, false, 'low', 512], 'after the second one: the light version'); clock += 60e3; v.g.step('outside'); // and again
v = await visit(); ok([v.level, v.ended.at, v.tier.texSize], [3, 'outside', 256], 'after the third one: lighter still, and without the distance'); clock += 60e3; v.g.step('outside'); // and again
v = await visit(); ok(v.level, 3, 'it does not go further than that'); v.bye();
clock += 5 * 3600e3; v = await visit(); ok([v.level, v.ended], [3, null], 'hours later: what held is kept, without a complaint'); v.bye();
v = await visit(); v.g.full(); ok([store.size, reloads], [0, 1], 'the visitor asks for the full version: everything forgotten, page starts again');
v = await visit(); ok(v.level, 0, 'and it is the full one'); clock += 3600e3; // killed by hand an hour later
v = await visit(); ok(v.level, 0, 'a mark that is an hour old counts for nothing'); clock += 5e3; v = await visit(); ok(v.level, 1, 'one of five seconds does'); v.bye();
clock += 4 * 864e5; v = await visit(); ok(v.level, 0, 'after four days it tries everything again'); v.bye();
store.set('status.light', JSON.stringify({ n: 2, t: clock })); store.set('status.visit', JSON.stringify({ n: 1, t: clock - 5e3, at: 'far', s: 41 })); v = await visit(); ok([v.level, v.ended], [0, null], 'marks of an older version count for nothing'); v.bye(); store.clear();
// a graphics context that is lost
const canvas = { addEventListener: (t, f) => (on['gl:' + t] ||= []).push(f) }, later = []; put('setTimeout', f => later.push(f)); let stops = 0, asks = 0; const lose = v => { v.g.watch(canvas, { stop: () => stops++, ask: () => asks++ }); for (const f of on['gl:webglcontextlost']) f({}); while (later.length) later.shift()(); }; reloads = 0;
v = await visit(); lose(v); ok([reloads, stops, asks], [1, 1, 0], 'graphics context lost on the screen: nothing more is drawn, the page starts again'); v.bye(); v = await visit(); ok([v.level, v.ended.at], [1, 'start / WebGL'], 'and with less, although it said goodbye');
lose(v); v.bye(); v = await visit(); lose(v); v.bye(); v = await visit(); ok([v.level, reloads], [3, 3], 'again and again: the last level'); lose(v); ok([reloads, asks], [3, 1], 'where it asks instead of starting again'); v.bye(); store.clear();
v = await visit(); doc.hidden = true; lose(v); ok(reloads, 3, 'lost in the background: waits until somebody looks'); doc.hidden = false; for (const f of on['doc:visibilitychange']) f(); while (later.length) later.shift()(); v.bye(); ok(reloads, 4, 'then starts again'); v = await visit(); ok(v.level, 0, 'at the same level'); v.bye(); store.clear();
blocked = true; v = await visit(); ok(v.level, 0, 'without storage: starts'); clock += 9e3; v = await visit(); ok([v.level, v.ended.at], [1, 'start'], 'and remembers in the history of the tab'); v.bye();
// one call that had to wait for more than 15 seconds (Safari): says nothing about memory
blocked = false; state = null; store.clear(); let ms = 0; const beats = []; put('performance', { now: () => ms }); put('setInterval', f => { beats.push(f); return 1; }); const second = () => { ms += 1000; clock += 1000; beats.at(-1)(); };
v = await visit(); second(); ms += 15100; clock += 15100; lose(v); v.bye(); v = await visit(); ok([v.level, v.ended], [0, null], 'lost while one call waited for 15 s: the same level once more, without a complaint');
second(); ms += 15100; clock += 15100; beats.at(-1)(); second(); lose(v); v.bye(); v = await visit(); ok([v.level, v.ended.at], [1, 'start / WebGL'], 'the second time with less'); v.bye(); store.clear();
v = await visit(); second(); ms += 15100; clock += 15100; lose(v); v.g.step('L04'); for (const f of on['doc:visibilitychange']) f(); v.bye(); v = await visit(); ok([v.level, v.ended], [0, null], 'what the page still does between the loss and the new start leaves the note as it is'); v.bye(); store.clear();
v = await visit(); second(); ms += 15100; clock += 15100; for (let i = 0; i < 9; i++) second(); lose(v); v.bye(); v = await visit(); ok(v.level, 1, 'a long wait some time before the loss does not count'); v.bye(); store.clear();
// phones that draw through WebGPU (src/wg)
blocked = false; state = null; store.clear(); reloads = 0; put('setTimeout', f => later.push(f)); const run = () => { while (later.length) later.shift()(); };
v = await visit(); ok(v.g.gpuHeld(), true, 'WebGPU: nothing speaks against it'); v.g.withGpu(); v.g.step('lobby'); clock += 9e3; // breaks off
v = await visit(); ok([v.level, v.g.gpuHeld(), v.ended.at], [0, false, 'lobby / WebGPU'], 'after a break: everything as before, but with WebGL'); v.g.step('far'); clock += 9e3; v = await visit(); ok([v.level, v.g.gpuHeld(), v.ended.at], [1, false, 'far'], 'only what breaks off then costs textures'); v.bye();
clock += 4 * 864e5; v = await visit(); ok([v.level, v.g.gpuHeld()], [0, true], 'after four days it is tried again'); v.g.withGpu(); ok(v.g.dropGpu('glass'), true, 'a shader is missing: it starts again'); run(); ok(reloads, 1, 'once'); ok(v.g.dropGpu('glass'), false, 'the second call does nothing');
v = await visit(); ok([v.level, v.ended, v.g.gpuHeld()], [0, null, false], 'without a complaint, with WebGL'); ok(v.g.dropGpu('x'), false, 'which cannot be dropped'); v.g.full(); v = await visit(); ok(v.g.gpuHeld(), true, 'the visitor asks for the full version: WebGPU again'); v.g.withGpu(); lose(v); v.bye(); v = await visit(); ok([v.level, v.g.gpuHeld(), v.ended.at], [0, false, 'start / WebGPU'], 'device lost on the screen: WebGL next'); v.bye();
Date.now = real; console.log(`${done} ok`); process.exit(0);
