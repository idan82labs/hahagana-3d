// Merge data/materials.d/*.json -> data/materials.json (later files may add ids, never redefine: first definition wins, conflicts are listed).
import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath } from 'node:url';
const D = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../data'), out = {}, from = {}, clash = [];
const files = fs.readdirSync(D + '/materials.d').filter(f => f.endsWith('.json')).sort((a, b) => b.startsWith('textures') - a.startsWith('textures') || a.localeCompare(b)); // the Materials team wins
for (const f of files) for (const [k, v] of Object.entries(JSON.parse(fs.readFileSync(`${D}/materials.d/${f}`)))) { if (k.startsWith('_')) continue; if (out[k]) { clash.push(`${k}: ${from[k]} > ${f}`); continue; } out[k] = v; from[k] = f; }
// mean colour of rows with a texture set that do not state one (rays and coarse models see it): colour x mean of the set, which pipeline/textures/small.py measures
let mean = {}; try { mean = JSON.parse(fs.readFileSync(D + '/../assets/tex_lo/sets.json')).mean || {}; } catch { /* no small textures yet */ }
const lin = h => [1, 3, 5].map(i => { const c = parseInt(h.slice(i, i + 2), 16) / 255; return c <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4; }); let filled = 0;
for (const [k, v] of Object.entries(out)) if (v.set && !v.avg && mean[v.set] && (!v.color || /^#[0-9a-f]{6}$/i.test(v.color))) { out[k] = { ...v, avg: (v.color ? lin(v.color) : [1, 1, 1]).map((c, i) => +(c * mean[v.set][i]).toFixed(4)) }; filled++; }
fs.writeFileSync(D + '/materials.json.tmp', JSON.stringify(Object.fromEntries(Object.entries(out).sort()), null, 1)); fs.renameSync(D + '/materials.json.tmp', D + '/materials.json');
console.log(`${Object.keys(out).length} materials from ${files.length} files`, filled ? `| mean colour filled in for ${filled}` : '', clash.length ? '| kept first definition of: ' + clash.join(', ') : '');
