// Merge data/materials.d/*.json -> data/materials.json (later files may add ids, never redefine: first definition wins, conflicts are listed).
import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath } from 'node:url';
const D = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../data'), out = {}, from = {}, clash = [];
const files = fs.readdirSync(D + '/materials.d').filter(f => f.endsWith('.json')).sort((a, b) => b.startsWith('textures') - a.startsWith('textures') || a.localeCompare(b)); // the Materials team wins
for (const f of files) for (const [k, v] of Object.entries(JSON.parse(fs.readFileSync(`${D}/materials.d/${f}`)))) { if (k.startsWith('_')) continue; if (out[k]) { clash.push(`${k}: ${from[k]} > ${f}`); continue; } out[k] = v; from[k] = f; }
fs.writeFileSync(D + '/materials.json.tmp', JSON.stringify(Object.fromEntries(Object.entries(out).sort()), null, 1)); fs.renameSync(D + '/materials.json.tmp', D + '/materials.json');
console.log(`${Object.keys(out).length} materials from ${files.length} files`, clash.length ? '| kept first definition of: ' + clash.join(', ') : '');
