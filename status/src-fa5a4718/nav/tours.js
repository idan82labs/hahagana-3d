// Cinematic tours out of data/tours.json: camera tracks + captions + changes of the app state (time of day, cutaway, fit-out). Pure: test/tours.mjs validates every track against the plan (walls, roof, ground, speed).
// A track moves with constant perceived speed and eased ends. Indoor tracks are routed through the real doors of data/plan, so they follow the plan when it changes. The format of the file: PIPELINE.md 3.9.
import { blur, centroid, clamp, D2R, lerp, nearAngle, PI, pip, polyArea, resample, sat, sdPoly, smooth, spline, Track, viewOf, wrap } from './math.js';
import { EYE } from './world.js';
import { openness, spots } from './office.js';

const len = (a, b) => Math.hypot(b[0] - a[0], b[1] - a[1], (b[2] || 0) - (a[2] || 0));
/** spline through {eye, look, fov} keys; the camera aims at the splined look point */
function keyed(keys, per = 40) { return spline(keys.map(k => [...k.eye, ...k.look, k.fov]), per, 6).map(q => { const v = viewOf(q.slice(0, 3), q.slice(3, 6), q[6]); return [v.x, v.y, v.z, v.az, v.el, v.fov]; }); }
/** circular arc about c: r, a (deg), z, look and fov run from [0] to [1] */
function arc(c, r, a, z, look, fov, n = 120) { return Array.from({ length: n + 1 }, (_, i) => { const t = i / n, w = lerp(a[0], a[1], t) * D2R, q = lerp(r[0], r[1], smooth(0, 1, t)), L = look[0].map((v, d) => lerp(v, look[1][d], t)), v = viewOf([c[0] + Math.cos(w) * q, c[1] + Math.sin(w) * q, lerp(z[0], z[1], smooth(0, 1, t))], L, lerp(fov[0], fov[1], t)); return [v.x, v.y, v.z, v.az, v.el, v.fov]; }); }
/** walk through `pts` on storey L at eye height; poi = [{s: 0..1, w: width, at: [x,y,z]}] pulls the gaze; ends = final azimuth (rad) */
function walk(L, pts, { ahead = 3.5, fov = 60, poi = [], eye = EYE, az0 = null, az1 = null, el = 0 } = {}) {
  let P = null; for (const fly of [false, true]) { // round tables and chairs like a visitor; above them only when there is no other way
    const Q = fly ? pts : pts.map(p => L.nearestFree(...p, 2.5) || p); let R = []; for (let i = 1; i < Q.length && R; i++) { const r = L.route(...Q[i - 1], ...Q[i], { fly, step: .25 }); R = r && [...R, ...(i > 1 ? r.slice(1) : r)]; } if (R) { P = L.relax(R, .25, 120, fly); break; }
  } if (!P) return null; const n = P.length, S = [0]; for (let i = 1; i < n; i++) S.push(S[i - 1] + len(P[i - 1], P[i])); const T = S[n - 1]; let prev = null;
  const at = s => { let i = 1; while (i < n - 1 && S[i] < s) i++; const t = sat((s - S[i - 1]) / (S[i] - S[i - 1] || 1)); return [lerp(P[i - 1][0], P[i][0], t), lerp(P[i - 1][1], P[i][1], t)]; };
  let zf = 0; const rows = P.map((p, i) => { const s = Math.min(S[i], T - .8), a = at(s), q = at(Math.min(T, s + ahead)), g = Math.atan2(q[1] - a[1], q[0] - a[0]); prev = prev === null ? g : nearAngle(g, prev); zf = L.floorZ(p[0], p[1], zf); return [p[0], p[1], L.ffl + zf + eye, prev, el, fov]; });
  blur(rows, 2, 6); blur(rows, 3, 7);
  for (const k of poi) for (let i = 0; i < n; i++) { const r = rows[i], u = S[i] / T, w = k.hold ? smooth(k.s - k.w, k.s, u) : smooth(k.s - k.w, k.s, u) * (1 - smooth(k.s, k.s + k.w, u)), v = viewOf(r, k.at, fov); r[3] += wrap(v.az - r[3]) * w; r[4] = lerp(r[4], v.el, w); }
  if (az0 !== null) rows.forEach((r, i) => { r[3] += wrap(az0 - r[3]) * (1 - smooth(0, Math.min(2.5, T / 2), S[i])); }); if (az1 !== null) rows.forEach((r, i) => { r[3] += wrap(az1 - r[3]) * smooth(T - Math.min(3, T / 2), T, S[i]); });
  for (let i = 1; i < n; i++) rows[i][3] = nearAngle(rows[i][3], rows[i - 1][3]); blur(rows, 3, 5); blur(rows, 4, 5); return rows;
}
/** stand (or slide a little) and pan */
function pan(from, to, n = 60) { return Array.from({ length: n + 1 }, (_, i) => { const t = i / n; return from.map((v, d) => lerp(v, d === 3 ? nearAngle(to[3], from[3]) : to[d], t)); }); }

/** the main entrance in the plan of the ground floor: the door at the place that building.json names, else the grandest one, preferably of the lobby → {c, n outwards, w, lobby} or null */
export function entrance(world) {
  const G = world.street, E = world.house.facts.entrance, at = Array.isArray(E?.at) ? E.at : null; if (!G) return null; const lobby = G.rooms.filter(r => r.kind === 'lobby').sort((a, b) => Math.abs(polyArea(b.poly)) - Math.abs(polyArea(a.poly)))[0] || null;
  const score = d => (at ? len(d.c, at) : lobby ? clamp(sdPoly(lobby.poly, ...d.c), 0, 6) : 0) - d.w * .8 - (/revolv/.test(d.kind) ? 4 : /sliding|double/.test(d.kind) ? 1.5 : 0);
  const main = G.doors.filter(d => d.pass && Math.abs(sdPoly(G.outline, ...d.c)) < 1.6 && (!at || len(d.c, at) < 5)).sort((a, b) => score(a) - score(b))[0]; if (!main && !at) return null;
  const c = main?.c || at, C = centroid(G.outline); let n = main ? main.n : E.n || [c[0] - C[0], c[1] - C[1]]; const l = Math.hypot(...n) || 1, side = k => pip(G.outline, c[0] + n[0] / l * k, c[1] + n[1] / l * k); n = [n[0] / l, n[1] / l];
  if (side(.6) !== side(-.6) ? side(.6) : n[0] * (c[0] - C[0]) + n[1] * (c[1] - C[1]) < 0) n = [-n[0], -n[1]]; return { c, n, w: main?.w || E.w || 1.8, lobby };
}
/** view spot of an office on the wanted side */
function spot(world, id, side) { const o = world.office(id), L = o && world.lv[o.level], l = L ? spots(world, id) : [], q = l.find(v => v.side === side) || l[0]; return q ? { x: q.x, y: q.y, z: L.ffl + EYE, az: q.az, office: o, L } : null; }
/** pan by `amp` towards the side with the wider view */
const panTo = (v, amp) => v.az + amp * (openness(v.L, v.x, v.y, v.az + amp) >= openness(v.L, v.x, v.y, v.az - amp) ? 1 : -1);

/** interior vantage point: inside the office, a few metres from the glass, looking along the room */
export function roomView(world, id) {
  const cache = world._rv ||= {}; if (cache[id]) return cache[id]; const o = world.office(id), L = o && world.lv[o.level], v = o && (o.views?.find(v => v.side === o.facades?.[0]) || o.views?.[0]); if (!L || !v) return null;
  let best = null, bs = -Infinity; const e = v.eye; // sample free spots of the room and score long, open sight lines that include the façade
  for (let i = 0; i < 260; i++) { const a = i * 2.39996, r = 1.5 + Math.sqrt(i / 260) * 13, x = e[0] + Math.cos(a) * r, y = e[1] + Math.sin(a) * r; if (!pip(o.poly, x, y) || L.room(x, y, .8, true) < .35) continue;
    for (let k = 0; k < 16; k++) { const g = k / 16 * 2 * PI, see = d => L.ray(x, y, Math.cos(g + d), Math.sin(g + d), 16, ['wall', 'solid', 'glass'], true), c = see(0), s = Math.min(c, 14) + .5 * Math.min(see(.35), 10) + .5 * Math.min(see(-.35), 10) + 3 * Math.max(0, Math.cos(g - v.look_bearing_plan_deg * D2R)) * (c < 12 ? 1 : .3) - .15 * r; if (s > bs) { bs = s; best = { x, y, z: L.ffl + EYE, az: g, el: 0, lx: x + Math.cos(g) * 6, ly: y + Math.sin(g) * 6, L, office: o }; } } }
  return (cache[id] = best || { x: e[0], y: e[1], z: L.ffl + EYE, az: v.look_bearing_plan_deg * D2R, el: 0, lx: e[0], ly: e[1], L, office: o });
}
/** where one stands in the lobby after coming in (a = entrance()), and what one looks at */
export function lobbyView(world, a) {
  const G = world.street, { c, n } = a, inn = Math.atan2(-n[1], -n[0]), desk = G.obs.items.find(o => /lobby_desk|reception/.test(o.id || '')), D = desk && (desk.c || centroid(desk.P)), hard = ['wall', 'solid', 'glass']; let best = null, bs = -Infinity;
  for (let i = 0; i < 200; i++) { // free spots 3–9 m behind the door: a view of the reception desk, or else the longest view through the hall
    const r = 3 + (i % 20) * .32, g = inn + (Math.floor(i / 20) - 4.5) * .2, x = c[0] + Math.cos(g) * r, y = c[1] + Math.sin(g) * r; if (!G.indoors(x, y) || (a.lobby && !pip(a.lobby.poly, x, y)) || G.room(x, y, .8, true) < .4 || G.blocked(x, y, c[0] - n[0] * .8, c[1] - n[1] * .8, ['wall', 'solid'], true)) continue; const free = G.room(x, y, .8, true);
    if (D) { const s = (G.blocked(x, y, ...D, ['wall', 'solid'], true) ? 0 : 6) - Math.abs(len([x, y], D) - 5) + Math.min(r, 8) * .4 - Math.abs(g - inn) * 1.5 + free; if (s > bs) { bs = s; best = { p: [x, y], look: [D[0], D[1], 1.9] }; } continue; }
    for (let k = -10; k <= 10; k++) { const h = inn + k * .13, see = d => G.ray(x, y, Math.cos(h + d), Math.sin(h + d), 18, hard, true), d = see(0), s = d + .5 * Math.min(see(.3), 12) + .5 * Math.min(see(-.3), 12) - Math.abs(r - 4.5) - Math.abs(k) * .12 + free * 2; if (s > bs) { bs = s; best = { p: [x, y], look: [x + Math.cos(h) * d, y + Math.sin(h) * d, 1.9] }; } }
  }
  return best || { p: [c[0] - n[0] * 5, c[1] - n[1] * 5], look: [c[0] - n[0] * 12, c[1] - n[1] * 12, 2] };
}


/** a place in the data: [x, y] or [x, y, z] | {office, at: "room"} = where one stands best in the room | {office, at: "window", side} = at the glass → {x, y, z, az, L} or null */
function place(world, p) { if (Array.isArray(p)) return p.length > 1 && p.every(Number.isFinite) ? { x: p[0], y: p[1], z: p[2] ?? null, az: null, L: null } : null; return !p?.office ? null : p.at === 'room' ? roomView(world, p.office) : spot(world, p.office, p.side); }
const deg = (v, d) => (Number.isFinite(v) ? v * D2R : d), pick = (v, d) => (Number.isFinite(v) ? v : d);
/** the kinds of tracks → rows [x, y, z, az, el, fov] or null. last = where the step before ends, inner = where the track before ends in the same step */
const KINDS = {
  keys: (w, t) => keyed(t.keys),
  arc: (w, t) => arc(t.c, t.r, t.a, t.z, t.look, t.fov),
  walk(w, t, last, inner) {
    const P = t.pts.map(p => place(w, p)), from = inner || last; if (P.some(p => !p)) return null; const L = w.lv[t.level] || P.find(p => p.L)?.L, end = P[P.length - 1]; if (!L) return null;
    return walk(L, P.map(p => [p.x, p.y]), { fov: t.fov, ahead: t.ahead, eye: t.eye ?? EYE, poi: t.poi || [], el: deg(t.el, 0), az0: t.az?.[0] === 'last' ? from?.[3] ?? null : deg(t.az?.[0], P[0].az), az1: deg(t.az?.[1], end.az) });
  },
  /** stand and look around: from az[0] to az[1], or `sweep` degrees to both sides of the place's own direction, or `turn` degrees to the side with the wider view */
  pan(w, t, last, inner) {
    const q = t.eye ? place(w, t.eye) : null, at = inner || last, L = q?.L || w.lv[w.inside(...(at || [0, 0, 1e9]).slice(0, 3))?.id]; if (t.eye && !q || !t.eye && !at) return null; const p = q && !inner ? [q.x, q.y, q.z ?? EYE] : at.slice(0, 3), mid = q?.az ?? at?.[3] ?? 0;
    const a0 = deg(t.az?.[0], t.sweep ? mid - t.sweep * D2R : inner ? inner[3] : mid), a1 = deg(t.az?.[1], t.sweep ? mid + t.sweep * D2R : t.turn ? L ? panTo({ L, x: q?.x ?? p[0], y: q?.y ?? p[1], az: mid }, t.turn * D2R) : mid + t.turn * D2R : a0), e0 = deg(t.el?.[0], inner?.[4] ?? 0), f0 = pick(t.fov?.[0], inner?.[5] ?? 64);
    return pan([...p, a0, e0, f0], [...p, a1, deg(t.el?.[1], e0), pick(t.fov?.[1], f0)], inner ? 40 : 60);
  },
  /** from a view of the open floor straight down between the walls to the best standing place of an office */
  drop(w, t) {
    const s = roomView(w, t.office), F = t.from, z = s?.L.ffl; if (!s || !F?.eye) return null; const A = F.eye, B = F.look, H = A[2] - z;
    return keyed([{ eye: A, look: B, fov: F.fov }, { eye: [lerp(A[0], s.x, .6), lerp(A[1], s.y, .62), z + H * 6 / 11], look: [lerp(B[0], s.lx, .6), lerp(B[1], s.ly, .6), z], fov: 52 }, { eye: [s.x - Math.cos(s.az) * .4, s.y - Math.sin(s.az) * .4, z + 7.5], look: [s.lx, s.ly, z + .6], fov: 60 }, { eye: [s.x, s.y, z + 3.6], look: [s.lx, s.ly, z + 1], fov: 64 }, { eye: [s.x, s.y, z + EYE], look: [s.lx, s.ly, z + EYE - .15], fov: 66 }])
      .map(r => { const k = 1 - smooth(3, 5, r[2] - z); r[0] = lerp(r[0], s.x, k); r[1] = lerp(r[1], s.y, k); return r; });
  },
};
const fine = r => r?.length > 1 && r.every(q => q.length === 6 && q.every(Number.isFinite));
/** one track of the data, or several that follow each other: a part that is not possible (an office that does not exist, no way through) is left out */
function rowsOf(world, T, last) { let all = null; for (const t of Array.isArray(T) ? T : [T]) { const r = KINDS[t?.kind]?.(world, t, last, all && all[all.length - 1]); if (fine(r)) all = all ? [...all, ...r.slice(1)] : r; } return all; }

/** storeys that a tour needs: those it names itself and those of its offices */
export function levelsOf(world, def) { const s = new Set(def.levels || []), add = v => { if (world.byId[v]) s.add(v); }, off = v => add(world.office(v)?.level); for (const q of def.steps) { add(q.set?.cutaway); add(q.set?.level); add(q.under); off(q.set?.office); off(q.office); for (const t of [q.track].flat()) { add(t?.level); off(t?.office); for (const p of [t?.eye, ...(t?.pts || [])]) off(p?.office); } } return [...s].filter(v => world.byId[v]); }

/** the tours of a building: data/tours.json, else one plain tour out of its views (data/shots.json). [] = none */
export function toursOf(world, file, shots) { const l = (Array.isArray(file?.tours) ? file.tours : []).filter(t => t?.id && t.steps?.length); if (l.length) return l; const t = plain(world, shots || {}); return t ? [t] : []; }
/** outside a slow arc about what the view shows, inside a slow look around */
function plain(world, shots) {
  const all = Object.entries(shots).filter(([k, s]) => k[0] !== '_' && s?.eye && s.look), of = inn => all.filter(([, s]) => (s.group === 'inside') === inn).slice(0, inn ? 3 : 4), steps = [...of(false), ...of(true)].map(([id, s]) => {
    const v = viewOf(s.eye, s.look, clamp(s.fov || 50, 30, 66)), base = { id, title_he: s.title_he || '', title_en: s.title_en || '', he: '', en: '', dur: 9, time: Number.isFinite(s.time) ? [s.time, s.time] : null, cut: true, levels: s.level };
    if (s.group === 'inside') return { ...base, track: { kind: 'pan', eye: s.eye, az: [v.az / D2R - 11, v.az / D2R + 11], el: [v.el / D2R, v.el / D2R], fov: [v.fov, v.fov] } };
    const [hx, hy] = world.home, d = Math.max(12, Math.hypot(s.eye[0] - hx, s.eye[1] - hy)), f = Math.min(d / Math.max(.2, Math.cos(v.el)), 500), F = [v.x + Math.cos(v.az) * Math.cos(v.el) * f, v.y + Math.sin(v.az) * Math.cos(v.el) * f, v.z + Math.sin(v.el) * f], r = Math.hypot(v.x - F[0], v.y - F[1]), a = Math.atan2(v.y - F[1], v.x - F[0]) / D2R;
    const T = g => ({ kind: 'arc', c: F.slice(0, 2), r: [r, r], a: [a - g, a + g], z: [v.z, v.z], look: [F, F], fov: [v.fov, v.fov * (g ? 1 : .94)] }), free = g => arc(F, [r, r], [a - g, a + g], [v.z, v.z], [F, F], [50, 50], 8).every(q => world.sdHull(q[0], q[1], q[2]) > 1.5 && q[2] > world.ground(q[0], q[1]) + 1); return { ...base, track: T([7, 3.5].find(free) || 0) };
  }); if (steps.length < 2) return null; return { id: 'plain', icon: 'building', name_he: 'סיור קצר', name_en: 'A short tour', about_he: 'הבניין, הסביבה ומה שבפנים', about_en: 'The building, its surroundings and the inside', levels: [...new Set(steps.map(s => s.levels).filter(Boolean))], steps: steps.map(({ levels, ...s }) => s) };
}

/** fastest pan of a tour (rad/s); ease = fraction of a step used for speeding up / slowing down */
const TURN = 36 * D2R; export const EASE = .3; const PEAK = 1 - EASE;
/** fastest travelling (m/s): walking indoors, walking outdoors; flights through the air have their own pace */
const PACE = { in: 2.5, out: 3.3 };
/** build all tracks of a tour (an entry of toursOf); the levels it needs must be loaded. Missing data shortens the tour instead of failing. */
export function buildTour(world, def) {
  if (!def) return null; const steps = []; let last = null;
  for (const s of def.steps) {
    if (s.office && !world.office(s.office)) continue; let rows = null; try { rows = rowsOf(world, s.track, last); } catch (e) { if (typeof console !== 'undefined') console.warn(`tour ${def.id}/${s.id}:`, e.message); } if (!rows) continue;
    if (last && !s.cut && !s.link && len(last, rows[0]) < 2.5) { const d = [0, 1, 2].map(k => last[k] - rows[0][k]), da = wrap(last[3] - rows[0][3]), de = last[4] - rows[0][4], df = last[5] - rows[0][5], n = Math.min(rows.length - 1, Math.max(8, Math.round(rows.length * .3))); for (let i = 0; i < n; i++) { const k = 1 - smooth(0, n, i), r = rows[i]; for (let q = 0; q < 3; q++) r[q] += d[q] * k; r[3] += da * k; r[4] += de * k; r[5] += df * k; } } // close small gaps between steps
    const inn = rows.some(r => world.inside(r[0], r[1], r[2])), low = rows.every(r => { const d = world.inside(r[0], r[1], r[2]); return r[2] - (d ? d.ffl : world.ground(r[0], r[1])) < 2.6; }), pace = low ? s.pace || (inn ? PACE.in : PACE.out) : Infinity;
    let turn = 22 * D2R, dur = s.dur, track; for (let k = 0; k < 12; k++) { // calm: never turning faster than TURN nor walking faster than PACE; a long way takes longer instead
      track = new Track(rows, { speed: 1, turn }); const peak = track.length / (dur * PEAK), lim = TURN / peak; if (peak > pace * 1.01) { dur = track.length / (pace * PEAK); turn = Math.min(turn, TURN / pace); continue; } if (turn <= lim * 1.01) break; turn = lim; }
    steps.push({ ...s, track, dur, metres: track.metres }); last = rows[rows.length - 1];
  }
  return steps.length ? { ...def, steps } : null;
}
export { clamp, resample };
