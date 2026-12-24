// Stand-in data for the interface: used only while data/offices.json, data/plan/*.json or data/layouts/*.json are missing, and by the
// interface tests. Outlines were eyeballed from the brochure (about ±0.3 m), furniture is filled in by a small generator.
// Same schemas as CONTRACT.md 3.1–3.3. The panels carry a "sample data" tag whenever this file is in use.
const r2 = v => Math.round(v * 100) / 100;
const page = (ox, oy, m) => (...q) => { const o = []; for (let i = 0; i < q.length; i += 2) o.push([r2((q[i] - ox) * m), r2((oy - q[i + 1]) * m)]); return o; };
const A = page(265, 1026, .0406468), B = page(285, 1021, .0414299), C = page(285, 999, .0423168); // floor 2, floors 6–10, floor 4

const F2 = {
  outline: A(265, 1026, 648, 1026, 648, 972, 850, 972, 850, 1026, 2013, 1026, 1755, 352, 1010, 352, 1010, 86, 265, 360),
  slab: A(265, 1026, 2013, 1026, 1755, 352, 1066, 352, 1066, 65, 265, 360),
  offices: { // no: [printed m², sides, polygon, door]
    1: [53, 'NE', A(1025, 590, 1160, 590, 1160, 352, 1025, 352), A(1085, 590)[0]],
    2: [75, 'NE', A(1160, 590, 1272, 590, 1272, 565, 1358, 565, 1358, 352, 1160, 352), A(1212, 590)[0]],
    3: [60, 'NE', A(1470, 590, 1520, 590, 1520, 352, 1358, 352, 1358, 565, 1470, 565), A(1495, 590)[0]],
    4: [101, 'NE SE', A(1520, 590, 1587, 590, 1587, 577, 1841, 577, 1755, 352, 1520, 352), A(1562, 590)[0]],
    5: [59, 'SE', A(1587, 706, 1890, 706, 1841, 577, 1587, 577), A(1587, 690)[0]],
    6: [66, 'SE', A(1587, 830, 1938, 830, 1890, 706, 1587, 706), A(1587, 806)[0]],
    7: [111, 'SE SW', A(1676, 1026, 2013, 1026, 1938, 830, 1587, 830, 1587, 912, 1676, 912), A(1587, 860)[0]],
    8: [52, 'SW', A(1466, 1026, 1676, 1026, 1676, 912, 1587, 912, 1587, 877, 1440, 877, 1440, 975, 1466, 975), A(1548, 877)[0]],
    9: [77, 'SW', A(1268, 1026, 1466, 1026, 1466, 975, 1440, 975, 1440, 877, 1515, 877, 1515, 798, 1268, 798), A(1515, 828)[0]],
    10: [195, 'SW', A(958, 1026, 1268, 1026, 1268, 650, 958, 650), A(1030, 650)[0]],
    11: [121, 'SW', A(850, 1026, 958, 1026, 958, 650, 850, 650, 850, 770, 690, 770, 690, 972, 850, 972), A(690, 800)[0]],
    12: [77, 'SW', A(436, 1026, 640, 1026, 640, 768, 467, 768, 467, 960, 436, 960), A(640, 830)[0]],
    13: [63, 'NW SW', A(265, 1026, 436, 1026, 436, 960, 467, 960, 467, 832, 265, 832), A(445, 832)[0]],
    14: [65, 'NW', A(265, 832, 435, 832, 435, 595, 330, 595, 330, 583, 265, 583), A(435, 690)[0]],
    15: [91, 'NW N', A(265, 583, 330, 583, 330, 592, 467, 592, 467, 350, 453, 291, 265, 360), A(452, 592)[0]],
    16: [47, 'N', A(467, 385, 635, 385, 635, 340, 687, 340, 687, 260, 672, 210, 453, 291, 467, 350), A(635, 362)[0]],
    17: [55, 'N', A(707, 387, 850, 387, 850, 235, 828, 153, 672, 210, 687, 260, 687, 340, 707, 340), A(707, 362)[0]],
    18: [136, 'N SE', A(850, 590, 1025, 590, 1025, 352, 1010, 352, 1010, 86, 828, 153, 850, 235), A(905, 590)[0]],
  },
  rooms: [
    ['corridor', 98, A(432, 650, 850, 650, 850, 590, 707, 590, 707, 385, 687, 340, 635, 340, 635, 535, 610, 572, 467, 572, 432, 595)],
    ['corridor', 74, A(850, 650, 1587, 650, 1587, 590, 850, 590)], ['corridor', 21, A(640, 972, 690, 972, 690, 660, 640, 660)], ['corridor', 25, A(1520, 877, 1587, 877, 1587, 650, 1520, 650)],
    ['mamad', 32, A(490, 572, 610, 572, 610, 535, 563, 535, 563, 385, 467, 385, 467, 535, 490, 535)], ['mamad', 24, A(1336, 797, 1520, 797, 1520, 718, 1336, 718)],
    ['wc_m', 22, A(467, 768, 632, 768, 632, 668, 467, 668)], ['wc_f', 21, A(707, 768, 850, 768, 850, 680, 707, 680)],
    ['stairs', 22, A(778, 590, 848, 590, 848, 387, 778, 387)], ['stairs', 18, A(1375, 716, 1536, 716, 1536, 650, 1375, 650)],
    ['balcony_shared', 18, A(648, 1026, 850, 1026, 850, 972, 648, 972)], ['balcony_assigned', 24, A(1013, 350, 1066, 350, 1066, 65, 1013, 85)],
  ],
  shafts: [A(567, 455, 635, 455, 635, 390, 567, 390), A(588, 520, 635, 520, 635, 460, 588, 460), A(707, 455, 776, 455, 776, 390, 707, 390), A(707, 520, 752, 520, 752, 460, 707, 460), A(1271, 796, 1336, 796, 1336, 722, 1271, 722)],
  stairs: [[A(780, 512, 846, 512, 846, 415, 780, 415), [0, 1]], [A(1410, 712, 1480, 712, 1480, 654, 1410, 654), [1, 0]]],
};
const F4 = { // 11 offices, brochure page 20
  outline: C(285, 999, 652, 999, 652, 945, 848, 945, 848, 999, 1964, 999, 1707, 352, 1003, 352, 1003, 91, 285, 360),
  slab: C(285, 999, 1964, 999, 1707, 352, 1051, 352, 1051, 72, 285, 360),
  offices: {
    1: [201, 'NE', C(1003, 580, 1248, 580, 1248, 556, 1437, 556, 1437, 580, 1508, 580, 1508, 352, 1003, 352), C(1026, 580)[0]],
    2: [95, 'NE SE', C(1508, 580, 1552, 580, 1552, 570, 1793, 570, 1707, 352, 1508, 352), C(1530, 580)[0]],
    3: [88, 'SE', C(1552, 749, 1864, 749, 1793, 570, 1552, 570), C(1552, 672)[0]],
    4: [140, 'SE SW', C(1640, 999, 1964, 999, 1864, 749, 1552, 749, 1552, 852, 1640, 852), C(1552, 812)[0]],
    5: [52, 'SW', C(1438, 999, 1640, 999, 1640, 852, 1438, 852), C(1504, 852)[0]],
    6: [83, 'SW', C(1246, 999, 1438, 999, 1438, 852, 1487, 852, 1487, 779, 1246, 779), C(1487, 812)[0]],
    7: [194, 'SW', C(949, 999, 1246, 999, 1246, 635, 949, 635), C(1012, 635)[0]],
    8: [121, 'SW', C(848, 999, 949, 999, 949, 635, 841, 635, 841, 750, 707, 750, 707, 835, 692, 835, 692, 945, 848, 945), C(700, 800)[0]],
    9: [202, 'NW SW', C(285, 999, 646, 999, 646, 803, 480, 803, 480, 642, 445, 642, 445, 583, 343, 583, 343, 573, 285, 573), C(480, 790)[0]],
    10: [90, 'NW N', C(285, 573, 343, 573, 343, 583, 477, 583, 477, 385, 452, 297, 285, 360), C(462, 583)[0]],
    11: [235, 'N SE', C(477, 385, 640, 385, 640, 326, 707, 326, 707, 385, 848, 385, 848, 580, 1003, 580, 1003, 91, 452, 297), C(673, 326)[0]],
  },
  rooms: [
    ['corridor', 112, C(445, 660, 848, 660, 848, 580, 707, 580, 707, 326, 640, 326, 640, 512, 612, 512, 612, 560, 477, 560, 477, 583, 445, 583)], ['corridor', 73, C(848, 635, 1552, 635, 1552, 580, 848, 580)], ['corridor', 35, C(480, 803, 646, 803, 646, 945, 692, 945, 692, 835, 707, 835, 707, 750, 480, 750)], ['corridor', 25, C(1487, 852, 1552, 852, 1552, 635, 1487, 635)],
    ['mamad', 32, C(505, 560, 612, 560, 612, 512, 570, 512, 570, 385, 478, 385, 478, 525, 505, 525)], ['mamad', 24, C(1318, 779, 1487, 779, 1487, 705, 1318, 705)], ['wc_m', 23, C(480, 748, 637, 748, 637, 660, 480, 660)], ['wc_f', 21, C(710, 748, 841, 748, 841, 668, 710, 668)], ['stairs', 22, C(776, 580, 846, 580, 846, 385, 776, 385)], ['stairs', 18, C(1350, 700, 1487, 700, 1487, 640, 1350, 640)],
    ['balcony_shared', 18, C(652, 999, 848, 999, 848, 945, 652, 945)], ['balcony_assigned', 24, C(1003, 352, 1051, 352, 1051, 72, 1003, 91)],
  ],
  shafts: [C(572, 448, 637, 448, 637, 385, 572, 385), C(590, 508, 637, 508, 637, 452, 590, 452), C(709, 448, 772, 448, 772, 385, 709, 385), C(709, 508, 755, 508, 755, 452, 709, 452), C(1251, 775, 1311, 775, 1311, 702, 1251, 702)],
  stairs: [[C(778, 505, 844, 505, 844, 412, 778, 412), [0, 1]], [C(1375, 698, 1445, 698, 1445, 642, 1375, 642), [1, 0]]],
};
const F6 = {
  outline: B(285, 1021, 655, 1021, 655, 968, 857, 968, 857, 1021, 1996, 1021, 1744, 365, 1015, 365, 1015, 107, 285, 372),
  slab: B(285, 1021, 1996, 1021, 1744, 365, 1066, 365, 1066, 85, 285, 372),
  offices: {
    1: [235, 'N SE', B(480, 393, 645, 393, 645, 340, 716, 340, 716, 393, 857, 393, 857, 594, 1018, 594, 1018, 365, 1015, 365, 1015, 107, 480, 301), B(680, 340)[0]],
    2: [201, 'NE', B(1018, 594, 1265, 594, 1265, 570, 1533, 570, 1533, 365, 1018, 365), B(1080, 594)[0]],
    3: [380, 'NE SE SW', B(1533, 1021, 1996, 1021, 1744, 365, 1533, 365), B(1533, 628)[0]],
    4: [421, 'SW', B(857, 1021, 1533, 1021, 1533, 800, 1265, 800, 1265, 650, 857, 650, 857, 770, 700, 770, 700, 968, 857, 968), B(1022, 650)[0]],
    5: [311, 'NW SW N', B(285, 1021, 655, 1021, 655, 770, 485, 770, 485, 660, 445, 660, 445, 598, 480, 575, 480, 301, 285, 372), B(445, 628)[0]],
  },
  rooms: [
    ['corridor', 109, B(445, 660, 857, 660, 857, 594, 716, 594, 716, 340, 645, 340, 645, 540, 615, 572, 480, 575, 445, 598)], ['corridor', 66, B(857, 650, 1533, 650, 1533, 594, 857, 594)],
    ['corridor', 16, B(655, 968, 700, 968, 700, 660, 655, 660)], ['mamad', 34, B(508, 572, 615, 572, 615, 520, 575, 520, 575, 397, 483, 397, 483, 540, 508, 540)], ['mamad', 25, B(1338, 797, 1512, 797, 1512, 722, 1338, 722)],
    ['wc_m', 23, B(485, 766, 645, 766, 645, 680, 485, 680)], ['wc_f', 21, B(720, 766, 852, 766, 852, 686, 720, 686)], ['stairs', 22, B(785, 545, 855, 545, 855, 397, 785, 397)], ['stairs', 18, B(1368, 716, 1500, 716, 1500, 654, 1368, 654)],
    ['balcony_shared', 19, B(657, 1021, 857, 1021, 857, 968, 657, 968)], ['balcony_assigned', 25, B(1018, 360, 1066, 360, 1066, 85, 1018, 103)],
  ],
  shafts: [B(716, 458, 780, 458, 780, 397, 716, 397), B(716, 523, 762, 523, 762, 463, 716, 463), B(1268, 797, 1332, 797, 1332, 722, 1268, 722)],
  stairs: [[B(787, 508, 853, 508, 853, 425, 787, 425), [0, 1]]],
};
const NORMAL = { SW: [0, -1], NE: [0, 1], NW: [-1, 0], SE: [.934, .358], N: [-.347, .938] }, NAME = { corridor: 'מבואה', mamad: 'ממ״ק', wc_m: 'שירותי גברים', wc_f: 'שירותי נשים', stairs: 'מדרגות', balcony_shared: 'מרפסת משותפת', balcony_assigned: 'מרפסת משויכת' };

// --- geometry -----------------------------------------------------------------------------------------------------------------------
const pip = (P, x, y) => { let c = false; for (let i = 0, j = P.length - 1; i < P.length; j = i++) if ((P[i][1] > y) !== (P[j][1] > y) && x < (P[j][0] - P[i][0]) * (y - P[i][1]) / (P[j][1] - P[i][1]) + P[i][0]) c = !c; return c; };
const cross = (a, b, c, d) => { const o = (p, q, r) => Math.sign((q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])); return o(a, b, c) !== o(a, b, d) && o(c, d, a) !== o(c, d, b); };
const rectIn = (P, x0, y0, x1, y1) => { const R = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]; if (!R.every(p => pip(P, ...p))) return false; for (let i = 0, j = P.length - 1; i < P.length; j = i++) for (let k = 0; k < 4; k++) if (cross(P[j], P[i], R[k], R[(k + 1) % 4])) return false; return true; };

/** fills one office: rectangles are placed greedily, closest to a wish position, without overlaps */
function fill(P, sides, door, kind) {
  const xs = P.map(p => p[0]), ys = P.map(p => p[1]), bx = [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)], used = [], walls = [], doors = [], items = [], zones = [];
  const cost = { SW: (x, y) => y, NE: (x, y) => -y, NW: x => x, SE: x => -x, N: (x, y) => -y + .3 * x, door: (x, y) => Math.hypot(x - door[0], y - door[1]) * 1.2, far: (x, y) => -Math.hypot(x - door[0], y - door[1]) };
  const spot = (w, d, wish, gap = .12) => {
    let best = null, bc = 1e9; const f = cost[wish] || cost.SW;
    for (let x = bx[0] + gap; x + w <= bx[2]; x += .25) for (let y = bx[1] + gap; y + d <= bx[3]; y += .25) {
      const c = f(x + w / 2, y + d / 2) + .02 * (x - bx[0]); if (c >= bc) continue;
      if (Math.hypot(x + w / 2 - door[0], y + d / 2 - door[1]) < 1.5 && wish !== 'door') continue;
      if (used.some(u => x < u[2] && x + w > u[0] && y < u[3] && y + d > u[1]) || !rectIn(P, x, y, x + w, y + d)) continue; best = [x, y, x + w, y + d]; bc = c;
    }
    if (best) used.push(best); return best;
  };
  const add = (id, x, y, rot = 0, wd) => items.push({ id, p: [r2(x), r2(y)], rot: Math.round(rot), z: 0, ...(wd ? { wd } : {}) });
  const box = ([x0, y0, x1, y1]) => [[r2(x0), r2(y0)], [r2(x1), r2(y0)], [r2(x1), r2(y1)], [r2(x0), r2(y1)]];
  const room = (w, d, side, zone) => { // partition on the inner sides only; the façade closes the room
    const flat = side === 'NW' || side === 'SE', q = spot(flat ? d : w, flat ? w : d, side, .05); if (!q) return null; const c = box(q), open = { SW: 0, SE: 1, NE: 2, N: 2, NW: 3 }[side] ?? 0;
    for (let i = 0; i < 4; i++) if (i !== open) walls.push({ id: `f${walls.length}`, kind: i === (open + 2) % 4 ? 'partition_glass' : 'partition', a: c[i], b: c[(i + 1) % 4], t: .1 });
    const o = (open + 2) % 4, a = c[o], b = c[(o + 1) % 4], k = .55 / Math.hypot(b[0] - a[0], b[1] - a[1]) + .02; doors.push({ id: `d${doors.length}`, kind: 'glass', wall: walls.at(-1).id, c: [r2(a[0] + (b[0] - a[0]) * k), r2(a[1] + (b[1] - a[1]) * k)], w: .9, h: 2.1, hinge: a, open_to: null });
    zones.push({ kind: zone, poly: c }); return { q, x: (q[0] + q[2]) / 2, y: (q[1] + q[3]) / 2, rot: { SW: 0, NE: 180, N: 180, NW: 270, SE: 90 }[side] ?? 0 };
  };
  const around = (t, r, n, x, y) => { add(t, x, y); for (let i = 0; i < n; i++) { const a = i / n * 2 * Math.PI; add('chair_meeting', x + Math.cos(a) * r, y + Math.sin(a) * r, a * 180 / Math.PI + 90); } };
  const table = (x, y, n, flat) => { const L = Math.max(1.8, n / 2 * .72), k = Math.floor((n - 2) / 2); add('table_meeting', x, y, flat ? 90 : 0, [r2(L), 1.1]); for (let i = 0; i < k; i++) { const u = (i - (k - 1) / 2) * .7; for (const s of [-1, 1]) add('chair_meeting', x + (flat ? s * .85 : u), y + (flat ? u : s * .85), flat ? (s > 0 ? 90 : 270) : (s > 0 ? 180 : 0)); } for (const s of [-1, 1]) add('chair_meeting', x + (flat ? 0 : s * (L / 2 + .35)), y + (flat ? s * (L / 2 + .35) : 0), flat ? (s > 0 ? 180 : 0) : (s > 0 ? 90 : 270)); };
  const at = (R, u, v) => { const a = R.rot * Math.PI / 180, c = Math.cos(a), s = Math.sin(a); return [R.x + u * c - v * s, R.y + u * s + v * c]; };
  const priv = side => { const R = room(3, 3.6, side, 'private'); if (!R) return false; add('desk_exec', ...at(R, 0, -.35), R.rot); add('chair_task', ...at(R, 0, -1.05), R.rot); for (const s of [-.5, .5]) add('chair_visitor', ...at(R, s, .5), R.rot + 180); add('cabinet_low', ...at(R, -1.2, -.9), R.rot + 90); return true; };
  const meet = (n, side) => { const L = Math.max(3.4, n / 2 * .72 + 1.9), R = room(L, 3.5, side, 'meeting'); if (R) table(R.x, R.y, n, R.rot % 180 !== 0); return !!R; };
  const bench = () => { const q = spot(3.4, 3.3, sides[0]); if (!q) return false; const x = q[0] + .9, y = q[1] + 1.65; for (const i of [0, 1.6]) { add('desk_bench', x + i, y - .4); add('chair_task', x + i, y - 1.1); add('desk_bench', x + i, y + .4, 180); add('chair_task', x + i, y + 1.1, 180); } return true; };
  const service = () => { const q = spot(2.5, 1.5, 'far'); if (q) { add('kitchen_counter', (q[0] + q[2]) / 2, q[3] - .35, 180); zones.push({ kind: 'kitchen', poly: box(q) }); } };
  const lounge = (w = 3) => { const q = spot(w, 2.4, 'door'); if (!q) return; const x = (q[0] + q[2]) / 2, y = (q[1] + q[3]) / 2; add('rug_rect', x, y); add('sofa_3', x, y - .75, 0); add('coffee_table_organic', x, y + .2); add('armchair_lounge', x + .9, y + .75, 160); add('plant_ficus', q[0] + .35, q[3] - .35); zones.push({ kind: 'lounge', poly: box(q) }); };
  const front = () => { const q = spot(3.2, 2, 'door'); if (!q) return; const x = (q[0] + q[2]) / 2, y = (q[1] + q[3]) / 2; add('reception_desk', x, y, 0, [2.2, .8]); add('chair_task', x, y - .7); zones.push({ kind: 'reception', poly: box(q) }); };
  const area = Math.abs(P.reduce((s, p, i) => { const q = P[(i + 1) % P.length]; return s + p[0] * q[1] - q[0] * p[1]; }, 0)) / 2, S = i => sides[i % sides.length], many = (f, n) => { for (let i = 0; i < n; i++) if (!f(i)) break; };
  if (kind === 'plan') { if (area > 48) front(); many(i => priv(S(i)), Math.max(1, Math.round(area / 26))); if (area > 60) meet(area > 150 ? 12 : 8, S(1)); else { const q = spot(2.6, 2.6, 'far'); if (q) around('table_round_120', .9, 6, (q[0] + q[2]) / 2, (q[1] + q[3]) / 2); } many(bench, Math.floor(area / 55)); service(); if (area > 70) lounge(); }
  if (kind === 'open') { if (area > 60) meet(8, S(0)); many(bench, Math.floor(area / 17)); service(); if (area > 45) lounge(); }
  if (kind === 'exec') { front(); if (area > 45) meet(area > 90 ? 12 : 8, S(0)); many(i => priv(S(i)), Math.round(area / 19)); lounge(); }
  if (kind === 'clinic') { front(); many(i => { const R = room(3, 3.6, S(i), 'clinic'); if (!R) return false; add('exam_bed', ...at(R, -1, -.6), R.rot); add('desk_bench', ...at(R, .7, .2), R.rot + 90, [1.4, .7]); add('chair_task', ...at(R, .1, .2), R.rot + 270); add('chair_visitor', ...at(R, 1.05, -.9), R.rot); add('basin_clinic', ...at(R, .8, -1.4), R.rot); return true; }, Math.round(area / 18)); const q = spot(2.4, 1.4, 'door'); if (q) { add('waiting_bench', (q[0] + q[2]) / 2, q[1] + .4); zones.push({ kind: 'lounge', poly: box(q) }); } }
  if (kind === 'studio') { lounge(3.4); const q = spot(3, 2.2, 'far'); if (q) { const x = (q[0] + q[2]) / 2, y = (q[1] + q[3]) / 2; add('table_high', x, y); for (const i of [-.8, 0, .8]) for (const s of [-1, 1]) add('bar_stool', x + i, y + s * .65, s > 0 ? 180 : 0); zones.push({ kind: 'meeting', poly: box(q) }); } many(bench, Math.floor(area / 26)); const m = spot(1.2, 1.2, 'far'); if (m) add('phone_booth', m[0] + .6, m[1] + .6); service(); }
  if (kind !== 'shell') { const rest = zones.some(z => z.kind === 'open'); if (!rest) zones.unshift({ kind: 'open', poly: P }); }
  return { walls, doors, items, zones };
}

function floor(level, F) {
  const rooms = Object.entries(F.offices).map(([no, [area, , poly]]) => ({ id: `${level}-${no}`, kind: 'office', name_he: `משרד ${no}`, area_printed: area, poly })).concat(F.rooms.map(([kind, area, poly], i) => ({ id: `${level}-r${i}`, kind, name_he: NAME[kind], area_printed: area, poly })));
  const walls = []; let n = 0; const wall = (kind, a, b, t) => walls.push({ id: `w${n++}`, kind, a, b, t, office: null }), ring = (P, kind, t) => P.forEach((p, i) => wall(kind, p, P[(i + 1) % P.length], t));
  for (const [, , P] of Object.values(F.offices)) ring(P, 'demising', .14); for (const [k, , P] of F.rooms) if (/mamad|stairs/.test(k)) ring(P, k === 'mamad' ? 'mamad' : 'core', .25); else if (/wc/.test(k)) ring(P, 'wc', .12); F.shafts.forEach(P => ring(P, 'core', .22));
  const solids = [], [n0, n1] = [F.outline.at(-1), F.outline.at(-2)], L = Math.hypot(n1[0] - n0[0], n1[1] - n0[1]), ux = (n1[0] - n0[0]) / L, uy = (n1[1] - n0[1]) / L; // piers of the solid façades
  for (let s = .5; s < L - 1; s += 1.94) solids.push({ id: `p${solids.length}`, kind: 'pier', poly: [[s, -.3], [s + 1, -.3], [s + 1, 0], [s, 0]].map(([u, v]) => [r2(n0[0] + ux * u - uy * v), r2(n0[1] + uy * u + ux * v)]) });
  const ne = F.outline.at(-3), ne0 = F.outline.at(-4); for (let x = ne[0] + .4; x < ne0[0] - 1; x += 1.94) solids.push({ id: `p${solids.length}`, kind: 'pier', poly: [[x, ne[1] - .3], [x + 1, ne[1] - .3], [x + 1, ne[1]], [x, ne[1]]].map(p => p.map(r2)) });
  return {
    schema: 'status-plan/1', level, applies_to: [level], fixture: true, outline: F.outline, slab: { outer: F.slab, holes: [] }, walls, solids, rooms, fixtures: [], dims: [],
    doors: Object.entries(F.offices).map(([no, [, , , c]]) => ({ id: `d${no}`, kind: 'double', wall: null, c, w: 1, h: 2.1, hinge: null, open_to: null })),
    facade: [['SW', F.outline[0], F.outline[1]], ['SW', F.outline[4], F.outline[5]], ['SE', F.outline[5], F.outline[6]], ['NW', F.outline.at(-1), F.outline[0]]].map(([id, a, b], i) => ({ id: `${id}_${i}`, kind: 'curtain', a, b, stations: [], windows: [], doors: [] })),
    stairs: F.stairs.map(([poly, direction_up], i) => ({ id: `s${i}`, poly, flights: [], direction_up, risers: 22 })), elevators: F.shafts.map((shaft, i) => ({ id: `e${i}`, shaft, car: shaft, door: null })),
  };
}
const single = (level, slab, outline, rooms) => ({ schema: 'status-plan/1', level, applies_to: [level], fixture: true, outline, slab: { outer: slab, holes: [] }, walls: [], solids: [], doors: [], facade: [], stairs: [], elevators: F2.shafts.map((shaft, i) => ({ id: `e${i}`, shaft, car: shaft })), fixtures: [], dims: [], rooms });

/** stand-in fit-outs for a real office whose layout file is still missing */
export function standIn(o) {
  const sides = o.sides?.length ? o.sides : ['SW'], door = o.entry || o.poly[0], made = {}, set = {};
  for (const k of ['plan', 'open', 'exec', 'clinic', 'studio', 'shell']) Object.defineProperty(set, k, { enumerable: true, get: () => (made[k] ||= fill(o.poly, sides, door, k)) });
  return set;
}

export function makeFixture() {
  const offices = [], layouts = { L02: {}, L04: {}, L06: {} }, KINDS = ['plan', 'open', 'exec', 'clinic', 'studio', 'shell'];
  const push = (level, F) => { for (const [no, [area, sides, poly, entry]] of Object.entries(F.offices)) {
    const id = `${level}-${no}`, s = sides.split(' '), views = s.slice(0, 3).map((side, i) => { const n = NORMAL[side], k = poly.reduce((m, p) => { const d = p[0] * n[0] + p[1] * n[1]; return d > m[0] + .01 ? [d, [p]] : d > m[0] - .01 ? [m[0], [...m[1], p]] : m; }, [-1e9, []])[1], c = [k.reduce((a, p) => a + p[0], 0) / k.length, k.reduce((a, p) => a + p[1], 0) / k.length], m = poly.reduce((a, p) => [a[0] + p[0] / poly.length, a[1] + p[1] / poly.length], [0, 0]); return { id: `${id}-${'abc'[i]}`, eye: [r2(c[0] - n[0] * 3 + (m[0] - c[0]) * .25), r2(c[1] - n[1] * 3 + (m[1] - c[1]) * .25), 1.6], look_bearing_plan_deg: r2(Math.atan2(n[1], n[0]) * 180 / Math.PI), side }; });
    offices.push({ index: offices.length + 1, id, level, no: String(no), area, poly, entry, facades: s, views, layout_default: 'plan' });
  } };
  offices.push({ index: 1, id: 'L01-1', level: 'L01', no: '1', area: 1276, poly: A(690, 955, 1905, 955, 1690, 430, 1010, 430, 1010, 95, 690, 220, 690, 330, 715, 385, 850, 385, 850, 640, 690, 760), entry: A(1110, 590)[0], facades: ['SW', 'NE', 'SE'], views: [], layout_default: 'plan' });
  for (const [l, F] of [['L02', F2], ['L03', F2], ['L04', F4], ['L05', F2]]) push(l, F); for (const l of ['L06', 'L07', 'L08', 'L09', 'L10']) push(l, F6);
  for (const [l, F] of [['L02', F2], ['L04', F4], ['L06', F6]]) for (const [no, [, sides, poly, door]] of Object.entries(F.offices)) { let made = null; const set = layouts[l][`${l}-${no}`] = {}; for (const k of KINDS) Object.defineProperty(set, k, { enumerable: true, configurable: true, get() { made ||= {}; return made[k] ||= fill(poly, sides.split(' '), door, k); } }); }
  const room = (id, kind, name_he, area, poly) => ({ id, kind, name_he, area_printed: area, poly });
  return {
    offices, layouts,
    plans: {
      L00: single('L00', F2.slab, F2.outline, [room('L00-lobby', 'lobby', 'לובי', null, A(265, 660, 690, 660, 690, 385, 467, 350, 453, 291, 265, 360)), room('L00-r1', 'retail', 'מסחר', null, A(265, 1026, 648, 1026, 648, 760, 265, 760)), room('L00-r2', 'retail', 'מסחר', null, A(850, 1026, 2013, 1026, 1870, 650, 850, 650))]),
      L01: single('L01', F2.slab, F2.outline, [room('L01-1', 'office', 'משרד 1', 1276, offices[0].poly), room('L01-t', 'terrace', 'מרפסת', 293, A(850, 1026, 2013, 1026, 1755, 352, 1066, 352, 1066, 65, 1010, 86, 1010, 430, 1690, 430, 1905, 955, 850, 955))]),
      L02: floor('L02', F2), L04: floor('L04', F4), L06: floor('L06', F6), L11: single('L11', F2.slab, F2.outline, [room('L11-t', 'terrace', 'מרפסת גג', null, A(700, 1026, 2013, 1026, 1755, 352, 1010, 352, 700, 600))]),
    },
    palettes: {
      oak: { name_he: 'אלון', name_en: 'Oak', swatches: ['#c9a27a', '#e8e1d5', '#8d9aa5', '#3b3f45'] }, graphite: { name_he: 'גרפיט', name_en: 'Graphite', swatches: ['#4a4d52', '#8b8f94', '#c7c3bb', '#1f2226'] },
      sand: { name_he: 'חול', name_en: 'Sand', swatches: ['#d9c8ad', '#f0e9dc', '#b9906a', '#77685a'] }, olive: { name_he: 'זית', name_en: 'Olive', swatches: ['#7d8462', '#d8d2bf', '#a9835c', '#3f4536'] },
    },
  };
}
