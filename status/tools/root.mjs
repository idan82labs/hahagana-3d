// Where a tool finds its building (PIPELINE.md section 2); the same as pipeline/lib/root.py.
// HOME = status/ (code, library), ROOT = the building's folder: SHOWCASE_ROOT, otherwise HOME, WORK = SHOWCASE_WORK, otherwise ROOT/work (STATUS: the scratch folder used so far), REPO = folder that holds status/ and vendor/,
// PAGE = path of the building's page on the server of serve.mjs, which serves the folder above ROOT
import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath } from 'node:url';
const env = process.env, full = p => path.resolve(p.replace(/^~(?=\/)/, env.HOME || '~')), real = p => (fs.existsSync(p) ? fs.realpathSync(p) : p);
const here = path.dirname(fileURLToPath(import.meta.url)), at = process.argv.indexOf('--root'), said = at > 0 && process.argv[1] && path.dirname(real(path.resolve(process.argv[1]))) === here ? process.argv[at + 1] : ''; if (said) env.SHOWCASE_ROOT = said; // node tools/X.mjs --root DIR = SHOWCASE_ROOT=DIR node tools/X.mjs
export const HOME = path.resolve(here, '..'), REPO = path.dirname(HOME), ROOT = env.SHOWCASE_ROOT ? real(full(env.SHOWCASE_ROOT)) : HOME, OWN = ROOT === HOME;
const S = env.SCRATCH || '/tmp/claude-0/s/725425805060/scratchpad'; export const WORK = env.SHOWCASE_WORK ? full(env.SHOWCASE_WORK) : !OWN ? path.join(ROOT, 'work') : fs.existsSync(S) ? S : path.join(HOME, 'work'), PAGE = `/${path.basename(ROOT)}/`;
/** a JSON file of the building; `other` if it is not there */
export const read = (name, other) => { const f = path.join(ROOT, name); if (!fs.existsSync(f) && other !== undefined) return other; return JSON.parse(fs.readFileSync(f, 'utf8')); };
/** storeys, lowest first, with `role` and `plan` always there (files without roles are older ones of STATUS: the first is the ground floor, the last the roof) */
export const levels = () => read('data/levels.json').levels.map((l, i, L) => ({ role: i === 0 ? 'ground' : i === L.length - 1 ? 'roof' : 'office', plan: l.id, ...l }));

/** tools/library.json: what every building sees of status/. A pattern: * = anything but a slash, ** = anything, {a,b} = one of these */
const pattern = p => new RegExp(`^${p.replace(/[.+^$()|[\]\\]/g, '\\$&').replace(/\{([^}]*)\}/g, (_, l) => `(${l.replaceAll(',', '|')})`).replace(/\*\*/g, '\u0001').replace(/\*/g, '[^/]*').replace(/\u0001/g, '.*')}$`);
const L = JSON.parse(fs.readFileSync(path.join(HOME, 'tools/library.json'), 'utf8')), YES = L.files.map(pattern), NO = L.not.map(pattern);
export const inLibrary = p => YES.some(r => r.test(p)) && !NO.some(r => r.test(p));

/** files that a building may do without: the page asks for them, finds nothing (404) and goes on → what to tell a person about it ('' = nothing), null for every other message */
const SPARE = [[/assets\/rooms\//, 'no rooms behind closed windows yet: made with --quality full'], [/assets\/poster\//, 'no picture behind the loading line yet: made with --quality full'], [/assets\/far\//, 'no far landscape'], [/data\/plan\/common\.json|data\/(day|look)\.json|data\/instances\/bld_exterior\.json|data\/site\/seen\.json/, ''], [/assets\/bake\/probes\//, 'no reflections of the rooms yet: made with --quality full']];
export const spare = text => {
  if (/interiors: files not there yet/.test(text)) return (text.match(/assets\/[\w/.-]+/g) || ['']).some(f => fs.existsSync(path.join(ROOT, f))) ? null : 'no furniture yet: made by the stage fitout'; // files that the building has but the page does not find are a fault
  const storey = /data\/layouts\/(\w+)\.json/.exec(text)?.[1]; if (storey && /\b404\b/.test(text)) return levels().some(l => l.plan === storey && l.role === 'office') ? null : ''; // a roof or a ground floor without offices has no layouts
  return (/\b404\b|not in the release|no such file/i.test(text) ? SPARE.find(([r]) => r.test(text))?.[1] : null) ?? null;
};
