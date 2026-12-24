// Shared helpers of the node tests: a World on the real data (default when present) or on the fixture, and plotting.
import fs from 'node:fs'; import path from 'node:path'; import { execFileSync } from 'node:child_process'; import { fileURLToPath } from 'node:url';
import { World } from '../world.js'; import { makeFixture, fixtureLoader } from './fixture.mjs';
export const HERE = path.dirname(fileURLToPath(import.meta.url)), ROOT = path.resolve(HERE, '../../..'), OUT = process.env.NAV_OUT || '/tmp/claude-0/s/725425805060/scratchpad/nav';
export const json = p => { try { return JSON.parse(fs.readFileSync(path.join(ROOT, p))); } catch { return null; } };
export const D2R = Math.PI / 180;
export const levels = json('data/levels.json'), shots = json('data/shots.json');
export const hasReal = !!json('data/plan/L06.json') && !!json('data/offices.json');
export function makeWorld(kind = process.argv.includes('--fixture') || (!hasReal && !process.argv.includes('--real')) ? 'fixture' : 'real', opt = {}) {
  const fx = kind === 'fixture' ? makeFixture() : null, load = async p => json(p);
  const w = new World({ levels, offices: fx ? fx.offices : json('data/offices.json') || [], load: fx ? fixtureLoader(fx, load) : load, ...opt }); w.kind = kind; w.fx = fx; return w;
}
export const obsOf = L => L.obs.items.map(o => (o.c ? { k: o.kind, c: o.c, r: o.r } : { k: o.kind, P: o.P }));
export function plot(name, spec) { fs.mkdirSync(OUT, { recursive: true }); const j = path.join(OUT, name + '.json'), p = path.join(OUT, name + '.png'); fs.writeFileSync(j, JSON.stringify(spec)); execFileSync('python3', [path.join(HERE, 'plot.py'), j, p], { stdio: ['ignore', 'ignore', 'inherit'] }); return p; }
let fails = 0, n = 0; export const ok = (c, msg) => { n++; if (!c) { fails++; console.error('  FAIL', msg); } return c; };
export const done = name => { console.log(`${name}: ${n - fails}/${n} checks passed`); process.exitCode = fails ? 1 : 0; };
/** reproducible random numbers */
export const rng = (s = 1) => () => { s |= 0; s = s + 0x6D2B79F5 | 0; let t = Math.imul(s ^ s >>> 15, 1 | s); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
