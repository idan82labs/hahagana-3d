// Cinematic tours: definitions + track building. Pure – test/tours.mjs validates every track against the plan (walls, roof, ground, speed).
// A step = one camera track (constant perceived speed, eased ends) + captions + changes of the app state (time of day, cutaway, fit-out).
// Indoor tracks are routed through the real doors of data/plan, so they follow the plan when it changes.
import { blur, centroid, clamp, D2R, lerp, nearAngle, PI, pip, polyArea, resample, sat, sdPoly, segHit, smooth, spline, Track, viewOf, wrap } from './math.js';
import { EYE, FALLBACK } from './world.js';
import { approach } from './site.js';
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

/** places the tours refer to, found in the plan data; what is missing comes from the measured references (FALLBACK) */
export function anchors(world) {
  const G = world.lv.L00, out = G.outline, E = FALLBACK.entrance, edge = G.doors.filter(d => d.pass && Math.abs(sdPoly(out, ...d.c)) < 1.6), score = d => Math.abs(d.c[0]) * 1.5 + Math.abs(d.c[1] - E.c[1]) * .35 - d.w * .8 - (/revolv/.test(d.kind) ? 4 : /sliding|double/.test(d.kind) ? 1.5 : 0);
  const main = edge.filter(d => d.c[0] < 4 && d.c[1] > 5).sort((a, b) => score(a) - score(b))[0] || null, c = main?.c || E.c, C = centroid(out); let n = main ? main.n : E.n; if (n[0] * (c[0] - C[0]) + n[1] * (c[1] - C[1]) < 0) n = [-n[0], -n[1]];
  const u = -n[1] * c[0] + n[0] * c[1] > 0 ? [n[1], -n[0]] : [-n[1], n[0]]; // along the façade, back towards the W corner
  const lob = G.rooms.filter(r => r.kind === 'lobby').sort((a, b) => Math.abs(polyArea(b.poly)) - Math.abs(polyArea(a.poly))), el = G.elevators.length ? G.elevators : [{ c: [15, 24.5], n: [1, 0], stand: [16, 24.5] }], near = [...el].sort((a, b) => len(a.c, c) - len(b.c, c));
  return { found: !!main, door: { c, n, u, w: main?.w || E.w }, lobby: lob[0] || null, elevators: near, free: (x, y, L = G) => L.nearestFree(x, y, 8, true) || [x, y] };
}
/** in front of the entrance, a few steps to the side: the revolving door is seen at an angle */
const forecourt = a => a.free(a.door.c[0] + a.door.n[0] * 2.9 + a.door.u[0] * 2.4, a.door.c[1] + a.door.n[1] * 2.9 + a.door.u[1] * 2.4);
/** view spot of an office on the wanted side */
function spot(world, id, side) { const o = world.office(id), L = o && world.lv[o.level], l = L ? spots(world, id) : [], q = l.find(v => v.side === side) || l[0]; return q ? { x: q.x, y: q.y, z: L.ffl + EYE, az: q.az, office: o, L } : null; }
/** pan by `amp` towards the side with the wider view */
const panTo = (v, amp) => v.az + amp * (openness(v.L, v.x, v.y, v.az + amp) >= openness(v.L, v.x, v.y, v.az - amp) ? 1 : -1);

/** numbers in captions come from data/offices.json */
const areas = (w, l) => w.officesOn(l).map(o => o.area).filter(a => a > 0).sort((a, b) => a - b), size = (w, id, lang) => { const a = w.office(id)?.area; return a ? `${a} ${lang === 'he' ? 'מ״ר' : 'm²'} ` : lang === 'he' ? 'משרד ' : 'An office '; };
/** the two offices of the "offices" tour: the largest one on the Bar-Yehuda side (SW) and the nearest one across the floor (NE) */
function pair(w, l = 'L06') {
  const all = w.officesOn(l), at = (o, s) => o.views?.find(v => v.side === s)?.eye || (o.facades?.includes(s) ? centroid(o.poly) : null), of = s => all.filter(o => at(o, s)), sw = of('SW').sort((a, b) => (b.area || 0) - (a.area || 0))[0] || all[0] || null, p = sw && (at(sw, 'SW') || centroid(sw.poly));
  const ne = p && [...of('NE'), ...of('N')].filter(o => o !== sw).sort((a, b) => len(at(a, 'NE') || at(a, 'N'), p) - len(at(b, 'NE') || at(b, 'N'), p))[0]; return { sw: sw?.id || null, ne: ne?.id || sw?.id || null };
}
const SW = w => pair(w).sw, NE = w => pair(w).ne, no = (w, id) => w.office(id)?.no ?? id?.split('-')[1] ?? '';
/** caption of a step: a text, or a function of the world */
export const say = (v, w) => (typeof v === 'function' ? v(w) : v);
/** on foot from the traffic island over the crossing and up the steps (the survey's, else the measured fallback) */
const way = w => { const L = w.lv.L00, a = approach(w.survey, FALLBACK, anchors(w).door.c), free = p => L.nearestFree(...p, 3, true) || p; return { start: free(a.start), way: a.way.map(free) }; }, junction = w => way(w).start;
/** levels a tour needs */
export const TOUR_LEVELS = { arrival: ['L00'], building: ['L11'], offices: ['L06'], day: [] };
export const TOURS = [
  { id: 'arrival', name_he: 'הגעה לבניין', name_en: 'Arrival', about_he: 'מהצומת, דרך הרחבה והלובי, עד המעליות', about_en: 'From the junction through the plaza and lobby to the elevators', icon: 'door', steps: [
    { id: 'street', title_he: 'צומת בר־יהודה והשלום', title_en: 'The junction', he: 'עשר קומות של משרדים ומרפאות מעל חזית מסחרית, על דרך בר־יהודה.', en: 'Ten storeys of offices and clinics above a retail front, on Bar-Yehuda Road.', dur: 13, time: [18.95, 19.15], cut: true,
      rows: w => { const [x, y] = junction(w), g = (x, y, h) => w.ground(x, y) + h; return keyed([{ eye: [-60, -66, 16], look: [15, 6, w.z(5.6)], fov: 44 }, { eye: [-42, -48, 8], look: [12, 5, w.z(4.4)], fov: 48 }, { eye: [-26, -32, g(-26, -32, 2.6)], look: [6, 3, 12.5], fov: 56 }, { eye: [x, y, g(x, y, 1.7)], look: [-.5, 0, 6.2], fov: 62 }]); } },
    { id: 'plaza', title_he: 'המדרגות והרחבה', title_en: 'Steps and plaza', he: 'שבע מדרגות עולות מהצומת אל רחבה מרוצפת, עם בית קפה וגינון.', en: 'Seven steps lead from the junction up to a paved plaza with a café and planting.', dur: 16, time: [19.15, 19.3],
      rows: w => { const G = w.lv.L00, a = anchors(w), { c } = a.door, W = way(w); return walk(G, [W.start, ...W.way, ...[[-1.9, 3], [-1.8, 13]].map(p => a.free(...p)), forecourt(a)], { fov: 62, ahead: 6, eye: 1.7, poi: [{ s: 0, w: .3, at: [-.5, 0, 6.2] }, { s: 1, w: .3, at: [c[0], c[1], 2.5], hold: true }] }); } },
    { id: 'lobby', title_he: 'הלובי', title_en: 'The lobby', he: 'דרך הדלת המסתובבת אל לובי גבוה, עם דלפק קבלה ואזורי ישיבה.', en: 'Through the revolving door into a tall lobby with a reception desk and lounge seating.', dur: 13, time: [19.3, 19.35],
      rows: w => { const G = w.lv.L00, a = anchors(w), { c, n } = a.door, o = a.free(c[0] + n[0] * 1.7, c[1] + n[1] * 1.7), i = a.free(c[0] - n[0] * 2.6, c[1] - n[1] * 2.6), t = lobbyView(w, a); return walk(G, [forecourt(a), o, i, t.p], { fov: 62, ahead: 4, poi: [{ s: 0, w: .2, at: [c[0], c[1], 2.5] }, { s: 1, w: .45, at: t.look, hold: true }] }); } },
    { id: 'elevators', title_he: 'לובי המעליות', title_en: 'Elevator lobby', he: 'מכאן עולים במעלית לכל אחת מהקומות.', en: 'From here the elevators go up to every floor.', dur: 11, time: [19.35, 19.4], door: 'elevator',
      rows: w => { const G = w.lv.L00, a = anchors(w), t = lobbyView(w, a), h = liftHall(G, a.elevators, t.p); return walk(G, [t.p, h.p], { fov: 62, ahead: 3.2, poi: [{ s: 0, w: .3, at: t.look }, { s: .96, w: .42, at: h.look, hold: true }] }); } },
  ] },
  { id: 'building', name_he: 'הבניין מבחוץ', name_en: 'The building', about_he: 'מהאוויר, לאורך קיר המסך ואל גן הגג', about_en: 'From the air, along the curtain wall and up to the roof garden', icon: 'building', steps: [
    { id: 'aerial', title_he: 'מבט מהאוויר', title_en: 'From the air', he: 'מגדל ובניין ראשי, מחוברים ברצועת מרפסות מוארת.', en: 'A tower and a main block, joined by a lit strip of balconies.', dur: 16, time: [19.1, 19.4], cut: true,
      rows: w => arc([35, 13], [118, 100], [206, 296], [w.top + 22, w.top + .5], [[27, 13, w.midZ + 3], [36, 11, w.midZ + 4]], [42, 42]) },
    { id: 'facade', title_he: 'קיר המסך', title_en: 'The curtain wall', he: 'קיר מסך באורך 71 מטר לאורך דרך בר־יהודה.', en: 'A 71-metre curtain wall along Bar-Yehuda Road.', dur: 15, time: [19.4, 19.45], link: true,
      rows: w => keyed([{ eye: [84, -30, w.z(7.8)], look: [52, 0, w.z(6.8)], fov: 46 }, { eye: [66, -18, w.z(6.6)], look: [38, 0, w.z(6.1)], fov: 50 }, { eye: [44, -13.5, w.z(5.9)], look: [18, 0, w.z(5.8)], fov: 52 }, { eye: [24, -13.5, w.z(5.8)], look: [3, 0, w.z(6.2)], fov: 52 }, { eye: [8, -19, w.z(6.3)], look: [9, 0, w.z(7.6)], fov: 50 }]) },
    { id: 'sign', title_he: 'המגדל והמרפסות', title_en: 'Tower and balconies', he: 'מרפסת משותפת בכל קומה, ממוסגרת בקו אור.', en: 'A shared balcony on every floor, framed by a line of light.', dur: 10, time: [19.45, 19.5],
      rows: w => keyed([{ eye: [8, -19, w.z(6.3)], look: [9, 0, w.z(7.6)], fov: 50 }, { eye: [4, -26, w.z(8.7)], look: [10, 0, w.z(9)], fov: 46 }, { eye: [8, -29, w.top - .5], look: [18, 2, w.roof - 3], fov: 46 }, { eye: [18, -24, w.top + 6], look: [34, 8, w.roof + .5], fov: 50 }]) },
    { id: 'roof', title_he: 'גן הגג', title_en: 'Roof garden', he: 'גג מעוצב עם פינות ישיבה ונוף פתוח לכל כיוון.', en: 'A landscaped roof with seating and open views in every direction.', dur: 15, time: [19.0, 19.15], cut: true,
      rows: w => { const L = w.lv.L11, z = w.roof, a = L.nearestFree(46, 4.5, 6, true) || [46, 4.5], b = L.nearestFree(60, 14, 8, true) || [60, 14]; const r = walk(L, [a, b], { fov: 56, ahead: 9, poi: [{ s: 0, w: .5, at: [66, 24, z + 2] }, { s: 1, w: .55, at: [78, 60, z - 4], hold: true }] }); return r || keyed([{ eye: [46, 4.5, z + EYE], look: [66, 24, z + 2], fov: 56 }, { eye: [60, 14, z + EYE], look: [78, 60, z - 4], fov: 56 }]); } },
  ] },
  { id: 'offices', name_he: 'קומת משרדים', name_en: 'An office floor', about_he: 'קומה 6: משרד, נוף לשני הצדדים וחלופות תכנון', about_en: 'Floor 6: an office, the views on both sides and fit-out options', icon: 'office', steps: [
    { id: 'floor', title_he: 'קומה 6', title_en: 'Floor 6', he: w => { const a = areas(w, 'L06'); return a.length ? `קומת משרדים טיפוסית: ${a.length === 5 ? 'חמישה' : a.length} משרדים, מ־${a[0]} עד ${a[a.length - 1]} מ״ר.` : 'קומת משרדים טיפוסית.'; }, en: w => { const a = areas(w, 'L06'); return a.length ? `A typical office floor: ${a.length === 5 ? 'five' : a.length} offices, from ${a[0]} to ${a[a.length - 1]} m².` : 'A typical office floor.'; }, dur: 11, time: [16.2, 16.4], cut: true, set: { cutaway: 'L06', level: 'L06', office: null, explode: 0 },
      rows: w => { const z = w.byId.L06.ffl; return arc([35, 13], [92, 58], [214, 262], [z + 62, z + 44], [[30, 13, z], [36, 11, z]], [44, 46]); } },
    { id: 'enter', needs: SW, title_he: w => `משרד ${no(w, SW(w))}`, title_en: w => `Office ${no(w, SW(w))}`, he: w => `${size(w, SW(w), 'he')}בחזית דרך בר־יהודה.`, en: w => `${size(w, SW(w), 'en')}on the Bar-Yehuda front.`, dur: 9, time: [16.4, 16.6], set: w => ({ cutaway: 'L06', office: SW(w) }), endSet: { cutaway: null }, under: 'L06', // the ceiling closes above the camera
      rows: w => { const s = roomView(w, SW(w)), z = w.byId.L06.ffl, A = [35 + Math.cos(262 * D2R) * 58, 13 + Math.sin(262 * D2R) * 58, z + 44]; return keyed([{ eye: A, look: [36, 11, z], fov: 46 }, { eye: [lerp(A[0], s.x, .6), lerp(A[1], s.y, .62), z + 24], look: [lerp(36, s.lx, .6), lerp(11, s.ly, .6), z], fov: 52 }, { eye: [s.x - Math.cos(s.az) * .4, s.y - Math.sin(s.az) * .4, z + 7.5], look: [s.lx, s.ly, z + .6], fov: 60 }, { eye: [s.x, s.y, z + 3.6], look: [s.lx, s.ly, z + 1], fov: 64 }, { eye: [s.x, s.y, z + EYE], look: [s.lx, s.ly, z + EYE - .15], fov: 66 }]).map(r => { const t = 1 - smooth(3, 5, r[2] - z); r[0] = lerp(r[0], s.x, t); r[1] = lerp(r[1], s.y, t); return r; }); } }, // straight down between the walls
    { id: 'view_sw', needs: SW, title_he: 'הנוף לדרום־מערב', title_en: 'South-west view', he: 'זכוכית מהרצפה לתקרה, מול נשר ורכס הכרמל.', en: 'Floor-to-ceiling glass facing Nesher and the Carmel ridge.', dur: 12, time: [16.6, 17.4], set: { cutaway: null },
      rows: w => { const s = roomView(w, SW(w)), v = spot(w, SW(w), 'SW'); const r = walk(v.L, [[s.x, s.y], [v.x, v.y]], { fov: 66, ahead: 3, az0: s.az, az1: v.az }); const e = r?.[r.length - 1] || [v.x, v.y, v.z, v.az, 0, 66]; return [...(r || []), ...pan(e, [e[0], e[1], e[2], panTo(v, .4), -.03, 62], 40).slice(1)]; } },
    { id: 'view_ne', needs: SW, title_he: 'הנוף לצפון־מזרח', title_en: 'North-east view', he: 'ובצד השני של הקומה: עמק זבולון וגבעות הגליל התחתון.', en: 'And on the other side of the floor: the Zevulun Valley and the Lower Galilee hills.', dur: 19, pace: 3.2, time: [17.4, 17.6], set: w => ({ office: NE(w) }),
      rows: w => { const v = spot(w, SW(w), 'SW'), u = spot(w, NE(w), 'NE'), r = walk(v.L, [[v.x, v.y], [u.x, u.y]], { fov: 64, ahead: 6, az0: panTo(v, .4), az1: u.az }); const e = r?.[r.length - 1] || [u.x, u.y, u.z, u.az, 0, 64]; return [...(r || []), ...pan(e, [e[0], e[1], e[2], panTo(u, .4), -.03, 60], 40).slice(1)]; } },
    { id: 'fitout', needs: SW, title_he: 'התכנון שלכם', title_en: 'Your fit-out', he: 'אותו משרד, כמה אפשרויות: חלל פתוח, חדרים סגורים או סטודיו.', en: 'One office, several layouts: open plan, private rooms or studio.', dur: 18, time: [17.6, 17.9], cut: true, set: w => ({ office: SW(w), cutaway: null }), office: SW, layouts: [[0, 'plan', 'oak'], [.28, 'open', 'graphite'], [.52, 'exec', 'sand'], [.76, 'studio', 'olive']],
      rows: w => { const s = roomView(w, SW(w)), a = [s.x, s.y, s.z, s.az - .22, -.05, 68]; return pan(a, [s.x, s.y, s.z, s.az + .22, -.05, 66], 60); } },
  ] },
  { id: 'day', name_he: 'יום אחד בבניין', name_en: 'One day', about_he: 'מהזריחה ועד הדלקת האורות', about_en: 'From sunrise until the lights come on', icon: 'sun', steps: [
    { id: 'morning', title_he: 'בוקר', title_en: 'Morning', he: 'השמש זורחת מעל הגליל ומאירה את החזית המזרחית.', en: 'The sun rises over the Galilee and lights the eastern façades.', dur: 12, time: [6.1, 9.5], cut: true, rows: w => arc([35, 13], [98, 92], [28, 62], [12, 20], [[36, 16, w.midZ + 3], [36, 16, w.midZ + 2]], [48, 48]) },
    { id: 'noon', title_he: 'צהריים', title_en: 'Midday', he: 'אור מלא על קיר המסך הדרום־מערבי.', en: 'Full light on the south-west curtain wall.', dur: 10, time: [11.5, 15], cut: true, rows: w => arc([35, 13], [104, 100], [268, 248], [33, 23], [[34, 8, w.midZ + 3], [34, 8, w.midZ + 2]], [46, 46]) },
    { id: 'golden', title_he: 'שעת הזהב', title_en: 'Golden hour', he: 'השמש יורדת אל הכרמל והזכוכית נצבעת בזהב.', en: 'The sun drops towards the Carmel and the glass turns gold.', dur: 13, time: [17.4, 19.1], rows: w => arc([35, 13], [100, 93], [248, 226], [23, 7], [[34, 8, w.midZ + 2], [22, 7, w.midZ + 1]], [46, 48]) },
    { id: 'evening', title_he: 'ערב', title_en: 'Evening', he: 'הדלקת אורות: קווי ה־LED מציירים את המבנה.', en: 'Lights on: LED lines trace the building.', dur: 14, time: [19.1, 20.6], rows: w => arc([35, 13], [93, 98], [226, 212], [7, 3.2], [[22, 7, w.midZ + 1], [17, 7, w.midZ]], [48, 50]) },
  ] },
];

/** interior vantage point: inside the office, a few metres from the glass, looking along the room */
export function roomView(world, id) {
  const cache = world._rv ||= {}; if (cache[id]) return cache[id]; const o = world.office(id), L = o && world.lv[o.level], v = o && (o.views?.find(v => v.side === o.facades?.[0]) || o.views?.[0]); if (!L || !v) return null;
  let best = null, bs = -Infinity; const e = v.eye; // sample free spots of the room and score long, open sight lines that include the façade
  for (let i = 0; i < 260; i++) { const a = i * 2.39996, r = 1.5 + Math.sqrt(i / 260) * 13, x = e[0] + Math.cos(a) * r, y = e[1] + Math.sin(a) * r; if (!pip(o.poly, x, y) || L.room(x, y, .8, true) < .35) continue;
    for (let k = 0; k < 16; k++) { const g = k / 16 * 2 * PI, see = d => L.ray(x, y, Math.cos(g + d), Math.sin(g + d), 16, ['wall', 'solid', 'glass'], true), c = see(0), s = Math.min(c, 14) + .5 * Math.min(see(.35), 10) + .5 * Math.min(see(-.35), 10) + 3 * Math.max(0, Math.cos(g - v.look_bearing_plan_deg * D2R)) * (c < 12 ? 1 : .3) - .15 * r; if (s > bs) { bs = s; best = { x, y, z: L.ffl + EYE, az: g, el: 0, lx: x + Math.cos(g) * 6, ly: y + Math.sin(g) * 6, L, office: o }; } } }
  return (cache[id] = best || { x: e[0], y: e[1], z: L.ffl + EYE, az: v.look_bearing_plan_deg * D2R, el: 0, lx: e[0], ly: e[1], L, office: o });
}
/** in the lift hall: at the end of the row of doors, looking along it */
function liftHall(L, lifts, from) {
  const e = lifts[0], hall = lifts.filter(q => q === e || (len(q.c, e.c) < 9 && !L.blocked(...q.stand, ...e.stand, ['wall', 'solid', 'glass']))), m = [0, 1].map(k => hall.reduce((s, q) => s + q.stand[k], 0) / hall.length), one = hall.every(q => q.n[0] * e.n[0] + q.n[1] * e.n[1] > .5), u = [-e.n[1], e.n[0]], half = Math.max(...hall.map(q => Math.abs((q.c[0] - m[0]) * u[0] + (q.c[1] - m[1]) * u[1])));
  let best = null, bs = -Infinity; for (const k of [-1, 1]) for (const d of [3.2, 2.6, 2, 1.4]) for (const o of one ? [1.4, .9, .4] : [0]) { const x = m[0] + u[0] * k * (half + d) + e.n[0] * o, y = m[1] + u[1] * k * (half + d) + e.n[1] * o; if (L.room(x, y, .5, true) < .12 || L.blocked(x, y, ...m, ['wall', 'solid', 'glass'], true)) continue; const s = d - len([x, y], from) * .06 - (L.doors.some(q => q.pass && segHit(x, y, ...m, q.c[0] - q.u[0] * q.w / 2, q.c[1] - q.u[1] * q.w / 2, q.c[0] + q.u[0] * q.w / 2, q.c[1] + q.u[1] * q.w / 2) >= 0) ? 4 : 0); if (s > bs) /* not in front of a closed door of the hall */ { bs = s; best = { p: [x, y], look: [m[0] - u[0] * k * (half + .6) - (one ? e.n[0] * .7 : 0), m[1] - u[1] * k * (half + .6) - (one ? e.n[1] * .7 : 0), 1.5] }; } }
  return best || { p: L.nearestFree(e.c[0] + e.n[0] * 1.9, e.c[1] + e.n[1] * 1.9, 3, true) || e.stand, look: [e.c[0], e.c[1], 1.6] };
}
/** where the arrival tour stops in the lobby and what it looks at */
export function lobbyView(world, a) {
  const G = world.lv.L00, { c, n } = a.door, inn = Math.atan2(-n[1], -n[0]), desk = G.obs.items.find(o => /lobby_desk|reception/.test(o.id || '')), D = desk && (desk.c || centroid(desk.P)), hard = ['wall', 'solid', 'glass']; let best = null, bs = -Infinity;
  for (let i = 0; i < 200; i++) { // free spots 3–9 m behind the door: a view of the reception desk, or else the longest view through the hall
    const r = 3 + (i % 20) * .32, g = inn + (Math.floor(i / 20) - 4.5) * .2, x = c[0] + Math.cos(g) * r, y = c[1] + Math.sin(g) * r; if (!G.indoors(x, y) || (a.lobby && !pip(a.lobby.poly, x, y)) || G.room(x, y, .8, true) < .4 || G.blocked(x, y, c[0] - n[0] * .8, c[1] - n[1] * .8, ['wall', 'solid'], true)) continue; const free = G.room(x, y, .8, true);
    if (D) { const s = (G.blocked(x, y, ...D, ['wall', 'solid'], true) ? 0 : 6) - Math.abs(len([x, y], D) - 5) + Math.min(r, 8) * .4 - Math.abs(g - inn) * 1.5 + free; if (s > bs) { bs = s; best = { p: [x, y], look: [D[0], D[1], 1.9] }; } continue; }
    for (let k = -10; k <= 10; k++) { const h = inn + k * .13, see = d => G.ray(x, y, Math.cos(h + d), Math.sin(h + d), 18, hard, true), d = see(0), s = d + .5 * Math.min(see(.3), 12) + .5 * Math.min(see(-.3), 12) - Math.abs(r - 4.5) - Math.abs(k) * .12 + free * 2; if (s > bs) { bs = s; best = { p: [x, y], look: [x + Math.cos(h) * d, y + Math.sin(h) * d, 1.9] }; } }
  }
  return best || { p: [c[0] - n[0] * 5, c[1] - n[1] * 5], look: [c[0] - n[0] * 12, c[1] - n[1] * 12, 2] };
}

/** fastest pan of a tour (rad/s); ease = fraction of a step used for speeding up / slowing down */
const TURN = 36 * D2R; export const EASE = .3; const PEAK = 1 - EASE;
/** fastest travelling (m/s): walking indoors, walking outdoors; flights through the air have their own pace */
const PACE = { in: 2.5, out: 3.3 };
/** build all tracks of a tour; the needed levels must be loaded. Missing data shortens the tour instead of failing. */
export function buildTour(world, id) {
  const def = TOURS.find(t => t.id === id); if (!def) return null; const steps = []; let last = null;
  for (const s of def.steps) {
    if (s.needs && !s.needs(world)) continue; // no office list yet
    let rows = null; try { rows = s.rows(world); } catch (e) { if (typeof console !== 'undefined') console.warn(`tour ${id}/${s.id}:`, e.message); } if (!rows || rows.length < 2 || !rows.every(r => r.every(Number.isFinite))) continue;
    if (last && !s.cut && !s.link && len(last, rows[0]) < 2.5) { const d = [0, 1, 2].map(k => last[k] - rows[0][k]), da = wrap(last[3] - rows[0][3]), de = last[4] - rows[0][4], df = last[5] - rows[0][5], n = Math.min(rows.length - 1, Math.max(8, Math.round(rows.length * .3))); for (let i = 0; i < n; i++) { const k = 1 - smooth(0, n, i), r = rows[i]; for (let q = 0; q < 3; q++) r[q] += d[q] * k; r[3] += da * k; r[4] += de * k; r[5] += df * k; } } // close small gaps between steps
    const inn = rows.some(r => world.inside(r[0], r[1], r[2])), low = rows.every(r => { const d = world.inside(r[0], r[1], r[2]); return r[2] - (d ? d.ffl : world.ground(r[0], r[1])) < 2.6; }), pace = low ? s.pace || (inn ? PACE.in : PACE.out) : Infinity;
    let turn = 22 * D2R, dur = s.dur, track; for (let k = 0; k < 12; k++) { // calm: never turning faster than TURN nor walking faster than PACE; a long way takes longer instead
      track = new Track(rows, { speed: 1, turn }); const peak = track.length / (dur * PEAK), lim = TURN / peak; if (peak > pace * 1.01) { dur = track.length / (pace * PEAK); turn = Math.min(turn, TURN / pace); continue; } if (turn <= lim * 1.01) break; turn = lim; }
    steps.push({ ...s, rows: undefined, set: say(s.set, world), office: say(s.office, world), track, dur, metres: track.metres }); last = rows[rows.length - 1];
  }
  return steps.length ? { ...def, steps } : null;
}
export { clamp, resample };
