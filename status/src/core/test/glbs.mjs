// For the tests in this folder: every model of the site as parts for mergeParts() of render/mat_geometry.js, in Node. --wasm FILE, --src DIR (default: this tree), --dirs geo,furniture,plants,vehicles, --only TEXT in the name
import fs from 'node:fs'; import path from 'node:path'; import { registerHooks } from 'node:module'; import { fileURLToPath } from 'node:url';
export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../..') + '/', V = `file://${path.resolve(ROOT, '../vendor/three')}/`; registerHooks({ resolve(s, c, next) { return s === 'three' ? { url: V + 'build/three.module.js', shortCircuit: true } : s.startsWith('three/addons/') ? { url: V + 'examples/jsm/' + s.slice(13), shortCircuit: true } : next(s, c); } });
export const arg = (k, d) => { const i = process.argv.indexOf('--' + k); return i > 0 ? process.argv[i + 1] : d; }, SRC = path.resolve(arg('src', ROOT + 'src')) + '/', bytes = p => { const b = fs.readFileSync(p); return b.buffer.slice(b.byteOffset, b.byteOffset + b.length); };
const { GLTFLoader } = await import('three/addons/loaders/GLTFLoader.js'), { MeshoptDecoder } = await import('three/addons/libs/meshopt_decoder.module.js'); globalThis.self ??= globalThis; await MeshoptDecoder.ready; const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder); loader.register(() => ({ name: 'none', loadTexture: () => Promise.resolve(null) }));
/** what the kernels need of the app */
export const ctx = { assets: { bin: async () => bytes(arg('wasm', ROOT + 'assets/core/status_core.wasm')) } }, { kernel, helper } = await import(SRC + 'core/native.js'), core = await kernel(ctx); if (!core) throw new Error('no WebAssembly');
export async function* models(dirs = arg('dirs', 'geo,furniture,plants,vehicles')) {
  const only = arg('only', ''); for (const dir of dirs.split(',')) for (const f of fs.readdirSync(ROOT + 'assets/' + dir).filter(f => f.endsWith('.glb') && f.includes(only))) {
    let scene; try { ({ scene } = await loader.parseAsync(bytes(`${ROOT}assets/${dir}/${f}`), '')); } catch (e) { console.log('not read', f, String(e).slice(0, 80)); continue; } scene.updateMatrixWorld(true);
    const parts = []; scene.traverse(o => { if (o.isMesh) parts.push({ geometry: o.geometry, matrix: o.matrixWorld.clone(), material: parts.length % 700, office: parts.length % 5 }); }); if (parts.length) yield { dir, name: `${dir}/${f}`, parts };
  }
}
export const raw = g => Object.fromEntries([...Object.entries(g.attributes).map(([n, a]) => [n, a.isInterleavedBufferAttribute ? a.data.array : a.array]), ['index', g.index.array], ['box', [...g.boundingBox.min, ...g.boundingBox.max, g.boundingSphere.radius]]]);
/** numbers that are not the same in two geometries, per array */
let bad = 0; const wrong = []; export function same(name, a, b) {
  for (const n of new Set([...Object.keys(a), ...Object.keys(b)])) { const x = a[n], y = b[n]; let d = x && y && x.length === y.length && x.constructor === y.constructor ? 0 : -1; if (!d) for (let i = 0; i < x.length; i++) if (x[i] !== y[i] && !(x[i] !== x[i] && y[i] !== y[i])) d++; if (d) { bad++; if (wrong.length < 12) wrong.push(`${name} ${n}: ${d < 0 ? `${x?.length} ${x?.constructor.name}, ${y?.length} ${y?.constructor.name}` : `${d} of ${x.length} differ`}`); } }
}
export function report(what, sums) {
  console.log(bad ? 'FAIL' : 'ok  ', `${what}: ${bad} arrays differ`); wrong.forEach(w => console.log('    ', w)); const keys = Object.keys(Object.values(sums)[0] || {});
  console.log('ms (shortest of three)'.padEnd(24), ...keys.map(k => k.padStart(11))); for (const [k, s] of Object.entries(sums)) console.log(k.padEnd(24), ...keys.map(q => s[q].toFixed(0).padStart(11))); process.exit(bad ? 1 : 0);
}
