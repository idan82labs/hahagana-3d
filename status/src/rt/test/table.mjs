// Does a hit find in the table of the ray tracer what the shader takes the numbers for? Above all the flags: the first eight bits belong to the material system (FLAG in render/materials.js), everything above to writeMaterials() in tables.js.
// Whatever new flag materials.js gets, no bit of it may arrive up there: 256 once meant both "set without relief" and "paint of the instance", and every stone floor was black in mirrors. No browser: node src/rt/test/table.mjs
import fs from 'node:fs'; import { registerHooks } from 'node:module'; import { fileURLToPath, pathToFileURL } from 'node:url';
const SRC = fileURLToPath(new URL('../../', import.meta.url)), three = pathToFileURL(process.env.THREE_JS || SRC + '../../vendor/three/build/three.module.js').href; registerHooks({ resolve: (id, cx, next) => (id === 'three' ? { url: three, shortCircuit: true } : next(id, cx)) });
const { writeMaterials } = await import('../tables.js'), { glassKind } = await import('../flags.js'), read = f => fs.readFileSync(SRC + f, 'utf8'); let bad = 0; const check = (ok, ...what) => { if (!ok) { bad++; console.log('BAD ', ...what); } };

const FLAG = new Function('return ' + read('render/materials.js').match(/const FLAG = (\{[^}]*\})/)[1])(), all = Object.values(FLAG).reduce((a, b) => a | b, 0), PER = 8 * 4; // 8 texels a row
const rows = [['plain', {}, 0], ['with every flag', {}, all & ~FLAG.glass], ['with flags that do not exist yet', {}, 0xffffff & ~FLAG.glass], ['car_paint', { slot: 'paint' }, all & ~FLAG.glass, 7], ['glass_facade', {}, all], ['glass_retail', {}, FLAG.glass], ['glass_spandrel', {}, FLAG.glass]];
const D = new Float32Array(rows.length * PER); rows.forEach(([, , flags, slot = -1], r) => { D.set([.1, .2, .3, .4 /* rough */, 0, .6 /* coat */], r * PER); D.set([.5 /* spec */, flags, slot, .7], r * PER + 16); D.set([.11, .22, .33], r * PER + 20); D[r * PER + 11] = D[r * PER + 12] = -1; });
const T = new Uint32Array(2 * 1024 * 8), M = { table: { texture: { image: { data: D, width: 8 } }, ids: rows.map(r => r[0]), defs: Object.fromEntries(rows) } }; writeMaterials(T, M, new Map());
rows.forEach(([id, , flags, slot], r) => { const plant = flags & 8 && slot !== -2;
  const w = T[r * 8 + 3], pane = /^glass/.test(id);
  check((w & 255) === (flags & (slot === -2 ? 247 : 255) | (pane ? 32 : 0)), id, 'flags of the material', w & 255); check(!!(w & 256) === (slot === 7), id, 'bit 256: colour comes from the instance, black for everything without a paint'); check((w >>> 9 & 3) === (pane ? glassKind(id) : 0), id, 'kind of glass', w >>> 9 & 3); check((w >>> 11 & 31) === (plant ? 2 : 0), id, 'bit 4096: a plant, not skin or hair; the other bits are free', w >>> 11 & 31);
  check((w >>> 16 & 255) === 128, id, 'specular', w >>> 16 & 255); check(w >>> 24 === 153, id, 'clear coat', w >>> 24); });
// the numbers in the shaders
const glsl = ['rt/trace.glsl.js', 'rt/ground.js', 'render/glsl/rtfx_trace.glsl.js', 'render/glsl/rtfx_gather.glsl.js'].map(read).join('\n'), used = [...glsl.matchAll(/\bfl & (\d+)u/g)].map(m => +m[1]), names = { foliage: 8, glass: 32, two_sided: 4 };
for (const [k, v] of Object.entries(names)) check(FLAG[k] === v, `${k} is ${FLAG[k]} in materials.js, the shaders of the ray tracer read ${v}`); check(used.length > 4, 'the shaders no longer read flags as `fl & 8u`: adapt this test');
console.log(bad ? `${bad} FAILED` : `table: ok (${Object.keys(FLAG).length} flags, highest ${Math.max(...Object.values(FLAG))})`); process.exit(bad ? 1 : 0);
