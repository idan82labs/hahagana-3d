// Merges the teams' fragments into the two lists the interface shows: data/gaps/*.json -> data/gaps.json (missing brochure data and what the model assumes) and data/credits/*.json -> data/credits.json.
// usage: node tools/notes.mjs          Technical notes on the renderer stay in their fragments; floor 4 is shown with its current division only.
import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath } from 'node:url';
const HERE = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..'), SHOW = /^(plans|photogrammetry|building|site)/, HIDE = /18[- ]office|older (division|version|layout)|earlier (division|version)|superseded|page 22\b|p\.? ?22\b/i;
const read = d => fs.readdirSync(path.join(HERE, 'data', d)).filter(f => f.endsWith('.json')).sort().map(f => [f, JSON.parse(fs.readFileSync(path.join(HERE, 'data', d, f), 'utf8'))]);
export function notes() {
  const gaps = read('gaps').filter(([f]) => SHOW.test(f)).flatMap(([, l]) => l).filter(g => !HIDE.test(JSON.stringify(g))), seen = new Set();
  const credits = read('credits').flatMap(([, l]) => (Array.isArray(l) ? l : Object.values(l).flat())).filter(c => { const k = `${c.name}|${c.author}`; return !seen.has(k) && seen.add(k); });
  return { 'data/gaps.json': gaps, 'data/credits.json': credits };
}
if (path.resolve(process.argv[1] || '') === fileURLToPath(import.meta.url)) for (const [f, l] of Object.entries(notes())) { fs.writeFileSync(path.join(HERE, f), `[\n${l.map(x => JSON.stringify(x)).join(',\n')}\n]\n`); console.log(f, l.length); }
