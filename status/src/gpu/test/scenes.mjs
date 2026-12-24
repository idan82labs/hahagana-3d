// Small hand-made scenes in the format of photo_scene.js, for comparing the shaders with rt-core. Metres, y up.
const norm = v => { const l = Math.hypot(...v) || 1; return v.map(x => x / l); }, cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], sub = (a, b) => a.map((x, i) => x - b[i]), add = (a, b, k = 1) => a.map((x, i) => x + b[i] * k);
const oct = n => { const s = Math.abs(n[0]) + Math.abs(n[1]) + Math.abs(n[2]); let x = n[0] / s, y = n[1] / s; if (n[2] < 0) [x, y] = [(1 - Math.abs(y)) * (x >= 0 ? 1 : -1), (1 - Math.abs(x)) * (y >= 0 ? 1 : -1)]; const q = v => Math.round(Math.max(-1, Math.min(1, v)) * 32767) & 0xffff; return (q(x) | q(y) << 16) >>> 0; };
/** collects vertices, triangles, panes of one mesh */
export function shape() {
  const V = [], I = [], M = [], P = [], S = {
    vert(p, n, uv = [0, 0], { office = 0, pane = 0, tint = 0xffffffff } = {}) { V.push({ p, n: oct(norm(n)), uv, tint, ext: office | pane << 12 }); return V.length - 1; },
    /** o + u + v; the front is the side from which u -> v turns anticlockwise. uv in metres unless given */
    quad(row, o, u, v, { uv = null, n = null, office = 0, pane = null, tint } = {}) { const m = n || cross(u, v), s = uv || (pane ? [1, 1] : [Math.hypot(...u), Math.hypot(...v)]); let k = 0; if (pane) { P.push(...pane); k = P.length / 4; } const q = [[0, 0], [1, 0], [1, 1], [0, 1]].map(([a, b]) => S.vert(add(add(o, u, a), v, b), m, [a * s[0], b * s[1]], { office, pane: k, tint })); I.push(q[0], q[1], q[2], q[0], q[2], q[3]); M.push(row, row); return S; },
    box(row, a, b, o) { const d = sub(b, a), [x, y, z] = [[d[0], 0, 0], [0, d[1], 0], [0, 0, d[2]]]; S.quad(row, a, z, y, o); S.quad(row, add(a, x), y, z, o); S.quad(row, a, x, z, o); S.quad(row, add(a, y), z, x, o); S.quad(row, a, y, x, o); S.quad(row, add(a, z), x, y, o); return S; },
    ball(row, c, r, W = 48, H = 24, o) { const q = []; for (let j = 0; j <= H; j++) for (let i = 0; i <= W; i++) { const a = i / W * 2 * Math.PI, b = j / H * Math.PI, n = [Math.sin(b) * Math.cos(a), Math.cos(b), Math.sin(b) * Math.sin(a)]; q.push(S.vert(add(c, n, r), n, [i / W * 6.28 * r, j / H * 3.14 * r], o)); } for (let j = 0; j < H; j++) for (let i = 0; i < W; i++) { const a = q[j * (W + 1) + i], b = q[j * (W + 1) + i + 1], d = q[(j + 1) * (W + 1) + i], e = q[(j + 1) * (W + 1) + i + 1]; if (j) { I.push(a, b, e); M.push(row); } if (j < H - 1) { I.push(a, e, d); M.push(row); } } return S; },
    get data() { return { V, I, M, P }; } };
  return S;
}
const BAND = 12 * Math.PI / 180, e5 = c => { const m = Math.max(...c, 1e-5), e = Math.max(Math.floor(Math.log2(m)) + 16, 0), d = 2 ** (e - 24), q = v => Math.min(Math.round(v / d), 511); return (q(c[0]) | q(c[1]) << 9 | q(c[2]) << 18 | e << 27) >>> 0; };
/** f(direction) in kilonits -> picture as photo_images.js makes it; sun: { dir, e } */
export function sky(f, sun, w = 512, h = 128) { const px = new Uint32Array(w * h); for (let j = 0; j < h; j++) { const s = ((j + .5) / h - .5) * 2, t = Math.abs(s), a = t < .5 ? t * 2 * BAND : BAND + (t - .5) * 2 * (Math.PI / 2 - BAND), el = Math.sign(s) * a; for (let i = 0; i < w; i++) { const az = (i + .5) / w * 2 * Math.PI, c = Math.cos(el); px[j * w + i] = e5(f([c * Math.cos(az), Math.sin(el), c * Math.sin(az)]).map(v => v * 32)); } } return { w, h, px, scale: 1 / 32, sunDir: norm(sun?.dir || [0, 1, 0]), sunE: sun?.e || [0, 0, 0] }; }
/** meshes: [{ shape, items: [14 numbers each] | undefined }] -> what the packer hands over */
/** the same materials as rows of the real-time renderer (render/materials.js, only what these scenes use) */
const CHANNEL = { office: 0, common: 1, facade: 2, sign: 3, street: 4, retail: 5, screen: 6, vehicle: 7 }, linear = hex => [1, 3, 5].map(i => { const v = parseInt(hex.slice(i, i + 2), 16) / 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; });
const appRow = (d, glass) => { const c = linear(d.color), e = d.emit, f = d.flags || [], has = k => f.includes(k); return glass ? Array(32).fill(0) : [...c, d.rough ?? .7, d.metal ?? 0, d.coat ?? 0, d.coatRough ?? .05, d.sheen ?? 0, 0, 1, 0, 0, d.set || d.atlas ? 0 : -1, 1 / (d.tile || 1), d.normal ?? 1, d.roughTex ?? 1, d.spec ?? .5, (has('stochastic') ? 1 : 0) + (has('wet') ? 16 : 0), -1, d.translucency ?? 0, ...(d.avg || c), 0, d.macro ?? .16, d.macroRough ?? d.macro ?? .16, 0, d.aniso ?? 0, .3, 0, 0, 0]; };
export function pack({ materials, glass = {}, meshes, dim = [1, 1, 1, 1], lamps = Array(8).fill(1), wet = 0, pictures = [], noise = null, sky, app = false }) {
  const names = Object.keys(materials).sort(), row = n => names.indexOf(n), chunks = [], list = [], parts = []; let at = 0;
  const chunk = arrays => { const from = at, out = arrays.map(a => { const o = (at - from) / 4; parts.push(new Uint8Array(a.buffer, a.byteOffset, a.byteLength)); at += a.byteLength; const pad = -at & 3; if (pad) { parts.push(new Uint8Array(pad)); at += pad; } return [o, a.length]; }); chunks.push([from, at]); return out; };
  meshes.forEach((m, c) => { const { V, I, M, P } = m.shape.data, u = new Uint32Array(V.length * 8), f = new Float32Array(u.buffer); V.forEach((v, i) => { f.set(v.p, i * 8); u[i * 8 + 3] = v.n; f.set(v.uv, i * 8 + 4); u[i * 8 + 6] = v.tint; u[i * 8 + 7] = v.ext; }); const [v, t, k, p] = chunk([u, Uint32Array.from(I), Uint16Array.from(M, row), Float32Array.from(P)]); if (M.some(n => row(n) < 0)) throw new Error('unknown material'); list.push({ c, v, t, m: k, p }); });
  const items = chunk(meshes.map(m => Float32Array.from(m.items || [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 0, 0]))); list.forEach((m, i) => { m.x = items[i]; });
  return { head: { materials: JSON.stringify(materials), rows: names.join('\n'), glass: Object.entries(glass).map(([k, v]) => [row(k), v]), meshes: list, chunks, hidden: false, lamps, wet, dim, ...(app ? { app: Float32Array.from(names.flatMap(n => appRow(materials[n], glass[n]))), wear: 0, levels: Array(12).fill(0) } : {}) }, blob: new Blob(parts), textures: { list: pictures }, sky, noise };
}
/** view as three.js gives it */
export function camera(eye, look, fov, w, h) { const z = norm(sub(eye, look)), x = norm(cross([0, 1, 0], z)), y = cross(z, x), f = 1 / Math.tan(fov * Math.PI / 360); return { w, h, world: [...x, 0, ...y, 0, ...z, 0, ...eye, 1], proj: [f * h / w, 0, 0, 0, 0, f, 0, 0, 0, 0, -1, -1, 0, 0, -.2, 0] }; }

// ---------------------------------------------------------------- pictures
const picture = (set, map, size, f) => { const px = new Uint8Array(size * size * 4); for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) { const c = f(x / size, y / size); for (let k = 0; k < 4; k++) px[(y * size + x) * 4 + k] = Math.round(Math.max(0, Math.min(1, c[k])) * 255); } return { set, map, size, cut: !!f.cut, px }; };
const wave = (u, v) => .5 + .25 * Math.sin(u * 6 * Math.PI) * Math.sin(v * 4 * Math.PI) + .25 * Math.sin((u + v) * 10 * Math.PI);
export const pictures = () => [picture('tiles', 'albedo', 64, (u, v) => ((Math.floor(u * 4) + Math.floor(v * 4)) % 2 ? [.75, .7, .6, 1] : [.35, .4, .45, 1])), picture('tiles', 'normal', 64, (u, v) => { const n = norm([Math.cos(u * 16 * Math.PI) * .25, Math.cos(v * 16 * Math.PI) * .25, 1]); return [...n.map(x => x * .5 + .5), 1]; }), picture('tiles', 'arh', 64, (u, v) => [1, .3 + .4 * wave(u, v), wave(v, u), 1]), picture('leaf', 'albedo', 32, Object.assign((u, v) => [.2, .5, .1, Math.hypot(u - .5, v - .5) < .4 ? 1 : 0], { cut: true })), picture('leaf', 'arh', 32, Object.assign(() => [1, .6, .5, 1], { cut: true }))];
/** clouds of values, as macroNoise() of mat_textures.js */
export const noise = (n = 64) => ({ n, px: Uint8Array.from({ length: n * n * 4 }, (_, i) => { const p = i >> 2, x = (p % n) / n, y = (p / n | 0) / n, k = i & 3; return k === 3 ? 255 : 127 + 90 * Math.sin((x * (2 + k) + .3 * k) * 2 * Math.PI) * Math.cos(y * (3 - k) * 2 * Math.PI); }) });

// ---------------------------------------------------------------- scenes
const CLEAR = [.09, .09, .09, .09, .09, .09, .78, .8, .78, 0, 0, 0, .5, 0, .002, 0, .0005], COATED = [.2, .24, .3, .12, .11, .1, .42, .47, .44, 0, 0, 0, .4, 1, .001, .004, .0006], PANEL = [.2, .24, .3, .1, .1, .1, .3, .35, .33, .05, .06, .07, .4, 1, .001, 0, 0];
const blue = d => (d[1] > 0 ? [1.2 + 2 * d[1], 2 + 2.5 * d[1], 3.5 + 3 * d[1]].map(v => v * .5) : [.5, .45, .4]);
export const SCENES = {
  /** everything white under an even white sky: nothing may be visible */
  furnace(w = 64, h = 48, { app = false } = {}) {
    const balls = app ? [['brushed', { rough: .4, metal: 1, aniso: .7 }], ['lined', { rough: .2, metal: 1, aniso: .7 }], ['cloth', { rough: .9, sheen: .4 }], ['metal', { rough: .4, metal: 1 }], ['thin', { rough: .8, translucency: .5 }], ['coat', { rough: .6, spec: .5, coat: 1, coatRough: .1 }]] : [['rough', { rough: 1, spec: 0 }], ['satin', { rough: .5, spec: .5 }], ['gloss', { rough: .1, spec: .5 }], ['metal', { rough: .4, metal: 1 }], ['mirror', { rough: .05, metal: 1 }], ['coat', { rough: .6, spec: .5, coat: 1, coatRough: .1 }]], S = shape(); balls.forEach(([n], i) => S.ball(n, [(i % 3 - 1) * 2.2, i < 3 ? 1.1 : -1.1, 0], 1));
    return { ...pack({ materials: Object.fromEntries(balls.map(([n, d]) => [n, { color: '#ffffff', macro: 0, ...d }])), meshes: [{ shape: S }], app, sky: sky(() => [1, 1, 1]) }), view: camera([0, 0, 12], [0, 0, 0], 30, w, h), probes: balls.map(([n], i) => [n, (i % 3 - 1) * 2.2, i < 3 ? 1.1 : -1.1]) };
  },
  /** lamp, sun through a window, sky, metal, lacquer, cloth, textures, leaves, glass with and without pattern */
  room(w = 160, h = 120, { textured = true, frosted = 0, sun = true, wet = 0, app = false, gloss = .45 } = {}) {
    const S = shape(), W = 3, D = 2.5, H = 2.8; S.quad('floor', [-W, 0, D], [2 * W, 0, 0], [0, 0, -2 * D]).quad('white', [-W, H, -D], [2 * W, 0, 0], [0, 0, 2 * D]);
    S.quad('white', [W, 0, D], [-2 * W, 0, 0], [0, H, 0]).quad('red', [-W, 0, D], [0, 0, -2 * D], [0, H, 0]).quad('white', [W, 0, -D], [0, 0, 2 * D], [0, H, 0]);
    S.quad('white', [-W, 0, -D], [2 * W, 0, 0], [0, .8, 0]).quad('white', [-W, 2.4, -D], [2 * W, 0, 0], [0, .4, 0]).quad('white', [-W, .8, -D], [1.2, 0, 0], [0, 1.6, 0]).quad('white', [1.8, .8, -D], [1.2, 0, 0], [0, 1.6, 0]); // wall with a window
    S.quad('pane', [1.8, .8, -D - .05], [-3.6, 0, 0], [0, 1.6, 0], { pane: [3.6, 1.6, .37, 0] }); // seen from outside
    S.box('steel', [-1.75, .8, -D - .1], [-1.7, 2.4, -D + .02]).box('steel', [-.03, .8, -D - .1], [.03, 2.4, -D + .02]);
    S.quad('lamp', [-.6, H - .02, -.15], [1.2, 0, 0], [0, 0, .3], { office: 1 }).quad('spot', [1.9, H - .02, .9], [.12, 0, 0], [0, 0, .12], { office: 2 }).ball('bulb', [-2.3, 1.5, -1.6], .07, 12, 8, { office: 1 });
    S.ball('chrome', [-.9, .45, -.6], .45).ball('brass', [.35, .3, .5], .3, 32, 16).box('lacquer', [1.1, 0, -1.2], [1.9, .75, -.4]).ball('cloth', [1.5, .98, -.8], .23, 24, 12);
    S.quad('leaf', [-2.6, 0, -.4], [.9, 0, .2], [0, 1.1, 0], { uv: [1, 1] }).quad('leaf', [-2.4, .1, -.9], [.3, 0, .8], [0, 1.2, .1], { uv: [1, 1] });
    S.quad('inner', [2.3, 0, -.2], [0, 0, 1.9], [0, 2.2, 0], { pane: [1.9, 2.2, .7, frosted ? 4 : 3] });
    const g = shape().quad('ground', [-30, -.02, 30], [60, 0, 0], [0, 0, -60]).box('stone', [-9, 0, -14], [-4, 6, -10]), block = shape().box('white', [-.12, 0, -.12], [.12, .24, .12]).ball('chrome', [0, .32, 0], .08, 16, 8);
    const turned = (x, z, a, k) => [k * Math.cos(a), 0, -k * Math.sin(a), 0, k, 0, k * Math.sin(a), 0, k * Math.cos(a), x, 0, z, 0, 0], T = textured ? { set: 'tiles', tile: .8 } : {};
    return { ...pack({ wet, app, materials: { floor: { color: '#ffffff', rough: gloss, ...(gloss < .45 ? { roughTex: .15 } : {}), avg: [.4, .4, .37], flags: ['stochastic'], ...T, macro: .3 }, white: { color: '#e8e8e4', rough: .9 }, red: { color: '#b03020', rough: .8, ...(textured ? { set: 'tiles', tile: 1.1, avg: [.2, .05, .03] } : {}) }, steel: { color: '#a8a8a8', rough: .35, metal: 1 }, chrome: { color: '#d8d8dc', rough: .12, metal: 1 }, brass: { color: '#d0a040', rough: .3, metal: 1 }, lacquer: { color: '#203050', rough: .6, coat: 1, coatRough: .06 }, cloth: { color: '#804030', rough: .95, sheen: .6 }, leaf: { color: '#ffffff', atlas: 'leaf', rough: .6, alphaTest: .5, translucency: .4, flags: ['foliage'], avg: [.03, .2, .01] },
      lamp: { color: '#000000', emit: { color: '#fff0e0', knits: 5, channel: 'office' } }, spot: { color: '#101010', emit: { color: '#ffffff', knits: 60, channel: 'office', beam: 60 } }, bulb: { color: '#ffffff', emit: { color: '#ffc080', knits: 12, channel: 'office' } }, ground: { color: '#808078', rough: .9, flags: ['wet'] }, stone: { color: '#b0a890', rough: .8 }, pane: { color: '#808080' }, inner: { color: '#808080' } },
      glass: { pane: COATED, inner: frosted ? [...CLEAR, frosted] : CLEAR }, meshes: [{ shape: S }, { shape: g }, { shape: block, items: [...turned(-.1, 1.4, .4, 1), ...turned(.9, 1.2, 1.1, 1.3), ...turned(-1.9, 1.5, 2, .8)] }], dim: [1, .8, 1, 1], pictures: textured ? pictures() : [], noise: noise(), sky: sky(blue, sun ? { dir: [.35, .62, -.7], e: [90, 82, 70] } : null) }), view: camera([.4, 1.55, 2.35], [-.15, .95, -1], 72, w, h) };
  },
  /** façade that throws the sun onto the ground, panel glass, wet ground */
  yard(w = 160, h = 120, { wet = 0, app = false } = {}) {
    const S = shape().quad('ground', [-20, 0, 20], [40, 0, 0], [0, 0, -40]); for (let i = 0; i < 8; i++) for (let j = 0; j < 4; j++) S.quad(j === 1 ? 'panel' : 'pane', [-6 + i * 1.5, j * 1.5, -4], [1.5, 0, 0], [0, 1.5, 0], { pane: [1.5, 1.5, (i * 7 + j * 3) % 11 / 11, 0] });
    S.box('white', [-6, 0, -9], [6, 6, -4.2]).box('white', [2, 0, 0], [3, 1.6, 1]).ball('chrome', [-2, .6, 0], .6);
    return { ...pack({ wet, app, materials: { ground: { color: '#808078', rough: .9, flags: ['wet'] }, white: { color: '#d8d8d0', rough: .9 }, chrome: { color: '#d8d8dc', rough: .1, metal: 1 }, pane: { color: '#808080' }, panel: { color: '#808080' } }, glass: { pane: COATED, panel: PANEL }, meshes: [{ shape: S }], noise: noise(), sky: sky(blue, { dir: [.3, .5, .8], e: [90, 82, 70] }) }), view: camera([-7, 3.2, 11], [0, 1.5, -2], 45, w, h) };
  },
};
