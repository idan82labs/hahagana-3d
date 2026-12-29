// What the floors do, without any rendering: explode offsets, what is visible in the cutaway, which shell a floor uses. Tested by ../test/logic.mjs.
export const GAP = 5; // metres between two floors when fully exploded (navigation uses the same value)
const ease = t => t * t * (3 - 2 * t), sat = t => Math.min(1, Math.max(0, t));

/** lift of every floor in metres for explode = 0..1. The gaps open from the top, never close below zero, so floors cannot run into each other. from: position of the ground floor; it stays where it is, and so do the basements */
export function offsets(n, explode, { gap = GAP, stagger = .6, from = 0, out = new Float64Array(n) } = {}) {
  const e = sat(explode); let y = 0; out.fill(0, 0, from + 1);
  for (let i = from + 1; i < n; i++) { y += gap * ease(sat(e * (1 + stagger) - stagger * (n - 1 - i) / Math.max(1, n - 2 - from))); out[i] = y; }
  return out;
}
/** per floor: visible, open = seen from above without its ceiling. `cutaway` = id of the last visible floor or null, roof: position of the storey that has no ceiling (-1 = none) */
export function floorState(ids, { cutaway = null, explode = 0, limit, roof = ids.length - 1 } = {}, out = []) {
  const c = cutaway ? ids.indexOf(cutaway) : -1, apart = explode > .5, shown = limit ?? (c < 0 ? ids.length - 1 : c);
  ids.forEach((id, i) => { const s = out[i] ??= {}; s.visible = i <= shown; s.open = i !== roof && ((i === c && shown <= c) || apart); });
  return out;
}
/** next value of `limit` on its way to `goal`: storeys go one after the other from the top (and come back from below), about .4 s for the whole building */
export const peel = (limit, goal, dt) => { const d = goal - limit, s = dt * (9 + 3.5 * Math.abs(d)); return Math.abs(d) <= s ? goal : limit + Math.sign(d) * s; };
/** plans to try for a floor, best first: its own, then the nearest one (lower floors first) of the same family (plans: those of the storeys with the usual façade, from below) */
export function standIns(plan, plans = []) {
  if (!plans.includes(plan)) return [plan]; const i = plans.indexOf(plan); return [...plans].sort((a, b) => Math.abs(plans.indexOf(a) - i) - Math.abs(plans.indexOf(b) - i) || plans.indexOf(a) - plans.indexOf(b));
}
/** what has to be added to the office indices of plan `from` to get those of floor `to` (floors 6-10 share one shell) */
export function officeShift(offices, from, to) {
  if (from === to || !offices?.length) return 0; const at = l => offices.filter(o => o.level === l), a = at(from), b = at(to); if (!a.length || !b.length) return 0;
  const no = o => String(o.no ?? o.id.split('-').pop()).replace(/^0+(?=.)/, ''); for (const o of a) { const q = b.find(p => no(p) === no(o)); if (q) return q.index - o.index; } return Math.min(...b.map(o => o.index)) - Math.min(...a.map(o => o.index));
}
export const inPoly = (p, x, y) => { let c = false; for (let i = 0, j = p.length - 1; i < p.length; j = i++) { const a = p[i], b = p[j]; if ((a[1] > y) !== (b[1] > y) && x < (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0]) c = !c; } return c; };
/** distance of a point to the nearest of the segments [[ax,ay],[bx,by]] */
export function toSegments(segs, x, y) { let m = Infinity; for (const [a, b] of segs) { const dx = b[0] - a[0], dy = b[1] - a[1], l = dx * dx + dy * dy || 1e-9, t = sat(((x - a[0]) * dx + (y - a[1]) * dy) / l); m = Math.min(m, Math.hypot(x - a[0] - t * dx, y - a[1] - t * dy)); } return m; }
/** quick form for many points: (x, y) -> distance to the outline, 0 outside */
export function depthIn(poly) {
  const n = poly.length, S = new Float64Array(n * 5); poly.forEach((a, i) => { const b = poly[(i + 1) % n], dx = b[0] - a[0], dy = b[1] - a[1]; S.set([a[0], a[1], dx, dy, 1 / (dx * dx + dy * dy || 1e-9)], i * 5); });
  return (x, y) => {
    let m = Infinity, c = false; for (let i = 0; i < n * 5; i += 5) { const px = x - S[i], py = y - S[i + 1], dx = S[i + 2], dy = S[i + 3]; let t = (px * dx + py * dy) * S[i + 4]; t = t < 0 ? 0 : t > 1 ? 1 : t; const ex = px - t * dx, ey = py - t * dy, d = ex * ex + ey * ey; if (d < m) m = d; if ((py < 0) !== (py < dy) && px < dx * py / dy) c = !c; }
    return c ? Math.sqrt(m) : 0;
  };
}
/** metres behind the glass that cannot be seen from the street (furniture deeper inside is only drawn on floors nearby) */
export const deepLimit = tier => ({ low: 6, medium: 7.5 })[tier] || 9;
/** longest edge in metres where the light is read per vertex from the volume of the interiors (cutLong in parts.js) */
export const longest = tier => ({ low: 4.4, medium: 3.3 })[tier] || 2.2;
/** metres from the façade up to which things are drawn. facade: seals, thin rails, frames of partitions (1-5 cm wide) · shop: goods and lamp bodies on the ground floor · open: the same on floors open for a look from above · deep: furniture far behind the glass */
export const reachOf = tier => ({ low: { facade: 10, shop: 25, open: 25, deep: 3 }, medium: { facade: 18, shop: 45, open: 45, deep: 6 }, ultra: { facade: 50, shop: 120, open: 100, deep: 14 } })[tier] || { facade: 30, shop: 75, open: 70, deep: 10 };
/** slope of the flattest line of sight from a camera (x, y, z above the floor) over an edge of height `top` around `poly`: what lies behind the edge is seen if (its height - top) / (its distance from the edge) is larger */
export function sightSlope(poly, x, y, z, top) {
  if (inPoly(poly, x, y)) return -Infinity; let near = Infinity, far = 0; poly.forEach((a, i) => { near = Math.min(near, toSegments([[a, poly[(i + 1) % poly.length]]], x, y)); far = Math.max(far, Math.hypot(x - a[0], y - a[1])); }); return z < top ? (top - z) / far : (top - z) / Math.max(near, .5);
}

// ---------- the façade in bays along the outline: only those that a camera can see are drawn
/** poly: outline, counter-clockwise -> { n, x, y (centre), r (half width), nx, ny, d (outer plane of the side), at(x, y) -> bay }. Narrow pieces (returns, end faces of walls) belong to the side they are seen from */
export function baysOf(poly, len = 3) {
  const N = poly.length, S = poly.map((a, i) => { const b = poly[(i + 1) % N], dx = b[0] - a[0], dy = b[1] - a[1], l = Math.hypot(dx, dy) || 1e-9; return { a, b, l, nx: dy / l, ny: -dx / l }; }), main = S.map(s => s.l >= 4), dot = (s, t) => s.nx * t.nx + s.ny * t.ny, step = (i, k) => { do i = (i + k + N) % N; while (!main[i]); return i; }; if (main.filter(Boolean).length < 2) return null;
  S.forEach((s, i) => { if (main[i]) { s.m = i; return; } const p = step(i, -1), q = step(i, 1); s.m = dot(S[p], S[q]) > .99 || dot(S[p], s) >= dot(S[q], s) ? p : q; }); // side of a narrow piece
  let g = 0; S.forEach((s, i) => { if (main[i]) s.g = i && dot(S[step(i, -1)], s) > .99 && step(i, -1) < i ? S[step(i, -1)].g : g++; }); const far = []; S.forEach((s, i) => { if (main[i]) far[s.g] = Math.max(far[s.g] ?? -Infinity, s.a[0] * s.nx + s.a[1] * s.ny); }); // runs of parallel pieces form one side, its outermost line counts
  const x = [], y = [], r = [], nx = [], ny = [], d = []; for (const s of S) { const n = s.l < 1.2 ? 0 : Math.max(1, Math.round(s.l / len)), m = S[s.m]; s.first = x.length; s.n = n; for (let k = 0; k < n; k++) { const t = (k + .5) / n; x.push(s.a[0] + (s.b[0] - s.a[0]) * t); y.push(s.a[1] + (s.b[1] - s.a[1]) * t); r.push(s.l / n / 2); nx.push(m.nx); ny.push(m.ny); d.push(far[m.g]); } }
  const n = x.length; S.forEach((s, i) => { if (!s.n) s.first = (S[(i + N - 1) % N].m === s.m ? s.first + n - 1 : s.first) % n; });
  return { n, x, y, r, nx, ny, d, at(px, py) { let best = Infinity, b = 0; for (const s of S) { const dx = s.b[0] - s.a[0], dy = s.b[1] - s.a[1], t = sat(((px - s.a[0]) * dx + (py - s.a[1]) * dy) / (s.l * s.l)), e = Math.hypot(px - s.a[0] - t * dx, py - s.a[1] - t * dy); if (e < best) { best = e; b = s.n ? s.first + Math.min(s.n - 1, Math.floor(t * s.n)) : s.first; } } return b; } };
}
/** bays seen from (x, y): 1 = from outside, 2 = through the building within `through` metres (glass corners), 0 = not. in: length of the line inside, k: where it enters (0..1), both per bay */
export function baysFrom(bays, poly, x, y, through = 0, out = { see: new Uint8Array(bays.n), k: new Float32Array(bays.n) }) {
  const N = poly.length; for (let b = 0; b < bays.n; b++) {
    out.k[b] = 1; if (x * bays.nx[b] + y * bays.ny[b] > bays.d[b] - .6) { out.see[b] = 1; continue; } out.see[b] = 0; if (!through) continue; const ex = bays.x[b] - x, ey = bays.y[b] - y, l = Math.hypot(ex, ey); let t0 = 1;
    for (let i = 0; i < N; i++) { const p = poly[i], q = poly[(i + 1) % N], dx = q[0] - p[0], dy = q[1] - p[1], w = ex * dy - ey * dx; if (Math.abs(w) < 1e-9) continue; const t = ((p[0] - x) * dy - (p[1] - y) * dx) / w, u = ((p[0] - x) * ey - (p[1] - y) * ex) / w; if (u >= 0 && u <= 1 && t > 0 && t < t0) t0 = t; }
    if ((1 - t0) * l <= through) { out.see[b] = 2; out.k[b] = t0; }
  } return out;
}
/** shortest run of neighbouring bays (around the corner allowed) that holds all marked ones: [first, count] */
export function runOf(on, out = [0, 0]) {
  const n = on.length; let last = -1, first = -1, gap = 0, at = 0; for (let i = 0; i < n; i++) if (on[i]) { if (last < 0) first = i; else if (i - last > gap) { gap = i - last; at = i; } last = i; } if (last < 0) { out[0] = out[1] = 0; return out; }
  const wrap = first + n - last; if (wrap >= gap) { out[0] = first; out[1] = last - first + 1; } else { out[0] = at; out[1] = n - gap + 1; } return out;
}
