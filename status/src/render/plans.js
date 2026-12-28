// Phones (direct): two small tables of the plan. A pixel looks up what it would otherwise work out in a loop of its own:
// - how far it is from the glass line of its storey (outlineDistance() in glsl/uber_light.glsl.js goes through up to 36 corners of the outline): uPlanEdge, one layer per storey;
// - which room it is in and which pictures of that room are nearest (roomSeen() in glsl/probes.glsl.js went through up to 32 boxes and 12 pictures): uPlanRoom, one layer for the ground floor and one for the storey that is visited.
// Both cover the same piece of ground with the same cells. Pure arithmetic but for create(); test: test/plans.mjs
import * as THREE from 'three';
import { G } from './globals.js';

/** metres: size of a cell, corner of the table (x, -z of three.js = y of the plan); cells. place(): another house may need another corner or larger cells */
export let CELL = .16, X0 = -2, Y0 = -4; export const W = 476, H = 292, place = house => { ({ cell: CELL, x: X0, y: Y0 } = house.fit({ x: -2, y: -4, cell: .16, w: W, h: H })); }; const REACH = .25 /* the table holds distances from the line up to here, both ways */;

/** cells whose middle lies in a closed outline: call(j, first, last) for every piece of a line of cells */
export function spans(poly, call) {
  const n = poly.length, ys = poly.map(p => p[1]), j0 = Math.max(0, Math.floor((Math.min(...ys) - Y0) / CELL)), j1 = Math.min(H - 1, Math.ceil((Math.max(...ys) - Y0) / CELL)), cut = [];
  for (let j = j0; j <= j1; j++) { const y = Y0 + (j + .5) * CELL; cut.length = 0; for (let i = 0; i < n; i++) { const a = poly[i], b = poly[(i + 1) % n]; if ((a[1] > y) !== (b[1] > y)) cut.push((b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0]); }
    cut.sort((a, b) => a - b); for (let i = 0; i + 1 < cut.length; i += 2) { const f = Math.max(0, Math.ceil((cut[i] - X0) / CELL - .5)), l = Math.min(W - 1, Math.floor((cut[i + 1] - X0) / CELL - .5)); if (l >= f) call(j, f, l); } }
}
/** signed distance to the glass line of an outline (`line` metres inside of it), 0 outside .. 255 inside, 127.5 on the line; out: W x H bytes */
export function edges(poly, out, line = .157) {
  const D = new Float32Array(W * H).fill(1e9), inside = new Uint8Array(W * H), R = line + REACH + CELL, n = poly.length; spans(poly, (j, f, l) => inside.fill(1, j * W + f, j * W + l + 1));
  for (let i = 0; i < n; i++) {
    const a = poly[i], b = poly[(i + 1) % n], dx = b[0] - a[0], dy = b[1] - a[1], k = 1 / (dx * dx + dy * dy || 1e-9), clip = (v, m) => Math.min(m, Math.max(0, v));
    const i0 = clip(Math.floor((Math.min(a[0], b[0]) - R - X0) / CELL), W - 1), i1 = clip(Math.ceil((Math.max(a[0], b[0]) + R - X0) / CELL), W - 1), j0 = clip(Math.floor((Math.min(a[1], b[1]) - R - Y0) / CELL), H - 1), j1 = clip(Math.ceil((Math.max(a[1], b[1]) + R - Y0) / CELL), H - 1), far = R * Math.sqrt(dx * dx + dy * dy);
    for (let j = j0; j <= j1; j++) for (let q = i0; q <= i1; q++) { const wx = X0 + (q + .5) * CELL - a[0], wy = Y0 + (j + .5) * CELL - a[1]; if (Math.abs(wx * dy - wy * dx) > far) continue; const t = Math.min(1, Math.max(0, (wx * dx + wy * dy) * k)), x = wx - t * dx, y = wy - t * dy, d = x * x + y * y, o = j * W + q; if (d < D[o]) D[o] = d; }
  }
  for (let o = 0; o < out.length; o++) { const d = (inside[o] ? 1 : -1) * Math.sqrt(D[o]) - line; out[o] = Math.round(Math.min(1, Math.max(0, d / (2 * REACH) + .5)) * 255); }
  return out;
}
/** rooms of a storey. offices: [{ poly, rooms }], common: rooms (the smallest first, both); a room: { box: [x0, y0, x1, y1] of the plan, at: its line in the table of probes.js, pics: [[line, x, y], …] } → per cell line of the room | nearest
 *  picture << 10 | the next one << 20, 0 = none. An office whose rooms have no pictures (another layout) keeps its cells empty */
export function rooms(offices, common, out = new Uint32Array(W * H)) {
  const own = new Uint8Array(W * H), id = new Uint16Array(W * H), all = [null], cell = (v, o) => (v - o) / CELL - .5; out.fill(0);
  /** cells of a box that belong to office g (0: to none). The larger rooms first: the smaller ones lie in them */
  const fill = (r, g, n, grow) => { const [x0, y0, x1, y1] = r.box, i0 = Math.max(0, Math.ceil(cell(x0 - grow, X0))), i1 = Math.min(W - 1, Math.floor(cell(x1 + grow, X0))), j0 = Math.max(0, Math.ceil(cell(y0 - grow, Y0))), j1 = Math.min(H - 1, Math.floor(cell(y1 + grow, Y0))); for (let j = j0; j <= j1; j++) for (let o = j * W + i0, e = j * W + i1; o <= e; o++) if (own[o] === g) id[o] = n; };
  offices.forEach((o, i) => { if (o.poly?.length > 2) spans(o.poly, (j, f, l) => own.fill(i + 1, j * W + f, j * W + l + 1)); });
  const put = (list, g) => { const from = all.length; for (const r of list) all.push(r); for (const grow of g ? [0] : [.4 /* doorways and walls: the room beside them */, 0]) for (let k = list.length - 1; k >= 0; k--) fill(list[k], g, from + k, grow); return from; };
  put(common, 0);
  offices.forEach((o, i) => { if (!o.rooms.length || !(o.poly?.length > 2)) return; const from = put(o.rooms, i + 1); // what lies between the rooms: the nearest one
    spans(o.poly, (j, f, l) => { const y = Y0 + (j + .5) * CELL; for (let q = f; q <= l; q++) { const c = j * W + q; if (id[c] || own[c] !== i + 1) continue; const x = X0 + (q + .5) * CELL; let best = 1e9; o.rooms.forEach((r, k) => { const [x0, y0, x1, y1] = r.box, d = Math.max(x0 - x, x - x1, 0) + Math.max(y0 - y, y - y1, 0); if (d < best) { best = d; id[c] = from + k; } }); } }); });
  for (let j = 0, c = 0; j < H; j++) for (let i = 0; i < W; i++, c++) {
    const r = all[id[c]]; if (!r?.pics.length) continue; let a = r.pics[0][0], b = a;
    if (r.pics.length > 1) { const x = X0 + (i + .5) * CELL, y = Y0 + (j + .5) * CELL; let p = 1e9, q = 1e9; for (const [k, px, py] of r.pics) { const d = (px - x) * (px - x) + (py - y) * (py - y); if (d < p) { q = p; b = a; p = d; a = k; } else if (d < q) { q = d; b = k; } } }
    out[c] = (r.at | a << 10 | b << 20) >>> 0;
  }
  return out;
}

/** uniforms, always there: before the tables have come every place is far outside and in no room */
export const planUniforms = () => { const tex = (Type, format, type, internal, n) => { const t = new THREE.DataArrayTexture(new Type(n), 1, 1, n); t.format = format; t.type = type; t.internalFormat = internal; t.unpackAlignment = 1; t.needsUpdate = true; return t; };
  const e = tex(Uint8Array, THREE.RedFormat, THREE.UnsignedByteType, 'R8', 12), r = tex(Uint32Array, THREE.RedIntegerFormat, THREE.UnsignedIntType, 'R32UI', 2); return { uPlanEdge: { value: e }, uPlanRoom: { value: r }, uPlanXf: { value: new THREE.Vector4(1 / CELL, -1 / CELL, -X0 / CELL, -Y0 / CELL) } }; };

/** U: uniforms of the family, outlines: per storey */
export function createPlans(U) {
  const E = U.uPlanEdge.value, R = U.uPlanRoom.value; let sig = '', whole = true /* the card has not got both layers yet */; R.onUpdate = () => { whole = R.image.width !== W; };
  const grow = (t, Type, n) => { t.dispose(); t.image = { data: new Type(W * H * n), width: W, height: H, depth: n }; t.needsUpdate = true; };
  return {
    /** the outlines are known (or have changed) */
    outlines(list) {
      const s = JSON.stringify(list); if (s === sig) return; sig = s; const done = new Map(); E.minFilter = E.magFilter = THREE.LinearFilter; if (E.image.width !== W) grow(E, Uint8Array, 12); else E.needsUpdate = true;
      list.slice(0, 12).forEach((o, i) => { const k = JSON.stringify(o), part = E.image.data.subarray(i * W * H, (i + 1) * W * H), old = done.get(k); if (old) part.set(old); else done.set(k, edges(o, part, G.uHouseBay?.value.w)); });
    },
    /** slot 0: the ground floor, 1: the storey that is visited */
    rooms(slot, offices, common) { if (R.image.width !== W) { grow(R, Uint32Array, 2); whole = true; } else if (!whole) R.addLayerUpdate(slot); rooms(offices, common, R.image.data.subarray(slot * W * H, (slot + 1) * W * H)); R.needsUpdate = true; },
  };
}
