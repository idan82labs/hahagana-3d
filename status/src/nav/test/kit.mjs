// Shared helpers of the node tests: a World on the real data (default when present) or on the fixture, and plotting. SHOWCASE_ROOT=<building folder> tests another building's data where a test allows it (tours.mjs, small.mjs).
import fs from 'node:fs'; import path from 'node:path'; import { execFileSync } from 'node:child_process'; import { fileURLToPath } from 'node:url';
import { World } from '../world.js'; import { makeHouse } from '../../core/house.js'; import { toursOf } from '../tours.js'; import { makeFixture, fixtureLoader } from './fixture.mjs';
export const HERE = path.dirname(fileURLToPath(import.meta.url)), ROOT = path.resolve(HERE, '../../..'), OUT = process.env.NAV_OUT || '/tmp/claude-0/s/725425805060/scratchpad/nav';
export const DATA = process.env.SHOWCASE_ROOT ? path.resolve(process.env.SHOWCASE_ROOT) : ROOT, json = p => { try { return JSON.parse(fs.readFileSync(path.join(DATA, p))); } catch { return null; } };
export const D2R = Math.PI / 180;
export const levels = json('data/levels.json'), shots = json('data/shots.json') || {}, house = makeHouse({ levels, frames: json('data/frames.json'), building: json('data/building.json'), offices: json('data/offices.json') }), tours = w => toursOf(w, json('data/tours.json'), shots);
export const hasReal = !!json(`data/plan/${house.levels[house.at.typical]?.plan}.json`) && !!json('data/offices.json');
export function makeWorld(kind = process.argv.includes('--fixture') || (!hasReal && !process.argv.includes('--real')) ? 'fixture' : 'real', opt = {}) {
  const fx = kind === 'fixture' ? makeFixture() : null, load = async p => json(p);
  const w = new World({ levels, house, offices: fx ? fx.offices : json('data/offices.json') || [], load: fx ? fixtureLoader(fx, load) : load, ...opt }); w.kind = kind; w.fx = fx; return w;
}
export const obsOf = L => L.obs.items.map(o => (o.c ? { k: o.kind, c: o.c, r: o.r } : { k: o.kind, P: o.P }));
export function plot(name, spec) { fs.mkdirSync(OUT, { recursive: true }); const j = path.join(OUT, name + '.json'), p = path.join(OUT, name + '.png'); fs.writeFileSync(j, JSON.stringify(spec)); execFileSync('python3', [path.join(HERE, 'plot.py'), j, p], { stdio: ['ignore', 'ignore', 'inherit'] }); return p; }
let fails = 0, n = 0; export const ok = (c, msg) => { n++; if (!c) { fails++; console.error('  FAIL', msg); } return c; };
export const done = name => { console.log(`${name}: ${n - fails}/${n} checks passed`); process.exitCode = fails ? 1 : 0; };
/** reproducible random numbers */
export const rng = (s = 1) => () => { s |= 0; s = s + 0x6D2B79F5 | 0; let t = Math.imul(s ^ s >>> 15, 1 | s); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };

/** what stands around the building, straight from the survey (on purpose not from around.js) → bump(x, y, z) → name of the thing a camera is in, or null */
export function town(O = json('data/site/objects.json')) {
  if (!O) return () => null; const T = [], turned = (p, w, d, rot) => { const a = (rot || 0) * D2R, c = Math.cos(a), s = Math.sin(a); return [[-w, -d], [w, -d], [w, d], [-w, d]].map(([x, y]) => [p[0] + (x * c - y * s) / 2, p[1] + (x * s + y * c) / 2]); };
  for (const b of O.buildings) for (const p of b.parts?.length ? b.parts : [{ id: '', poly: b.poly, z0: b.ground_dz, z1: b.ground_dz + b.h }]) T.push({ k: 'building', id: `${b.id}/${p.id}`, P: p.poly, z0: p.wall === null ? p.z1 - .4 : p.z0, z1: p.z1 });
  for (const v of O.vehicles_parked) T.push({ k: 'car', id: v.type, P: turned(v.p, v.size[1], v.size[0], v.rot), z0: v.z, z1: v.z + v.size[2] });
  for (const q of O.street) if (q.size) T.push({ k: 'street', id: q.asset, P: turned(q.p, q.size[0], q.size[1], q.rot), z0: /canopy|pergola|umbrella|sail|station|gantry|pavilion/.test(q.asset) ? q.z + q.size[2] - .4 : q.z, z1: q.z + q.size[2] }); else T.push({ k: 'post', id: q.asset, c: q.p, r: .1, z0: q.z, z1: q.z + (q.h || 1) });
  for (const t of O.trees) { const low = t.species === 'shrub' || t.species === 'cypress'; T.push({ k: low ? 'bush' : 'crown', id: t.species, c: t.p, r: t.crown_d / 2 * .8, z0: low ? t.z : t.z + t.h * .4, z1: t.z + t.h * .95 }); if (!low) T.push({ k: 'trunk', id: t.species, c: t.p, r: .15, z0: t.z, z1: t.z + t.h * .5 }); }
  for (const l of [...O.fences, ...O.walls, ...O.hedges]) for (let i = 1; i < l.path.length; i++) { const [a, b] = [l.path[i - 1], l.path[i]], w = (l.w || .15) / 2, d = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1, n = [-(b[1] - a[1]) / d * w, (b[0] - a[0]) / d * w], z = l.z[i] ?? 0; T.push({ k: 'fence', id: l.id || l.species, P: [[a[0] - n[0], a[1] - n[1]], [b[0] - n[0], b[1] - n[1]], [b[0] + n[0], b[1] + n[1]], [a[0] + n[0], a[1] + n[1]]], z0: z, z1: z + l.h }); }
  const G = new Map(), C = 8; for (const o of T) { const X = o.P ? o.P.map(p => p[0]) : [o.c[0] - o.r, o.c[0] + o.r], Y = o.P ? o.P.map(p => p[1]) : [o.c[1] - o.r, o.c[1] + o.r]; for (let i = Math.floor(Math.min(...X) / C); i <= Math.floor(Math.max(...X) / C); i++) for (let j = Math.floor(Math.min(...Y) / C); j <= Math.floor(Math.max(...Y) / C); j++) { const k = `${i},${j}`; G.has(k) ? G.get(k).push(o) : G.set(k, [o]); } }
  const pip = (P, x, y) => { let c = false; for (let i = 0, j = P.length - 1; i < P.length; j = i++) if ((P[i][1] > y) !== (P[j][1] > y) && x < (P[j][0] - P[i][0]) * (y - P[i][1]) / (P[j][1] - P[i][1]) + P[i][0]) c = !c; return c; };
  return (x, y, z) => { for (const o of G.get(`${Math.floor(x / C)},${Math.floor(y / C)}`) || []) if (z > o.z0 - .3 && z < o.z1 && (o.P ? pip(o.P, x, y) : Math.hypot(x - o.c[0], y - o.c[1]) < o.r)) return `${o.k} ${o.id}`; return null; };
}
