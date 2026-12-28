// furniture_catalog.json (seed) + furniture.d/*.json -> data/furniture.json (used by the runtime and the fit-out generator)
import fs from 'node:fs'; import { ROOT as S } from './root.mjs';
const D = S + '/data', C = JSON.parse(fs.readFileSync(D + '/furniture_catalog.json'));
for (const f of fs.existsSync(D + '/furniture.d') ? fs.readdirSync(D + '/furniture.d').filter(f => f.endsWith('.json')).sort() : []) for (const [k, v] of Object.entries(JSON.parse(fs.readFileSync(`${D}/furniture.d/${f}`)))) if (!k.startsWith('_')) C[k] = { ...(C[k] || { glb: `assets/furniture/${k}.glb` }), ...v };
let have = 0; for (const [k, v] of Object.entries(C)) { v.ready = fs.existsSync(`${S}/${v.glb}`); have += v.ready; }
fs.writeFileSync(D + '/furniture.json.tmp', JSON.stringify(C, null, 0).replace(/\},"/g, '},\n"')); fs.renameSync(D + '/furniture.json.tmp', D + '/furniture.json') /* in the folder of a building there was a link to the library: it becomes a file */; console.log(`${Object.keys(C).length} catalogue items, ${have} modelled; missing: ${Object.keys(C).filter(k => !C[k].ready).join(' ')}`);
