// Material system: one uber shader family driven by a material table (uMatTex), three texture arrays and per-office state.
// Interfaces, table layout and palette format: README.md ("Material system"). Light model: CONTRACT.md section 6.
import * as THREE from 'three';
import { G, LAYER, LAMP_CHANNEL } from './globals.js';
import { uberVertex, uberVertexDesk, uberMain, uberDepth, uberShadow, glassFallback } from './glsl/uber.glsl.js';
import { HAS } from './glsl/uber_vertex.glsl.js';
import { merging, splitLong, freeAfterUpload, floats } from './mat_geometry.js';
import { createTextureArrays } from './mat_textures.js';
import { createMaps, MW, MH } from './mat_maps.js';
import { createLight, inPoly } from './mat_light.js'; import { houseOf } from '../core/house.js';
import { createBake } from './mat_bake.js';
import { liteVertex, liteFragment } from './glsl/lite.glsl.js';
import { direct, lean, lite, tight, exactMath } from '../core/quality.js'; import { shown } from './direct.js';

/** slot column of the table: index in SLOTS, -1 none, -2 skin and hair (atlas material that is no leaf: flag `skin`), 8 + r: row r holds the eight colours of `variants` */
const FLAG = { stochastic: 1, triplanar: 2, two_sided: 4, foliage: 8, wet: 16, glass: 32, detail: 64, grain: 128, flat: 256, pores: 512, seams: 1024 }, TEXELS = 8;
/** sets without a real relief: their file holds one signal three times (`flat=True` in pipeline/textures/int, ETC1S has one colour per block), the shader makes occlusion and height from the gloss */
const FLAT = new Set('ceiling_slab concrete_polished door_wood leather marble_white microtex porcelain_corridor stone_beige stone_beige_slabs terrazzo tile_wc_floor tile_wc_wall travertine vinyl_light wood_ash wood_oak wood_oak_floor wood_slats wood_walnut wood_walnut_floor'.split(' '));
export const SLOTS = ['floor', 'accent', 'wood', 'fabric_a', 'fabric_b', 'metal', 'laminate', 'paint'], AS_AUTHORED = 255;
/** built-in palettes; data/palettes.json overrides or extends them. Value = material id, or {base, ...changed fields} */
const PALETTES = {
  oak: { floor: 'floor_office', accent: 'paint_accent', wood: 'wood_oak', fabric_a: 'fabric_a', fabric_b: 'fabric_b', metal: 'metal_white', laminate: 'laminate_white' },
  graphite: { floor: { base: 'floor_office', color: '#4b4d50' }, accent: { base: 'paint_accent', color: '#8a6a45' }, wood: 'wood_walnut', fabric_a: { base: 'fabric_a', color: '#34383d' }, fabric_b: { base: 'fabric_b', color: '#7d7a74' }, metal: 'metal_black', laminate: 'laminate_dark' },
  sand: { floor: { base: 'floor_office', color: '#b3a68f' }, accent: { base: 'paint_accent', color: '#b98a6a' }, wood: { base: 'wood_oak', color: '#d8b98c' }, fabric_a: { base: 'fabric_a', color: '#c9b79c' }, fabric_b: { base: 'fabric_b', color: '#a4674a' }, metal: { base: 'metal_white', color: '#d9d2c4' }, laminate: { base: 'laminate_white', color: '#ebe4d6' } },
  olive: { floor: { base: 'floor_office', color: '#77796a' }, accent: { base: 'paint_accent', color: '#4d5a3f' }, wood: 'wood_oak', fabric_a: { base: 'fabric_a', color: '#5d6a48' }, fabric_b: { base: 'fabric_b', color: '#c2a878' }, metal: 'metal_black', laminate: 'laminate_white' },
};
const BUILTIN = { car_paint: { color: '#e9eaea', rough: .32, coat: 1, coatRough: .03, slot: 'paint' }, __missing: { color: '#b8b4ac', rough: .7 } };
const optional = async (path, key) => { try { return (await import(path))[key]; } catch (e) { if (!/Failed to fetch|404|error loading/i.test(String(e))) console.warn(`materials: ${path} not usable:`, e.message); return null; } };
const STUB_SKY = /* glsl */`vec3 skyRadiance(vec3 d) { return uSkyZen; } vec3 envRadiance(vec3 d, float r) { return uSkyZen; } vec3 skyIrradiance(vec3 n) { return uSkyZen * 3.14; } vec3 applyAerial(vec3 c, vec3 w) { return c; }`;
const STUB_SHADOWS = /* glsl */`float sunShadow(vec3 w, vec3 n) { return 1.; }`;
const _v = new THREE.Vector3(), _box = new THREE.Box3(), _vp = new THREE.Matrix4(), _inv = new THREE.Matrix4(), _c = new THREE.Color(), lin = hex => { _c.set(hex || '#cccccc'); return [_c.r, _c.g, _c.b]; }; // three converts sRGB hex to the linear working space
const px1 = (r, g, b, a = 255) => { const t = new THREE.DataTexture(new Uint8Array([r, g, b, a]), 1, 1); t.needsUpdate = true; return t; };

/** sets that show equal tiles, slabs or boards: units along u, along v, mode (unitUv() in uber_wear.glsl.js); a material can overrule it with `units` (null = off) */
const UNITS = { porcelain_corridor: [2, 2], stone_beige_slabs: [1, 2], tile_wc_wall: [12, 4], tile_wc_floor: [2, 2], bld_zellige: [12, 12], ceiling_acoustic: [2, 2], paver_plaza: [2, 4, 1], deck_porcelain: [2, 4, 1], bld_brick_tile: [4, 12, 5], paver_brick: [8, 16, 4], wood_oak_floor: [10, 1, 2], wood_walnut_floor: [12, 1, 2], wood_slats_panel: [28, 1, 2], carpet_loop: [2, 2, 3] };
/** share of the contrast in the gloss map of a set that is used: the grain of a powder coat is finer than 1 mm and even from 1 m on; the dull pores of a varnished floor are drawn 2-4 mm wide, real ones have .3 mm */
const GLOSS = { metal_coated: .35, wood_oak_floor: .35, wood_walnut_floor: .3, wood_oak: .6, wood_walnut: .6, wood_ash: .6, door_wood: .6 };
/** contrast of the mineral grain (stone), the pores (wood) or the fibres (cloth) that the 1-3 mm texels of a set cannot hold (0..1), first match of id + set; a material can overrule it with `grit` */
const GRIT = [[/travertine/, .04], [/woodwool/, .15], [/carpet|rug_/, .3], [/fabric|canvas|felt/, .22], [/boucle/, .2], [/velvet/, .1], [/granite/, .5], [/curb|kerb/, .42], [/paver|brick|deck_porcelain/, .34], [/asphalt|gravel|soil/, .3], [/concrete_polished|terrazzo/, .1], [/marble/, .03], [/concrete|grc|ceiling_slab/, .24], [/porcelain|stone|slab|travertine|marble/, .15], [/plaster|gypsum|paint_roller|stucco/, .07], [/wood|oak|walnut|slat|veneer|teak|ash\b/, .45]];

export async function create(ctx) {
  const { renderer, assets, store } = ctx, house = houseOf(ctx), clad = house.facts.light?.seams || house.id === 'status' /* the walls whose joints the library knows stand there */, params = ctx.params, /** phones: pictures of the rooms for mirrors, tables of the plan */ [probes, plans] = direct ? await Promise.all([import('./probes.js'), import('./plans.js')]) : [];
  { const c = renderer.capabilities, gl = renderer.getContext?.(), all = gl?.getParameter?.(gl.MAX_COMBINED_TEXTURE_IMAGE_UNITS); if (c && all > c.maxTextures) c.maxTextures = all; } // the vertex stage has 16 texture units of its own (the instance tables). three.js holds the sum of both stages against the limit of one, which only makes it write a warning to the console, for each of these textures in every draw call
  const [SHADOWS, SKY, palFile] = await Promise.all([optional('./shadows.js', 'SHADOWS'), optional('./sky.js', 'SKY'), assets.jsonOpt('data/palettes.json')]), chunks = { SKY: SKY || STUB_SKY, SHADOWS: SHADOWS || STUB_SHADOWS };

  // ================================================================ material table
  const joints = Array.from({ length: 6 }, () => new THREE.Vector4(0, 0, 1e6, 1)), ids = [], defs = {}, index = {}, missing = new Set(), layerOf = new Map(); const cap = Math.max(512, Math.ceil((Object.keys(ctx.matDefs || {}).length + 160) / 256) * 256) /* rows: what the data holds plus room for define() at runtime */, nOff = Math.max(256, (ctx.offices?.length || 0) + 8), rows = cap + 4 * (nOff + 12) + (probes ? probes.PROBE_LINES : 0), data = new Float32Array(rows * TEXELS * 4);
  const tex = new THREE.DataTexture(data, TEXELS, rows, THREE.RGBAFormat, THREE.FloatType); G.uMatTex.value = tex; // lines `cap` and up: room data of offices and levels (mat_light.js)
  const NOEDGE = /carpet|fabric|felt|boucle|velvet|rug|leather|mesh|rope|canvas|curtain|leaf|bark|grass|lawn|soil|mulch|gravel|scrub|asphalt|glass|water|screen|ceiling|sign|label|hoarding/, EDGE = [[/concrete|curb|kerb|granite|paver|brick/, .003], [/plaster|paint_|gypsum|wood|oak|walnut|ash|laminate|door|slat|plank|stone|marble|travertine|terrazzo/, .0018]];
  const PORES = /wood(?!wool)|oak|walnut|slat(?!e)|veneer/ /* pores drawn out along v: only real wood has them */, GRAIN = /wood(?!wool)|oak|walnut|slat(?!e)|veneer|brushed|corrugated/, EVEN = /corrugated|metal_coated|microtex|woodwool|porcelain/ /* sets that a finer copy of themselves would spoil */, ANISO = /brushed|elevator_steel|handrail|steel_clad/, WET = /asphalt|paver|road_paint|curb|granite_steps|deck_porcelain|roof_(membrane|bitumen|sheet)|soil|gravel/, SMOOTH = /laminate|plastic|glass|chrome|mirror|paint_|panel|alu_|metal_|ceramic|screen|sign|led|lamp|car_|leather/;
  function write(i) {
    const id = ids[i], d = defs[id]; if (d.colours) { data.fill(0, i * TEXELS * 4, (i + 1) * TEXELS * 4); d.colours.slice(0, 8).forEach((c, k) => data.set([...lin(c), 1], (i * TEXELS + k) * 4)); return; }
    const o = i * TEXELS * 4, l = d.set ? layerOf.get(d.set) ?? -1 : -1, c = d.set && l < 0 ? d.avg || lin(d.color).map(v => v * .4) : lin(d.color), e = d.emit, ec = e ? lin(e.color) : [0, 0, 0], key = `${id} ${d.set || ''}`, u = d.units === undefined ? UNITS[d.set] : d.units; let f = 0; for (const k of d.flags || []) f |= FLAG[k] || 0;
    const grain = d.grain ?? GRAIN.test(key), met = d.metal ?? 0, macro = d.macro ?? (e ? 0 : f & FLAG.stochastic ? .55 : SMOOTH.test(id) ? .05 : (d.rough ?? .7) > .7 ? .35 : grain ? .22 : .16); if (grain) f |= FLAG.grain; if (grain && PORES.test(key)) f |= FLAG.pores; if (FLAT.has(d.set)) f |= FLAG.flat; if (WET.test(key)) f |= FLAG.wet; if (d.seams && clad) { f |= FLAG.seams; seams(clad === true ? d.seams : clad); } if (d.detail ?? (d.set && !SMOOTH.test(id) && !EVEN.test(d.set) && met < .5)) f |= FLAG.detail;
    data.set([...c, d.rough ?? .7, met, d.coat ?? 0, d.coatRough ?? .05, d.sheen ?? 0, ...ec.map(v => v * (e?.knits ?? 0)), e ? LAMP_CHANNEL[e.channel] ?? 1 : -1,
      l, 1 / (d.tile || 1), d.normal ?? 1, (d.roughTex ?? 1) * (GLOSS[d.set] ?? 1), d.spec ?? .5, f, d.variants ? 8 + coloursOf(id, d) : d.flags?.includes('skin') ? -2 : SLOTS.indexOf(d.slot), d.translucency ?? (f & FLAG.foliage ? .5 : f & FLAG.two_sided && /^(canvas|fabric)/.test(d.set || '') ? .3 : 0) /* cloth: about a fifth of the light comes through white canvas */,
      ...(d.avg || c), d.alphaTest ?? 0, macro, d.macroRough ?? macro, e?.rim && !d.set ? -e.rim /* a dish lit by the ring at its rim: length of its section from the axis to the ring in metres, v of its texture coordinate */ : e?.beam && !d.set ? Math.log(.5) / Math.log(Math.cos(Math.min(e.beam, 175) * Math.PI / 360)) /* lamps have no relief: exponent of the beam, `emit.beam` = full angle at half intensity in degrees, 0 = opal */ : d.parallax ?? ((d.relief ?? 0) >= .004 ? d.relief : 0), d.aniso ?? (met > .5 && ANISO.test(key) ? .7 : 0), d.puddle ?? (/asphalt|road_paint|soil|gravel/.test(key) ? 1 : .3), (u ? u[0] + 64 * u[1] + 4096 * (u[2] || 0) : 0) + 32768 * Math.round(255 * (e || !d.set || met > .5 ? 0 : d.grit ?? GRIT.find(q => q[0].test(key))?.[1] ?? 0)), d.wear ?? (e || f & (FLAG.foliage | FLAG.glass) || /ceiling|gypsum/.test(id) ? 0 : 1), d.edge ?? (e || f & (FLAG.foliage | FLAG.glass) || NOEDGE.test(id) ? 0 : EDGE.find(q => q[0].test(id))?.[1] ?? .001)], o);
  }
  /** joint lines of clad walls for the shader: `seams` = up to two walls [ax, ay, bx, by (outer face, left to right seen from outside), first joint, pitch, two heights in every storey, height on the roof, step on the ground floor] in metres */
  function seams(list) { list.slice(0, 2).forEach(([ax, ay, bx, by, first, pitch, h1, h2, top, step], k) => { const l = Math.hypot(bx - ax, by - ay), tx = (bx - ax) / l, ty = (by - ay) / l; joints[k * 3].set(tx, -ty, -(ax * tx + ay * ty) - first, pitch); joints[k * 3 + 1].set(h1, h2, top, step); joints[k * 3 + 2].set(ty, tx, ay * tx - ax * ty, 0); }); }
  /** row with the colours that the instances of a material choose from (`variants`: up to 8 colours, picked by variant & 7) */
  function coloursOf(id, d) { const key = id + '#variants', c = Array.from({ length: 8 }, (_, k) => d.variants[k % d.variants.length]); if (key in index) { defs[key].colours = c; write(index[key]); return index[key]; } return define(key, { color: c[0], rough: .8, colours: c }); }
  /** add or change a material at runtime; returns its row */
  function define(id, def) {
    let i = index[id]; if (i === undefined) { if (ids.length >= cap) { if (!missing.has('table full')) console.warn('materials: table full at', id); missing.add('table full'); return 0; } i = index[id] = ids.length; ids.push(id); } defs[id] = def; write(i); remap?.(i); tex.needsUpdate = true; if (def.set) textures?.request(def.set); return i;
  }
  const matIndex = (name, src) => {
    if (name in index) return index[name]; if (BUILTIN[name]) return define(name, BUILTIN[name]);
    missing.add(name); const c = src?.color ? '#' + src.color.getHexString() : ''; return define(name, { color: !c || c === '#ffffff' ? BUILTIN.__missing.color : c, rough: .7 });
  };
  let textures = null, remap = null; for (const [k, d] of Object.entries(ctx.matDefs)) { index[k] = ids.length; ids.push(k); defs[k] = d; }
  const atlasSets = new Set(Object.values(ctx.matDefs).map(d => d.atlas).filter(Boolean)), places = [] /* static models: { mesh, parts: [[row, box], …] } */, wish = new Map(), usedPal = new Set(); let ranked = new Map(), rankedAt = -1e9;
  textures = createTextureArrays(ctx, new Set(Object.values(ctx.matDefs).map(d => d.set).filter(Boolean)), { rank, onLayer: (sets, layer) => { // the row as a whole when a set appears, later only its layer number
    const fresh = new Set(); for (const s of sets) { if (!(layerOf.get(s) >= 0)) fresh.add(s); layerOf.set(s, layer(s)); } const hit = new Set(sets); ids.forEach((id, i) => { const s = defs[id].set; if (!hit.has(s)) return; if (fresh.has(s) || layerOf.get(s) < 0) write(i); else data[(i * TEXELS + 3) * 4] = layerOf.get(s); }); tex.needsUpdate = true; } });
  ids.forEach((_, i) => write(i)); tex.needsUpdate = true;
  const useMaterial = (i, front) => { const s = defs[ids[i]].set; if (!s) return; if (front) wish.set(s, 3); textures.request(s, front); };
  /**
   * What does the picture lack most? Map set -> { need, seen }: need = pixels per texel of the 128 px version at the nearest place where the set is used (small = it looks soft), four times as much outside the view; seen = in view
   * and close enough to show the difference. mat_textures.js asks whenever it has room for another set
   */
  function rank() {
    const now = performance.now(), c = ctx.camera; if (now - rankedAt < 400 || !c) return ranked; rankedAt = now; ranked = new Map(); const e = c.matrixWorld.elements, px = 128 * (G.uPixelAngle?.value || .001), v = _vp.multiplyMatrices(c.projectionMatrix, _inv.copy(c.matrixWorld).invert()).elements;
    const put = (i, d, seen) => { const q = defs[ids[i]]; if (!q?.set) return; const a = Math.max(d, .5) / (q.tile || 1) * px, need = seen ? a : a * 4 + 1, r = ranked.get(q.set); if (!r) ranked.set(q.set, { need, seen: seen && a < 2 }); else { r.need = Math.min(r.need, need); r.seen ||= seen && a < 2; } };
    const each = (i, d, seen) => { put(i, d, seen); for (const p of usedPal) { const r = palData[(p * cap + i) * 4]; if (r >= 0) put(r, d * 1.5, seen); } };
    if (lean) for (let i = places.length - 1; i >= 0; i--) if (!places[i].mesh.parent) places.splice(i, 1); // of a storey that was left
    for (const { mesh, parts } of places) {
      let o = mesh, shown = true; for (; o.parent && shown; o = o.parent) shown = o.visible; if (!shown || (ctx.scene && o !== ctx.scene)) continue;
      for (const [i, b] of parts) { _box.copy(b).applyMatrix4(mesh.matrixWorld); const x = (_box.min.x + _box.max.x) / 2, y = (_box.min.y + _box.max.y) / 2, z = (_box.min.z + _box.max.z) / 2, X = _box.max.x - x, Y = _box.max.y - y, Z = _box.max.z - z; let seen = true;
        for (let k = 0; k < 4 && seen; k++) { const s = k & 1 ? -1 : 1, j = k >> 1, A = v[3] + s * v[j], B = v[7] + s * v[4 + j], C = v[11] + s * v[8 + j]; seen = A * x + B * y + C * z + v[15] + s * v[12 + j] + Math.abs(A) * X + Math.abs(B) * Y + Math.abs(C) * Z > 0; }
        each(i, Math.hypot(Math.max(Math.abs(e[12] - x) - X, 0), Math.max(Math.abs(e[13] - y) - Y, 0), Math.max(Math.abs(e[14] - z) - Z, 0)), seen); } }
    ctx.instancer?.nearest?.(each); if (textures.layer.has('smudge')) ranked.set('smudge', { need: .3, seen: false }); for (const [s, need] of wish) if (!ranked.has(s)) ranked.set(s, { need: need * 10, seen: false }); return ranked;
  }

  // ---------- palettes: material row -> replacement row, one table line per palette. `slot` entries apply to every material of that slot, `by_id` to single materials
  const palettes = { ...PALETTES }; for (const [k, v] of Object.entries(palFile || {})) if (v && typeof v === 'object' && !k.startsWith('_')) palettes[k] = { ...palettes[k], ...v };
  const palNames = Object.keys(palettes), palData = new Float32Array(cap * palNames.length * 4).fill(-1), palTex = new THREE.DataTexture(palData, cap, palNames.length, THREE.RGBAFormat, THREE.FloatType); G.uPaletteTex.value = palTex;
  const swaps = palNames.map(p => { const pal = palettes[p], res = { slot: {}, by_id: {} }, row = (v, s) => { if (typeof v === 'string') { if (v in index) return index[v]; missing.add(`${v} (palette ${p})`); return -1; } if (!(v?.base in index)) return -1;
      const { base, ...over } = v, d = defs[base], r = lin(over.color || d.color), q = lin(d.color); return define(`${base}@${p}`, { ...d, ...over, slot: s, avg: d.avg ? d.avg.map((a, k) => a * r[k] / Math.max(q[k], .02)) : undefined }); };
    for (const s of SLOTS) if (pal[s]) res.slot[s] = row(pal[s], s); for (const [id, v] of Object.entries(pal.by_id || {})) res.by_id[id] = row(v, null); return res; });
  remap = i => { const id = ids[i], sl = defs[id].slot; swaps.forEach((w, y) => { const m = w.by_id[id] ?? (sl && !id.includes('@') ? w.slot[sl] : undefined) ?? -1; palData[(y * cap + i) * 4] = m === i ? -1 : m; }); palTex.needsUpdate = true; };
  ids.forEach((_, i) => remap(i));
  /** may the cloth of this row have holes, its own or what a palette puts in its place? */
  const open = i => { const cut = r => r >= 0 && defs[ids[r]].alphaTest > 0; if (cut(i)) return true; for (let y = 0; y < palNames.length; y++) if (cut(palData[(y * cap + i) * 4])) return true; return false; }; plans?.place(house);

  // ================================================================ shared uniforms of the family
  const U = {
    uMacroTex: { value: null }, uMipBias: { value: 0 }, ...(direct ? { uEase: { value: 0 } } : null) /* the phone does not keep up: render/quick.js */, uGlassT: { value: new THREE.Vector4(.42, .47, .48, 1) }, uWear: { value: new THREE.Vector4(-1, 1, 1, 1) }, uSeam: { value: joints }, uLevelY: { value: new Float32Array(12) }, uWind: { value: new THREE.Vector4(.8, -.6, .05, 1.1) }, uMark: { value: new THREE.Vector4(.95, .68, .32, 1) },
    uOutTex: { value: null }, uOutXf: { value: new THREE.Vector4() }, uOutCol: { value: [new THREE.Vector3(1, .82, .6), new THREE.Vector3(1, .74, .45), new THREE.Vector3(.95, .97, 1)] },
    uFac: { value: Array.from({ length: 12 }, () => new THREE.Vector4()) }, uFacPar: { value: new THREE.Vector4(0, 1, 52, 48) },
    uOffData: { value: null }, uCeil: { value: null }, uCeilXf: { value: new THREE.Vector4() }, uCeilTexel: { value: 1 }, uCeilOn: { value: new Float32Array(12) }, uLevelOpen: { value: new Float32Array(12) }, uLevelLod: { value: new Float32Array(12).fill(1) },
    uVol: { value: [] }, uVolDir: { value: null }, /** phones: all of it in one */ uVolAll: { value: null }, uVolXf: { value: new THREE.Vector4() }, uVolH: { value: new THREE.Vector4(0, 0, 1, 1) }, uVolLevel: { value: new Float32Array(12).fill(-1) }, uVolZ: { value: Array.from({ length: 12 }, () => new THREE.Vector2(0, 1)) }, uVolOn: { value: 0 }, uDirXf: { value: new THREE.Vector4(0, 0, 1, 0) }, uDirTl: { value: new THREE.Vector4(1, 1, 1, 0) },
    ...(probes?.probeUniforms() || {}), ...(plans?.planUniforms() || {}),
  };
  const maps = createMaps(ctx, U);
  U.uLevelY.value.fill(1e6); /* storeys that are not there lie out of reach */ house.levels.forEach((l, i) => { if (i < 12) U.uLevelY.value[i] = l.ffl; });
  // ---------- office state texture: palette, lamp, flags, layout variant
  const off = new Uint8Array(nOff * 4); for (let i = 0; i < nOff; i++) { off[i * 4] = i ? 0 : AS_AUTHORED; off[i * 4 + 1] = 255; }
  const offTex = new THREE.DataTexture(off, nOff, 1, THREE.RGBAFormat); offTex.needsUpdate = true; G.uOfficeTex.value = offTex; G.uOfficeCount.value = nOff;
  if (!G.uAOTex.value) G.uAOTex.value = px1(255, 255, 255);
  const light = createLight(ctx, U, nOff, maps, data.subarray(cap * TEXELS * 4, (cap + 4 * (nOff + 12)) * TEXELS * 4)), plan = plans?.createPlans(U), /** phones: what mirrors show of a room */ seen = probes ? probes.createProbes(ctx, U, data.subarray((cap + 4 * (nOff + 12)) * TEXELS * 4), () => { tex.needsUpdate = true; }, i => !off[i * 4 + 3], plan) : null, [bake] = await Promise.all([createBake(ctx, U, maps), light.ready, maps.ready]); plan?.outlines(light.outlines);

  // ================================================================ materials
  const cache = new Map(), white = px1(255, 255, 255), flatN = px1(128, 128, 255), neutral = px1(255, 128, 255), atlases = new Map(), QN = { low: 0, medium: lean ? 1 : 2, high: 2, ultra: 2 } /* only low has other shaders: a change between the rest compiles nothing (core/climb.js) */, dbg = { albedo: 1, normal: 2, rough: 3, ao: 4, height: 5, light: lite ? 5 : 0, mirror: lite ? 6 : 0, kind: lite ? 7 : 0, plain: lite ? 8 : 0 }[params?.get('mat')];
  const mainText = lite ? liteFragment(chunks) : uberMain(chunks), /** phones: the short one for the moving view (quick.js) */ quickText = direct ? liteFragment(chunks, true) : null, mainVertex = lite ? liteVertex(chunks) : uberVertexDesk, otherVertex = lite ? uberVertex : uberVertexDesk, glassText = glassFallback(chunks), exact = exactMath(renderer.getContext());
  function atlas(name) { // foliage atlases: assets/plants/<atlas>_{albedo,normal,arh}.ktx2
    if (atlases.has(name)) return atlases.get(name); const a = { uAtlasAlb: { value: white }, uAtlasNrm: { value: flatN }, uAtlasArh: { value: neutral } }; atlases.set(name, a);
    if (atlasSets.has(name)) for (const [u, k, srgb] of [['uAtlasAlb', 'albedo', true], ['uAtlasNrm', 'normal', false], ['uAtlasArh', 'arh', false]]) assets.tex(`assets/plants/${name}_${k}.ktx2`, { srgb, repeat: false, aniso: 4, ...(tight ? { max: srgb ? 1024 : 512 } : {}) }).then(t => { a[u].value = t; ctx.pipeline?.history?.soften?.(); }).catch(e => console.warn(`foliage atlas ${name}_${k}:`, e.message));
    return a;
  }
  /**
   * variant: { pass 'main'|'depth'|'shadow', instanced, multiDraw, wind, atlas (name | '' = foliage without atlas), interior, lightmap (level id or chunk name with baked maps), volume, twoSided, holes (its cloth may have some; like twoSided when missing), level (0-11, -1), office (index offset), uniforms }
   * Same variant -> same material instance; one program serves all levels.
   * Computers: as few programs as possible, because every one is compiled from the start again, and Windows needs up to ten seconds for a large one (FXC). What only switches a part of the text off stands in uObj.w (HAS): wind, holes, light maps and probes;
   * without light maps the program goes the same way as one that does not know them (uLm = 0). Both sides: the pipeline tells the graphics card, three.js does not hear of it (it would make another program)
   */
  const noMap = { lm: new THREE.Vector4(), tex: { value: null }, scale: { value: Array.from({ length: 8 }, () => new THREE.Vector4()) }, tint: { value: Array.from({ length: 4 }, () => new THREE.Vector3()) } }; // with WebGPU all surfaces share the text of the pixel stage (glsl/lite.glsl.js, ONE), also those without a baked map; computers draw what has none with the same program as the rest
  function uber(v = {}) {
    const pass = v.pass || 'main', main = pass === 'main', level = v.level ?? -1, office = v.office || 0, leaf = v.atlas !== undefined, own = v.lightmap ? bake.holder(v.lightmap) : null, lm = own || (!lite && main && !v.instanced && !leaf && bake.manifest?.lightmaps ? noMap : null), holes = !leaf && pass === 'depth' && (v.holes ?? !!v.twoSided), key = [pass, v.instanced ? 1 : 0, v.multiDraw ? 1 : 0, v.wind ? 1 : 0, v.atlas ?? '-', v.interior ? 1 : 0, v.lightmap || '', v.volume ? 1 : 0, v.twoSided ? 1 : 0, holes ? 1 : 0, level, office, v.key || ''].join('|'); if (cache.has(key)) return cache.get(key);
    const D = {}; if (v.instanced) D.INSTANCED = 1; if (v.multiDraw) D.MULTI_DRAW = 1; if (lite ? v.wind : v.wind || v.instanced) D.WIND = 1; if (leaf) D.FOLIAGE = 1; else if (holes || pass === 'depth' && v.instanced) D.CUTOUT = 1; /* others keep a program without `discard`: the graphics card tests the depth before it draws them */ if (pass !== 'shadow') { D.QUALITY = QN[ctx.quality.name] ?? 2; D.OFF_ROW = cap; } if (pass === 'depth') D.PREPASS = 1; if (main) { if (v.interior) D.INTERIOR = 1; if (lm) D.LIGHTMAP = 1; if (lite ? v.volume : bake.manifest?.volume) D.VOLUME = 1; if (exact) D.EXACT = 1; if (dbg) D.DEBUG_VIEW = dbg; }
    const short = lite && main; if (short) { D.QUALITY = 0; if (ctx.wg) D.MIRROR = 1; delete D.EXACT; if (v.twoSided && !leaf) D.CUTOUT = 1; if (ctx.wg) D.ONE = 1; } // phones: glsl/lite.glsl.js, without a pass before it
    const m = new THREE.ShaderMaterial({ name: `${short ? 'lite' : 'uber'}:${pass}${v.instanced ? ':inst' : ''}${leaf ? ':leaf' : short && v.twoSided ? ':cut' : ''}${(lite ? v.interior : D.INTERIOR) ? ':in' : ''}${(lite ? v.lightmap : lm) ? ':lm' : ''}`, glslVersion: THREE.GLSL3, defines: D, vertexShader: main ? mainVertex : otherVertex, fragmentShader: main ? mainText : pass === 'depth' ? uberDepth : uberShadow, side: lite && v.twoSided || leaf || pass === 'shadow' ? THREE.DoubleSide : THREE.FrontSide, toneMapped: false,
      uniforms: { ...G, ...U, uObj: { value: new THREE.Vector4(office, level, v.far ? 1 : 0, lite ? 0 : (own ? HAS.map : 0) + (v.volume ? HAS.probes : 0) + (holes ? HAS.holes : 0) + (v.wind ? HAS.sways : 0)) }, /* z 1: drawn without the prepass */ ...(lm || D.ONE ? { uLm: { value: (lm || noMap).lm }, uLmTex: (lm || noMap).tex, uLmScale: (lm || noMap).scale, uLmTint: (lm || noMap).tint } : {}), ...(leaf ? atlas(v.atlas) : {}), ...v.uniforms } });
    if (v.multiDraw) m.extensions = { clipCullDistance: false, multiDraw: true }; if (pass === 'shadow') m.colorWrite = false; if (v.twoSided && m.side === THREE.FrontSide) m.twoSided = true; /* pipeline.js, bothSides() */ m.userData.variant = v; if (direct && (D.CUTOUT || leaf) && short) m.alphaToCoverage = true; /* four samples per pixel: edges of leaves and holes in cloth are as smooth as those of walls */ if (short) shown(m);
    if (direct && short) { const q = m.userData.quick = new THREE.ShaderMaterial({ name: `quick:${m.name.slice(5)}`, glslVersion: THREE.GLSL3, defines: D, vertexShader: mainVertex, fragmentShader: quickText, side: m.side, toneMapped: false }); q.uniforms = m.uniforms; if (m.extensions) q.extensions = m.extensions; if (m.twoSided) q.twoSided = true; q.userData.kind = `${q.name}|${m.side}|${Object.entries(D)}`; shown(q); } // the same values, as one object
    cache.set(key, m); return m;
  }
  store?.on?.('quality', () => { const q = QN[ctx.quality.name] ?? 2; for (const m of cache.values()) if ('QUALITY' in m.defines && !m.name.startsWith('lite') && m.defines.QUALITY !== q) { m.defines.QUALITY = q; m.needsUpdate = true; } });

  // ---------- glass: glass.js when present ({ material({level, office, instanced, uniforms}) -> Material }), otherwise a simple see-through reflector
  let glass = null; const glassCreate = await optional('./glass.js', 'create'); if (glassCreate) try { glass = await glassCreate(ctx, { U, chunks, matIndex, uberVertex }); } catch (e) { ctx.report?.('glass', e); }
  function glassMaterial(v) {
    if (glass?.material) return glass.material(v); const key = `glass|${v.instanced ? 1 : 0}|${v.multiDraw ? 1 : 0}|${v.level ?? -1}|${v.office || 0}|${v.key || ''}`; if (cache.has(key)) return cache.get(key);
    const D = {}; if (v.instanced) D.INSTANCED = 1; if (v.multiDraw) D.MULTI_DRAW = 1; const m = new THREE.ShaderMaterial({ name: 'glass:fallback', glslVersion: THREE.GLSL3, defines: D, vertexShader: uberVertex, fragmentShader: glassText, side: THREE.DoubleSide, depthWrite: false, toneMapped: false, uniforms: { ...G, ...U, uObj: { value: new THREE.Vector4(v.office || 0, v.level ?? -1, 0, 0) }, ...v.uniforms } });
    if (v.multiDraw) m.extensions = { clipCullDistance: false, multiDraw: true }; cache.set(key, m); return m;
  }

  // ================================================================ prepare
  const levelIndex = l => (l === null || l === undefined ? -1 : typeof l === 'number' ? l : ctx.levels.levels.findIndex(x => x.id === l)), chunkLevel = name => house.byId[name.split('/')[0]]?.i ?? (/^L\d\d/.test(name) ? levelIndex(name.slice(0, 3)) : -1);
  const isGlass = name => /^glass_|^mirror$/.test(name) || !!defs[name]?.flags?.includes('glass'), isLeaf = d => !!d?.flags?.includes('foliage');
  /** set the "inside the enclosed floor" bit of every vertex (aOffice + 32768); faces are tested 12 cm in front of their surface, panes 40 cm: doors in the glass line look at the street */
  function markInside(g, level, front = .12, all = false) {
    if (all) { const I = g.attributes.aOffice.data.array; for (let i = 1; i < I.length; i += 2) I[i] |= 32768; return I.length / 2; } if (!house.closed(level)) return 0; const P = g.attributes.position.array, N = g.attributes.normal.array, I = g.attributes.aOffice.data.array, here = light.tests[level], below = light.tests[Math.max(0, level - 1)]; let n = 0;
    for (let i = 0, c = P.length / 3; i < c; i++) { const y = P[i * 3 + 1], ny = N[i * 4 + 1] / 32767, k = front / 32767, x = P[i * 3] + N[i * 4] * k, z = P[i * 3 + 2] + N[i * 4 + 2] * k; if ((y < .02 && ny < -.5 ? below : here)(x, -z)) { I[i * 2 + 1] |= 32768; n++; } }
    return n;
  }
  /** the office numbers in a file come from the offices.json of its build day; say so when they no longer fit, such rooms would get light and palette of another office */
  function checkNumbers(g, level, name) {
    const id = ctx.levels.levels[level]?.id, P = g.attributes.position.array, I = g.attributes.aOffice.data.array, seen = new Map(); if (!id || !ctx.offices?.length) return;
    for (let i = 0, c = P.length / 3; i < c; i += 3) { const o = I[i * 2 + 1] & 32767; if (!o) continue; let q = seen.get(o); if (!q) { const r = ctx.offices.find(f => f.index === o); seen.set(o, q = { n: 0, ok: 0, open: !!r && !(r.poly?.length > 2), poly: r?.level === id ? r.poly : null }); } if (q.n < 80) { q.n++; const x = P[i * 3], y = -P[i * 3 + 2]; if (q.poly && (inPoly(q.poly, x + .4, y + .4) || inPoly(q.poly, x - .4, y + .4) || inPoly(q.poly, x + .4, y - .4) || inPoly(q.poly, x - .4, y - .4))) q.ok++; } }
    const bad = [...seen].filter(([, q]) => q.n > 20 && !q.open && q.ok < q.n / 2).map(([o]) => o); if (bad.length) ctx.report?.(`offices ${id}`, `${name}: office numbers ${bad.join(' ')} do not fit data/offices.json, build the model again`);
  }
  /**
   * object3D: scene of a loaded GLB (contract section 4). Every node becomes at most one opaque, one foliage and one glass mesh, node transforms are baked into the vertices.
   * opts: { cast = true, level = from the chunk name ('L05/walls'), office = offset added to _OFFICE > 0, keep = false (keep CPU arrays), lightmap = asset.extras?.lightmap?.id of the GLB: baked light is only used when its maps were made for this atlas,
   *   refined = true: long edges of the rooms were cut already (the light of the probes is read per vertex), interior = true: all of it belongs to rooms, on a storey that is open air otherwise (stair houses on the roof) }
   * Returns { object, meshes, glass, proxies, byName: Map(node name -> Group), place({level, office}) -> same structure sharing the geometry }.
   */
  const prepare = (object3D, opts) => { const it = preparing(object3D, opts); let r; do r = it.next(); while (!r.done); return r.value; };
  /** the same in steps (iterator that returns it): for jobs that give way to the pictures */
  function* preparing(object3D, opts = {}) {
    if (object3D.userData.__prepared) return object3D.userData.__prepared;
    object3D.updateMatrixWorld(true); const inv = object3D.matrixWorld.clone().invert(), owners = new Map(), nodes = [];
    object3D.traverse(o => { if (!o.isMesh) return; const own = o.userData?.name || !o.parent || o === object3D ? o : o.parent; if (!owners.has(own)) owners.set(own, []); owners.get(own).push(o); });
    for (const [node, prims] of owners) {
      const name = node.userData?.name || node.name, proxy = node.userData?.rt === 'proxy', level = opts.level !== undefined ? levelIndex(opts.level) : chunkLevel(name), groups = new Map(), lamps = [];
      for (const p of prims) {
        const mn = p.material?.name || 'default', i = matIndex(mn, p.material), d = defs[mn], matrix = new THREE.Matrix4().multiplyMatrices(inv, p.matrixWorld), k = proxy ? 'proxy' : isGlass(mn) ? 'glass' : isLeaf(d) ? `leaf:${d.atlas || ''}` : 'solid';
        if (!groups.has(k)) groups.set(k, { parts: [], two: false, holes: false, where: new Map() }); const g = groups.get(k); g.parts.push({ geometry: p.geometry, matrix, material: i });
        if (!proxy && (d?.set || d?.slot)) { if (!p.geometry.boundingBox) p.geometry.computeBoundingBox(); const b = p.geometry.boundingBox.clone().applyMatrix4(matrix); g.where.get(i)?.union(b) || g.where.set(i, b); } g.two ||= !!d?.flags?.includes('two_sided'); g.holes ||= open(i); if (!proxy) useMaterial(i, true);
        if (d?.emit && level >= 0 && ['office', 'common', 'retail'].includes(d.emit.channel) && /light|ceiling/.test(name)) { const c = lin(d.emit.color).map(v => v * d.emit.knits), P = floats(p.geometry.attributes.position, 3).slice(); for (let q = 0; q < P.length; q += 3) { _v.fromArray(P, q).applyMatrix4(matrix).toArray(P, q); } lamps.push({ pos: P, index: p.geometry.index ? p.geometry.index.array.slice() : null, rgb: c }); }
      }
      const spec = { name, level, userData: { ...node.userData }, lamps, meshes: [] };
      for (const [k, g] of groups) { const geo = yield* merging(g.parts, { color: true, wind: k.startsWith('leaf') }); yield; if (!opts.refined && k === 'solid' && house.closed(level) && bake.manifest?.volume && (geo.attributes.uv1 || /partition|door/.test(name))) splitLong(geo, 2.203); /* refine() cuts at 2.2 */ if (k !== 'proxy') { markInside(geo, level, k === 'glass' ? .4 : .12, opts.interior); if (/floor|ceiling/.test(name)) checkNumbers(geo, level, name); if (!opts.keep && node.userData?.rt !== 'self') freeAfterUpload(geo, ['position']); } spec.meshes.push({ kind: k, geometry: geo, two: g.two, holes: g.two && g.holes, where: [...g.where] }); }
      nodes.push(spec); for (const p of prims) { p.geometry.dispose(); p.geometry.attributes = {}; p.geometry.index = null; }
    }
    object3D.clear(); const res = object3D.userData.__prepared = build(nodes, object3D, opts); ctx.pipeline?.collect?.(); return res;
  }
  function build(nodes, root, opts) {
    const res = { object: root, meshes: [], glass: [], proxies: [], byName: new Map() }, office = opts.office || 0;
    for (const n of nodes) {
      const level = opts.level !== undefined ? levelIndex(opts.level) : n.level, holder = new THREE.Group(); holder.name = n.name; holder.userData = { ...n.userData }; const interior = !!opts.interior || house.closed(level), lmId = level >= 0 ? ctx.levels.levels[level]?.id : n.name.split('/')[0];
      for (const s of n.meshes) {
        const m = new THREE.Mesh(s.geometry, null), leaf = s.kind.startsWith('leaf:') ? s.kind.slice(5) : undefined, v = { interior, level, office, twoSided: s.two, holes: s.holes, atlas: leaf, wind: leaf !== undefined, lightmap: s.geometry.attributes.uv1 && leaf === undefined && bake.holder(lmId) && bake.fits(lmId, opts.lightmap, n.name) ? lmId : '', volume: (interior || level >= 0 && !!s.geometry.attributes.uv1) && !!bake.manifest?.volume }; // roof terrace: pots, trims and other parts without a map take their lamps from the probes
        m.name = n.name + (s.kind === 'glass' ? '#glass' : leaf !== undefined ? '#leaf' : ''); m.userData = { ...n.userData, name: n.name, part: n.name.split('/')[1] || '', chunk: n.name.split('/')[0], level, office }; m.matrixAutoUpdate = false;
        if (s.kind === 'proxy') { m.material = proxyMat; m.layers.set(LAYER.PROXY); m.visible = false; res.proxies.push(m); }
        else if (s.kind === 'glass') { m.material = glassMaterial({ level, office, pane: !!s.geometry.attributes.aPane }); m.layers.set(LAYER.GLASS); m.renderOrder = 10; m.userData.shadowMaterial = null; m.userData.depthMaterial = null; res.glass.push(m); }
        else { m.material = uber(v); m.layers.set(LAYER.OPAQUE); m.userData.depthMaterial = lite ? null : uber({ ...v, interior: false, lightmap: '', pass: 'depth' }); m.userData.shadowMaterial = opts.cast === false ? null : uber({ pass: 'shadow', atlas: leaf, wind: v.wind, level, office }); res.meshes.push(m); }
        holder.add(m); if (s.where.length) places.push({ mesh: m, parts: s.where });
      }
      for (const l of n.lamps) light.addCeiling(level, l.pos, l.index, l.rgb); root.add(holder); res.byName.set(n.name, holder);
    }
    /** another copy for a floor that shares the plan (L06 -> L07 … L10): geometry is shared, office indices are shifted, lamps are registered */
    res.place = o => { const r = build(nodes, new THREE.Group(), { ...opts, ...o }); ctx.pipeline?.collect?.(); return r; };
    ctx.emit?.('chunk', { res, opts }); return res; // synchronous: CPU arrays of a new GLB are still complete here (placed copies share its geometries, which may have been freed by then)
  }
  const proxyMat = new THREE.MeshBasicMaterial({ visible: false });

  // ---------- compile the usual variants before the first GLB arrives: with KHR_parallel_shader_compile the driver does it in the background instead of freezing the page
  async function warmup() {
    const P = ctx.pipeline, md = !!renderer.extensions.get('WEBGL_multi_draw') && params?.get('md') !== '0', lm = bake.holder(house.levels[house.at.typical]?.id) ? house.levels[house.at.typical].id : '', out = bake.holder('ground') ? 'ground' : '', vol = !!bake.manifest?.volume, { typical: T } = house.at, top = house.roof; if (!direct && !P?.targets?.hdr) return Promise.resolve();
    const all = [], geo = new THREE.BufferGeometry(), one = new Int32Array([3]); for (const k of ['position', 'normal']) geo.setAttribute(k, new THREE.BufferAttribute(new Float32Array(9), 3)); /* three.js: a geometry without normals gets another program */ const mesh = (mat, multi) => { const m = new THREE.Mesh(geo, (P.pair?.short && mat.userData.quick) || mat /* phones begin with the short programs (quick.js); the full ones come when the view rests: asked for here they took the processor from the files that everybody waits for, and from the first movement */); if (multi) Object.assign(m, { isBatchedMesh: true, _colorsTexture: null, _matricesTexture: null, _indirectTexture: null, _multiDrawStarts: new Int32Array(1), _multiDrawCounts: one, _multiDrawCount: 1 }); all.push(m); }, add = v => mesh(uber(v), v.multiDraw);
    if (lite) {
      for (const v of [{ interior: true, level: T, lightmap: lm, volume: vol }, { interior: false, level: -1, lightmap: out }]) for (const twoSided of [false, true]) { const w = { office: 0, twoSided, atlas: undefined, wind: false, ...v }; add(w); if (w.lightmap && !twoSided) add({ ...w, lightmap: '' }); if (!twoSided) add({ pass: 'shadow', atlas: undefined, wind: false, level: w.level, office: 0 }); }
      if (vol && top && bake.holder(top.id)) add({ interior: false, level: top.i, office: 0, lightmap: top.id, volume: true, twoSided: false, atlas: undefined, wind: false });
      for (const [wind, leaf, two] of [[false, undefined, false], [false, undefined, true], [true, undefined, false], [true, '', false]]) for (const pass of ['main', 'shadow']) add({ pass, instanced: true, multiDraw: md, wind, atlas: leaf, interior: pass === 'main', volume: pass === 'main' && vol, twoSided: two, key: 'warm' });
    } else { // computers: every program that the first pictures draw the house with, and no other. The browser works through them in this order: the prepass first (pipeline.js, prime), then the longest, so that no core is left with one of them at the end
      const ids = new THREE.DataTexture(new Uint32Array(1), 1, 1, THREE.RedIntegerFormat, THREE.UnsignedIntType), room = { level: T, office: 0 }, inst = { instanced: true, multiDraw: md, key: 'warm', uniforms: { uInstTex: { value: null }, uDrawTex: { value: null }, uListTex: { value: ids }, uDrawBase: { value: 0 } } }, leaf = { ...inst, wind: true, atlas: '' }; ids.needsUpdate = true;
      for (const v of [inst, { ...room, twoSided: true, holes: true }, room, leaf]) add({ ...v, pass: 'depth' });
      for (const v of [{ ...room, lightmap: lm }, inst, leaf]) add({ ...v, interior: true, volume: vol }); add({ interior: false, level: -1, office: 0, lightmap: out });
      for (const v of [room, inst, leaf]) add({ ...v, pass: 'shadow' });
    }
    for (const v of [{ level: T, office: 0, pane: true }, { instanced: true, multiDraw: md, key: 'warm' }]) { const g = glassMaterial(v); for (const m of g.userData.glass ? Object.values(g.userData.glass) : [g]) mesh(m, v.multiDraw); }
    return P.gate ? P.gate.prepare(all) /* phones: a few at a time */ : P.ahead?.(all, { first: true, two: m => m.material.name.startsWith('uber:depth') });
  }

  // ================================================================ state
  const paletteIndex = p => (typeof p === 'string' ? (palNames.indexOf(p) < 0 ? AS_AUTHORED : palNames.indexOf(p)) : p);
  function usePalette(i) { if (usedPal.has(i) || i >= palNames.length) return; usedPal.add(i); for (const m of [...Object.values(swaps[i].slot), ...Object.values(swaps[i].by_id)]) if (m >= 0) useMaterial(m, false); }
  /** palette: name or index (AS_AUTHORED = 255), lamp 0..1, flags 1 highlight | 2 hidden | 4 selected, layout 0 plan | 1 other */
  function setOffice(i, { palette, lamp, flags, layout } = {}) {
    if (!(i >= 0 && i < nOff)) return; const o = i * 4; if (palette !== undefined) { off[o] = paletteIndex(palette); usePalette(off[o]); } if (lamp !== undefined) { off[o + 1] = Math.round(255 * Math.min(1, Math.max(0, lamp))); light.dim(i, off[o + 1] / 255); } if (flags !== undefined) off[o + 2] = flags; if (layout !== undefined) { const was = off[o + 3]; off[o + 3] = layout; if (was !== layout) seen?.again(); } offTex.needsUpdate = true; ctx.pipeline?.history?.soften?.();
  }
  function setLampChannels(v) { for (const [k, x] of Object.entries(v)) { const c = LAMP_CHANNEL[k]; if (c !== undefined) (c < 4 ? G.uLampA : G.uLampB).value.setComponent(c % 4, x); } }
  if (ctx.offices?.length) usePalette(0);
  let offSeen = -1; textures.request('smudge');
  function update() {
    textures.step(); U.uWear.value.x = textures.at('smudge'); light.update(); if (U.uOffData.value.version !== offSeen) { offSeen = U.uOffData.value.version; tex.needsUpdate = true; } maps.update(); bake.update(); if (bake.manifest) { const p = ctx.camera.position; let here = -1; for (let l = 0; l < house.levels.length; l++) { const y = U.uLevelY.value[l]; if (p.y > y - .2 && p.y < y + house.levels[l].h && light.inside(l, p.x, -p.z)) here = l; } if (here < 0) { let n = 0; for (let l = 0; l <= house.at.last; l++) if (U.uLevelOpen.value[l] > .5) { here = l; n++; } if (n > 1) here = -1; } /* seen from above with the ceiling taken off */ const guest = ctx.building?.guest; if (lean && guest !== undefined) here = guest ? levelIndex(guest) : -1; /* phones: the one storey that is furnished */ if (here >= 0) bake.setHigh(here); seen?.see(here); }
    const rest = Math.min(1, Math.max(0, ((ctx.pipeline?.stats?.still || 0) - 6) / 20)); U.uMipBias.value = Math.log2(Math.max(.4, ctx.renderScale || 1)) - (ctx.quality.taa === false ? 0 : .5 + .5 * rest); // the resolve averages many shifted pictures while the view rests: they may be sharper than one picture alone could be
    U.uMark.value.w = .5 + .5 * Math.sin(G.uTime.value * 2.2);
  }
  let begin = null; const asked = new Promise(ok => { begin = ok; }), warm = params?.get('warm'), ready = Promise.all([textures.first, warm === '1' || (!ctx.deterministic && warm !== '0' && !ctx.wg /* there src/wg/layer.js knows what the first view needs, and in which order */) ? asked.then(warmup).catch(e => ctx.report?.('materials.warmup', e)) : null]).then(() => {});
  return {
    /** row of the material table from which the data of the offices begin */ offRow: cap,
    /** resolves when the usual shader variants are compiled and every texture set is there with 128 px: wait for it behind the loading screen */ ready, /** starts compiling them in the background. main.js calls it as soon as the sky has drawn its maps: programs that are needed at once would have to wait behind all of these, and the page with them */ warm: begin, prepare, preparing, uber, glassMaterial, setOffice, setLampChannels, setLevelY(i, y) { U.uLevelY.value[levelIndex(i)] = y; },
    /** daylight from above for a floor whose ceiling is taken off: 0 closed .. 1 open */ setLevelOpen(i, k) { const l = levelIndex(i); if (l >= 0) U.uLevelOpen.value[l] = k; },
    /** light in a room, for whoever has no picture to measure (exposure.js), see at() in mat_bake.js */ lightAt: (i, x, y) => bake.at(i, x, y),
    /** layout of the offices that the baked light of a level belongs to, 'plan' or 'open': setOffice(i, { layout: 0 }) means this one, 1 the other */ bakedLayout: level => bake.layout(typeof level === 'number' ? ctx.levels.levels[level]?.id : level), /** the rooms have the light of the hour: the first picture waits for it */ get lit() { return bake.lit !== false; }, update, define, matIndex, useMaterial, levelIndex, isGlass, isLeaf, light, bake, maps, seen, textures, missing, uniforms: U, palettes: palNames,
    /** cut long edges of a loaded primitive before you count its triangles: prepare() then leaves it as it is and keeps the order of the primitives. Nothing happens without a baked volume */
    refine: g => { if (bake.manifest?.volume) splitLong(g); return g; },
    table: { index, ids, defs, texture: tex }, addStreetLamps: light.addStreetLamps, get stats() { return { /** maps with more than 512 px, on phones (mat_textures.js) */ fine: textures.stats.fine || 0, materials: ids.length, missing: [...missing], textureBytes: textures.stats.bytes + maps.bytes, sets: textures.stats.sets, missingSets: textures.stats.missing, variants: cache.size }; },
  };
}
