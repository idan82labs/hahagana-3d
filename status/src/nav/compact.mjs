// data/site/walk.json and obstacles.json out of the full survey (ground, levels, objects.json of pipeline/site): only what navigation reads, in centimetres, about a fifth of the bytes. The page loads nothing else of the survey,
// neither here nor in a release, so both behave alike. Run it again after pipeline/site: node src/nav/compact.mjs [building folder]      (not part of the page)
// Buildings whose site is made from a plot (pipeline/plot) write the two files themselves. What they may hold: PIPELINE.md 3.8.
import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath } from 'node:url';
import { packGrid } from './site.js';
const ROOT = path.resolve(process.argv[2] || path.join(path.dirname(fileURLToPath(import.meta.url)), '../..')), DIR = path.join(ROOT, 'data/site'), read = n => { try { return JSON.parse(fs.readFileSync(path.join(DIR, `${n}.json`), 'utf8')); } catch { return null; } };
const G = read('ground'), L = read('levels'), O = read('objects'), old = { walk: read('walk'), obstacles: read('obstacles') }; if (!G || !L || !O) { console.error(`no survey in ${DIR}`); process.exit(1); }
const cm = v => Math.round(v * 100) / 100, P = l => l?.map(p => [cm(p[0]), cm(p[1])]), some = o => Object.fromEntries(Object.entries(o).filter(([, v]) => v !== undefined && !(Array.isArray(v) && !v.length)));
const grid = g => ({ x0: g.x0, y0: g.y0, step: g.step || g.dx, nx: g.nx, ny: g.ny, unit: .01, z: packGrid(g.z.flat().map(v => Math.round(v * 100)), g.nx) });
const top = p => Math.max(p.z1 ?? -1e9, ...Object.entries(p.roof || {}).filter(([k, v]) => k[0] === 'z' && Number.isFinite(v)).map(e => e[1]));

/** how far one can walk, and what the survey does not have: kept from the file that is there */
const walk = { _doc: 'Ground outside as navigation needs it, made by src/nav/compact.mjs from ground.json and levels.json. Plan metres; heights of the grids in centimetres (unit).', schema: 'showcase-walk/1', limits: old.walk?.limits || [-95, -95, 170, 135],
  surfaces: G.surfaces.map(s => some({ id: s.id, group: s.group, kind: s.kind, ref: s.ref, dz: s.dz || undefined, poly: P(s.poly), holes: s.holes?.map(P) })),
  stairs: G.stairs.map(s => some({ id: s.id, foot: P(s.foot), top: P(s.top), z_foot: s.z_foot, z_top: s.z_top })), walls: G.walls.map(w => some({ id: w.id, w: w.w, z_top: w.z_top, closed: w.closed || undefined, path: P(w.path) })),
  anchors: G.anchors.map(a => some({ id: a.id, p: P([a.p])[0], size: a.size, rot: a.rot, z_top: a.z_top })), markings: G.markings.filter(m => m.kind === 'crosswalk').map(m => ({ id: m.id, kind: m.kind, quads: m.quads.map(P) })), fields: Object.fromEntries(Object.entries(L.fields).map(([k, g]) => [k, grid(g)])), grid: grid(L) };
/** cameras rise over what stands within R metres of the middle (around.js); more than half of the trees of the survey lie further out */ const C = old.obstacles?.centre || [33, 16], R = old.obstacles?.reach || 230, near = q => Math.hypot(q.p[0] - C[0], q.p[1] - C[1]) < R + 2, r1 = v => Math.round(v * 10) / 10;
/** things of one kind as rows of numbers: { kind: [[…], …] } */ const by = (l, kind, row) => { const o = {}; for (const q of l) if (near(q)) (o[kind(q)] ||= []).push(row(q)); return o; };
const path_ = l => l.map(f => some({ id: f.id || f.kind || f.species, w: f.w, h: f.h, path: P(f.path) })), obstacles = { _doc: 'What stands around the building, for pedestrians and for cameras that pass over it, made by src/nav/compact.mjs from objects.json. Plan metres, heights in metres.', schema: 'showcase-obstacles/1', centre: C, reach: R,
  /** set by hand: things that no list has. They stay when this is run again */ obstacles: old.obstacles?.obstacles || [],
  buildings: O.buildings.map(b => some({ id: b.id, ground_dz: cm(b.ground_dz || 0), ...(b.parts?.some(p => p.poly?.length > 2 && top(p) > -1e8) ? { parts: b.parts.filter(p => p.poly?.length > 2).map(p => some({ id: p.id, poly: P(p.poly), z0: p.z0, z1: cm(top(p)), wall: p.wall === null ? null : undefined })) } : { poly: P(b.poly), h: b.h, z_top: b.z_top }), free: b.free?.map(f => some({ kind: f.kind, poly: P(f.poly), p: f.p && P([f.p])[0], size: f.size, rot: f.rot, h: f.h })) })),
  fences: path_(O.fences), walls: path_(O.walls), hedges: path_(O.hedges), /** x, y, height, width of the crown */ trees: by(O.trees, t => t.species, t => [...P([t.p])[0], cm(t.h), cm(t.crown_d ?? 2)]), street: O.street.filter(near).map(s => some({ asset: s.asset, p: P([s.p])[0], size: s.size, rot: s.size ? r1(s.rot || 0) : undefined, h: s.h })),
  /** x, y, direction, length, width, height */ vehicles_parked: by(O.vehicles_parked, v => v.type, v => [...P([v.p])[0], r1(v.rot || 0), ...v.size]) };
/** a line per entry of the lists */
const lines = v => (Array.isArray(v) && typeof v[0] === 'object' ? `[\n${v.map(x => `  ${JSON.stringify(x)}`).join(',\n')}\n ]` : v && typeof v === 'object' && !Array.isArray(v) ? `{\n${Object.entries(v).map(([k, x]) => `  ${JSON.stringify(k)}: ${JSON.stringify(x)}`).join(',\n')}\n }` : JSON.stringify(v));
const text = o => `{\n${Object.entries(o).map(([k, v]) => ` ${JSON.stringify(k)}: ${lines(v)}`).join(',\n')}\n}\n`;
for (const [n, o] of Object.entries({ walk, obstacles })) { const t = text(o); fs.writeFileSync(path.join(DIR, `${n}.json`), t); console.log(`data/site/${n}.json ${t.length} bytes`); }
