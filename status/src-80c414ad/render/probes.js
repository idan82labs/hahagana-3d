// Phones (direct): pictures of what stands in the rooms, for mirror images (glsl/probes.glsl.js). Made by `rt-bake probes` from the finished light maps: assets/bake/probes, per storey a file in the format of the light maps
// and a table. On the graphics card is one array of 256 px layers (RGBA8 with levels, about 6 MB): the ground floor stays, the storey that is visited comes and goes. Everything is fetched after the first picture, when nothing else is
// under way; until then, and in rooms without a picture, a mirror shows the mean light of the walls as before.
//
// Colour in a picture = daylight + lamps (square root, times `top`), alpha = share of the daylight. `day` holds per probe how bright each of the 12 channels of the daylight in the light maps is
// (four low parts of the sky, zenith, seven places of the sun), `tone` its colour: so one factor per probe follows the hour, and the lamps follow the dimmer of the office.
// Offices have one probe per room of the layout that the light maps were made with; an office with another layout goes without.
import * as THREE from 'three';
import { G } from './globals.js';
import { createBakeLoader } from './bake_codec.js';
import { createStripLoader } from './bake_strips.js'; import { PIECE, flow } from '../core/brake.js'; import { houseOf } from '../core/house.js';
const BASE = 'assets/bake/', SHEET = 512, LEVELS = 7, /** rooms beside the offices that a storey may have: ground floor, others */ COMMON = [32, 16], /** texels of the table: one per storey, then the ground floor, then the storey that is visited */ PART = [2, 226, 1000];
/** lines of 8 texels in the material table: per storey two texels per room, one per office, four per probe */ export const PROBE_LINES = 125;
/** uniforms, always there: without pictures no storey has a number */
export const probeUniforms = () => { const t = new THREE.ExternalTexture(null); t.isDataArrayTexture = true; return { uProbeTex: { value: t }, uProbeSet: { value: new Float32Array(8).fill(-1) } }; };

/** table: Float32Array of PROBE_LINES lines, sent(): it has changed, usual(i): office i has the layout of the light maps, plan: plans.js, which room a place is in */
export function createProbes(ctx, U, table, sent, usual, plan_) {
  const { assets, renderer } = ctx, gl = renderer.getContext(), T = gl.TEXTURE_2D_ARRAY, ids = ctx.levels.levels.map(l => l.id), ground = Math.max(houseOf(ctx).at.ground, 0), slots = [{ level: -1, list: [] }, { level: -1, list: [] }]; let sizes = null, tex = null, loader = null, line = null, want = -1, sig = '', dead = false, wait = 0;
  const plan = l => { const id = ctx.levels.levels[l]?.plan || ids[l]; return sizes?.[ids[l]] ? ids[l] : sizes?.[id] ? id : null; }, bind = () => { renderer.state.activeTexture(gl.TEXTURE0); renderer.state.bindTexture(T, tex); };
  /** where a level of a layer lies in the file (rt-bake probes, home): picture, x, y */
  const home = (layer, level, n) => { const s = 256 >> level, b = level ? n + Math.floor(layer / 3) : layer, k = layer % 3, x = level ? 256 - 2 * s + (k % 2) * s : 0, y = level ? 256 - 2 * s + (k >> 1) * s : 0; return [b % 4, ((b >> 2) % 2) * 256 + x, (b >> 3) * 256 + y]; };
  async function open() {
    sizes = await assets.jsonOpt(BASE + 'probes/probes.json'); if (!sizes) return false; const first = sizes[ids[ground]] || 0, layers = first + Math.max(0, ...Object.keys(sizes).filter(k => k !== ids[ground]).map(k => sizes[k])); if (!layers) return false;
    tex = gl.createTexture(); bind(); gl.texStorage3D(T, LEVELS, gl.RGBA8, 256, 256, layers); for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(T, k, v);
    U.uProbeTex.value.sourceTexture = tex; out.bytes = layers * 256 * 256 * 4 * 1.333; slots[0].layer = 0; slots[1].layer = first; loader = createStripLoader(createBakeLoader, assets, { lightmaps: Object.fromEntries(Object.keys(sizes).map(k => [k, { lm: { A: [`probes/${k}.lm`], low: SHEET } }])) }, BASE); return true;
  }
  /** the light of the moment, and a storey into the table */
  function shine() {
    const w = [], a = G.uSkyLow.value, z = G.uSkyZen.value, s = G.uSunE.value, K = G.uSunKeys.value; for (let i = 0; i < 4; i++) w.push(a[i].x, a[i].y, a[i].z); w.push(z.x, z.y, z.z); for (let i = 0; i < 7; i++) w.push(K[i] * s.x, K[i] * s.y, K[i] * s.z);
    for (const q of slots) for (const [p, at] of q.list) { const o = (at + 3) * 4; for (let c = 0; c < 3; c++) { let v = 0; for (let i = 0; i < 12; i++) v += w[i * 3 + c] * p.day[i]; table[o + c] = v * p.tone[c] * p.top; } table[o + 3] = p.top; } part();
  }
  /** only these lines go to the graphics card, 16 of the 250 kB of the table, unless it is on its way as a whole */
  function part() {
    const t = G.uMatTex.value, p = renderer.properties.get(t), S = renderer.state; if (!p.__webglTexture) return sent(); if (p.__version !== t.version) return; S.activeTexture(gl.TEXTURE0); S.bindTexture(gl.TEXTURE_2D, p.__webglTexture);
    S.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false); S.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false); S.pixelStorei(gl.UNPACK_ALIGNMENT, 4); gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, t.image.height - PROBE_LINES, 8, PROBE_LINES, gl.RGBA, gl.FLOAT, table);
  }
  function show(slot, l) {
    const q = slots[slot], S = q.table, small = (a, b) => a.area - b.area, common = S.rooms.filter(r => r.office === null).sort(small).slice(-COMMON[slot]), own = (ctx.offices || []).filter(o => o.level === ids[l]), first = own.length ? Math.min(...own.map(o => o.index)) : 0, n = own.length ? Math.max(...own.map(o => o.index)) - first + 1 : 0; let at = PART[slot] + common.length * 2;
    const take = k => { const a = at; at += k; if (at > PART[slot + 1]) throw new Error('no room in the table'); return a; }, list = take(n), pics = take(S.probes.length * 4), box = r => [r.box[0], -r.box[3], r.box[2], -r.box[1]], put = (r, k) => table.set([...box(r), pics + r.probes[0] * 4, r.probes[1], r.h || 3, 0], k * 4); q.list = [];
    S.probes.forEach((p, i) => { const k = pics + i * 4; table.set([p.at[0], p.at[2], -p.at[1], -2 * Math.log2(S.sharp) + Math.log2(p.size / 128), p.px[0] + q.layer, p.px[1] / 256, p.px[2] / 256, p.size / 256, (p.far[0] + q.layer) * 4 + p.far[3], p.far[1] / 256, p.far[2] / 256, (p.open ? 1 : -1) * p.size / 512], k * 4); q.list.push([p, k]); });
    const room = (r, at) => ({ box: r.box, at, pics: Array.from({ length: r.probes[1] }, (_, i) => { const j = r.probes[0] + i, { at: p } = S.probes[j]; return [pics + j * 4, p[0], p[1]]; }) }), offices = [], halls = common.map((r, i) => { const at = PART[slot] + i * 2; put(r, at); return room(r, at); });
    table.set([first, n, list, 0], slot * 4); for (let i = 0; i < n; i++) { const o = own.find(o => o.index === first + i), rooms = o && usual(o.index) ? S.rooms.filter(r => r.office !== null && String(r.office) === String(o.no)).sort(small).slice(0, 24) : [], a = take(rooms.length * 2); rooms.forEach((r, k) => put(r, a + k * 2)); table.set([a, rooms.length, 0, 0], (list + i) * 4); if (o?.poly?.length > 2) offices.push({ poly: o.poly, rooms: rooms.map((r, k) => room(r, a + k * 2)) }); }
    plan_.rooms(slot, offices, halls); q.level = l; shine(); U.uProbeSet.value.set([l, 0, common.length, PART[slot]], slot * 4); ctx.pipeline?.history?.soften?.();
  }
  /** nothing under way for .6 s, 12 s at most: the furniture of a storey first */
  const calm = async ok => { const end = performance.now() + 12e3; for (let still = 0; still < 3 && ok() && performance.now() < end;) { await new Promise(f => setTimeout(f, 200)); still = assets.waiting?.length ? 0 : still + 1; } return ok(); };
  async function bring(slot, l) {
    const ok = () => !slot || want === l, q = slots[slot], id = plan(l); if (q.level === l) return; if (!id) return; if (q.id === id) { show(slot, l); return; } // another storey with the same plan
    if (!ctx.deterministic && !(await calm(ok))) return; const n = sizes[id], put = renderer.state, cut = new Uint8Array(PIECE + 1024), t = await assets.jsonOpt(`${BASE}probes/${id}.json`); if (!t || !ok()) return; U.uProbeSet.value[slot * 4] = -1; q.level = -1; q.id = null; q.list = [];
    let done = null; for (let tries = 0; tries < 3 && done === null && ok(); tries++) done = await loader.strips(id, 'A', SHEET, async (y, rows, px) => { // null: it did not work, the line was gone or the page was put away
      // each piece by itself: cut out of the sheet with UNPACK_ROW_LENGTH, Safari hands over the whole width of the sheet for each of them, 7 MB for a storey, 5 of them in one picture
      for (let i = 0; i < n; i++) for (let level = 0; level < LEVELS; level++) { const s = 256 >> level, [image, x, y0] = home(i, level, n), a = Math.max(y, y0), b = Math.min(y + rows, y0 + s); if (b <= a) continue; const step = Math.max(1, Math.floor(PIECE / s / 4)); for (let e = a; e < b; e += step) { // as many per picture as core/brake.js lets through
          const o = (image * rows * SHEET + (e - y) * SHEET + x) * 4, h = Math.min(step, b - e), w = flow.room(s * h * 4); if (w) await w; if (!ok()) return; for (let r = 0; r < h; r++) cut.set(px.subarray(o + r * SHEET * 4, o + (r * SHEET + s) * 4), r * s * 4);
          bind(); for (const [k, v] of [[gl.UNPACK_FLIP_Y_WEBGL, false], [gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false], [gl.UNPACK_ALIGNMENT, 4]]) put.pixelStorei(k, v); gl.texSubImage3D(T, level, 0, e - y0, q.layer + i, s, h, 1, gl.RGBA, gl.UNSIGNED_BYTE, cut.subarray(0, s * h * 4)); } }
    }, ok); if (done) { q.id = id; q.table = t; if (ok()) show(slot, l); }
  }
  const out = { bytes: 0, /** which storeys have their pictures */ get levels() { return slots.map(q => q.level); },
    /** an office got another layout */ again() { for (const [i, q] of slots.entries()) if (q.list.length) show(i, q.level); },
    /** every frame; here: the storey that is visited, -1 none */
    see(here) {
      if (dead || (!globalThis.__READY && !ctx.deterministic)) return; if (!line) line = open().then(ok => { dead = !ok; return ok && bring(0, ground); }).catch(e => { dead = true; ctx.report?.('room pictures', e); });
      if (here >= 0 && here !== ground && here !== want) { want = here; line = line.then(() => !dead && want === here && bring(1, here)).catch(e => ctx.report?.('room pictures', e)); }
      if (!slots[0].list.length && !slots[1].list.length) return; const z = G.uSkyZen.value, s = G.uSunE.value, k = `${z.x.toExponential(3)}|${s.x.toFixed(3)}|${s.z.toFixed(3)}|${G.uSunKeys.value.join()}|${G.uSkyLow.value[0].x.toExponential(3)}`; if (k !== sig && !(ctx.sun?.moving && ++wait < 3)) { wait = 0; sig = k; shine(); } // while the hour is dragged in every third picture
    } };
  return out;
}
