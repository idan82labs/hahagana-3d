// Phones: the storeys between ground floor and roof as one sees them from outside while they are closed. Instead of its shell with the lamps such a storey shows a light model of itself: a rectangle for every wall, column, table
// and cupboard that can be seen through the panes, cards for chairs, plants and monitors, and on all of them what the Rust path tracer saw there in the furnished storey (engine/crates/rt-bake/src/rooms.rs). They stand where
// the real things stand, so the view into the rooms shifts correctly with the eye. About 5,700 corners a storey, half of them drawn at a time, instead of 17,000 for an empty shell with lamps.
// The real rooms are there as soon as a storey is opened, entered or chosen (building.js decides). Files: assets/rooms/ (pipeline/rooms/rooms.py); without them the closed storeys show their empty shells.
//   create(ctx) -> { ready, stands(plan), add(floor, plan, office), show(level id, on), look(camera), light() }
// Two pictures per storey: daylight (a sky of 1 kilonit all around and the sun it belongs to) and all lamps at full power, both as the root of their share of `top`. The first follows the sky and the sun in front of the windows
// that see a thing, the second the lamps of its office.
import * as THREE from 'three';
import { G } from '../render/globals.js';
import { COMMON, VERTEX } from '../render/glsl/common.glsl.js';
import { GRID } from '../render/glsl/house.glsl.js';
import { SKY, SUN_KEYS } from '../render/sky.js';
import { BEYOND } from '../render/exposure.js';
import { shown } from '../render/direct.js';
import { tight } from '../core/quality.js'; import { houseOf } from '../core/house.js';

const DIR = 'assets/rooms/', SIDES = 9, LOBES = [[1, 0], [0, 1], [-1, 0], [0, -1]] /* of uSkyLow, frame B */, SUN = 20 / 7 /* klx per hour of the light maps for a sky of 1 kilonit: rooms.rs */, SOIL = .25, SHADE = .6 /* share of the sun that gets past balconies and through the panes, against the light of the sky */;

const vs = (unit, at) => /* glsl */`${COMMON}${VERTEX}
in float aOffice, aSides, aBare; out vec3 vW; out vec2 vUv; out vec3 vLamp, vDay; out float vLook, vBare; // the last four are the same at all corners of a rectangle; bare: outside, no pane in front of it
uniform int uShift; uniform vec3 uSide[${SIDES}];
vec4 od(int k, int row) { return texelFetch(uMatTex, ivec2(k & 7, OFF_ROW + row * 4 + (k >> 3)), 0); }
vec3 lampOf(int id) { return id > 0 ? uLampA.x * od(10, id).a * od(12, id).rgb : vec3(uLampA.y); }
void main() {
  vec3 b = position * ${unit} - ${at}; vec4 w = modelMatrix * vec4(b.x, b.z, -b.y, 1.); vW = w.xyz; vUv = uv; gl_Position = clipPosition(vW);
  int id = int(aOffice + .5), m = int(aSides + .5); vLook = id == 255 ? 1. : 0.; vBare = aBare; vLamp = lampOf(id > 0 && id < 255 ? min(id + uShift, uOfficeCount - 1) : 0);
  vec3 s = vec3(0.); float n = 0.; for (int i = 0; i < ${SIDES}; i++) if ((m >> i & 1) == 1) { s += uSide[i]; n += 1.; } vDay = s / max(n, 1.);
}`;
const fs = (cut, top) => /* glsl */`${COMMON}${SKY}${BEYOND}
${GRID}
in vec3 vW; in vec2 vUv; in vec3 vLamp, vDay; in float vLook, vBare; layout(location = 0) out vec4 o;
uniform highp sampler2DArray uRoomDay, uRoomLamps; uniform highp sampler2D uPlanTex; uniform float uLayer, uCutAt; uniform int uStorey;
vec4 od(int k, int row) { return texelFetch(uMatTex, ivec2(k & 7, OFF_ROW + row * 4 + (k >> 3)), 0); }
int officeAt(vec2 p) { ivec2 g = ivec2(floor(p * uHouseGrid.z) + uHouseGrid.xy); return g.x >= 0 && g.x < 160 && g.y >= 0 && g.y < 88 ? int(texelFetch(uPlanTex, ivec2(g.x, g.y + 88 * uStorey), 0).r * 255. + .5) : 0; }
void main() {
  vec4 l = texture(uRoomLamps, vec3(vUv, uLayer)); float a = 1.;
  ${cut ? 'a = clamp((l.a - .5) / max(fwidth(l.a), 1e-4) + .5, 0., 1.); if (a < uCutAt) discard; if (uCutAt > .1) a = 1.;' : ''}
  vec3 d = texture(uRoomDay, vec3(vUv, uLayer)).rgb, lamp = vLamp; if (vLook > .5) { int id = min(officeAt(vec2(vW.x, -vW.z)), uOfficeCount - 1); lamp = id > 0 ? uLampA.x * od(10, id).a * od(12, id).rgb : vec3(uLampA.y); } // floor and ceiling: one picture for all offices
  vec3 c = d * d * (${top.day} * vDay) + l.rgb * l.rgb * lamp * (${top.lamps} * (1. + 12. * smoothstep(.95, 1., min3(l.rgb)))); // what shines is brighter than the scale of the picture ends
  if (distance(vW, uCamPos) > 20.) c = applyAerial(c, vW); if (vBare < .5 && (uPane.w > .5 || !here(vW))) c *= uPane.rgb; o = vec4(min(c, vec3(6e4)), a); // behind the panes, as in lite.glsl.js
}`;

export async function create(ctx) {
  const { assets, materials } = ctx, plans = new Map(), floors = new Map(), pics = Object.fromEntries(['walls_day', 'walls_lamps', 'things_day', 'things_lamps'].map(k => [k, { value: null }])) /* the same objects in all materials */, low = new THREE.Vector3(), soil = new THREE.Vector3(), defines = { OFF_ROW: materials.offRow }, [x0, y0, x1, y1] = houseOf(ctx).extent.box, sphere = new THREE.Sphere(new THREE.Vector3((x0 + x1) / 2, 1.5, -(y0 + y1) / 2), Math.hypot(x1 - x0, y1 - y0) / 2 + 2); let info = null, ready = false, failed = false;
  /** what a front takes in from a sky of 1 kilonit and the hours of the sun: what the pictures were made with */
  function norm(sides) {
    const suns = SUN_KEYS.map(t => ctx.sky.sunAt(t)).filter(s => s.elevation > 0); return sides.map(([, , nx, ny]) => { let s = 0, up = 0; for (const { dir: [x, y, z] } of suns) { s += Math.max(0, x * nx - z * ny); up += y; } return Math.PI / 2 + SUN * s * SHADE + SOIL / 2 * (Math.PI + SUN * up); });
  }
  const load = async () => {
    const [j, bin] = await Promise.all([assets.json(`${DIR}rooms.json`), assets.bin(`${DIR}rooms.bin`), picture('walls_lamps', '.lo'), picture('things_lamps', '.lo'), picture('walls_day'), picture('things_day')]); info = j; // all at once: the last in the queue would come after 400 other files
    for (const [plan, q] of Object.entries(j.levels)) {
      const data = new THREE.InterleavedBuffer(new Uint16Array(bin.slice(q.corners[0], q.corners[0] + q.corners[1] * 16)), 8), at = (n, o, norm = false) => new THREE.InterleavedBufferAttribute(data, n, o, norm), all = new Uint16Array(bin.slice(q.index[0], q.index[0] + q.index[1] * 2));
      const index = new THREE.BufferAttribute(new Uint16Array(all.length), 1).setUsage(THREE.DynamicDrawUsage), geometry = [0, 1].map(() => { const g = new THREE.BufferGeometry(); g.setAttribute('position', at(3, 0)); g.setAttribute('aOffice', at(1, 3)); g.setAttribute('uv', at(2, 4, true)); g.setAttribute('aSides', at(1, 6)); g.setAttribute('aBare', at(1, 7)); g.setIndex(index); g.boundingSphere = sphere; g.setDrawRange(0, 0); return g; });
      plans.set(plan, { ...q, all, idx: index, geometry, seen: -1, base: norm(q.sides), light: { value: Array.from({ length: SIDES }, () => new THREE.Vector3(1, 1, 1)) } });
    }
    ready = true; for (const f of floors.values()) build(f);
    if (!tight) Promise.all(['walls_lamps', 'things_lamps'].map(k => picture(k))).catch(e => ctx.report?.('rooms seen from outside: fine pictures', e)); // later, behind everything that the first picture needs; until then, and on weak phones for good, those of half the size
  };
  /** one layer per storey */
  async function picture(k, size = '') {
    const t = await assets.tex(`${DIR}${k}${size}.ktx2`, { repeat: false, aniso: k.startsWith('walls') ? 4 /* the ceiling is seen at a flat angle */ : 2, max: 4096 }); t.wrapS = t.wrapT = THREE.ClampToEdgeWrapping; t.minFilter = THREE.LinearMipmapLinearFilter; t.magFilter = THREE.LinearFilter; const was = pics[k].value; pics[k].value = t; was?.dispose();
  }
  const plan = id => plans.get(id);
  function build(f) {
    const p = plan(f.plan); if (!p || f.meshes) return; f.meshes = p.geometry.map((g, cut) => {
      const m = shown(new THREE.ShaderMaterial({ name: cut ? 'rooms:cut' : 'rooms', glslVersion: THREE.GLSL3, vertexShader: vs(info.unit, info.at.toFixed(1)), fragmentShader: fs(cut, info.top), defines, side: cut ? THREE.DoubleSide : THREE.FrontSide, alphaToCoverage: !!cut, userData: { edged: !!cut }, toneMapped: false,
        uniforms: { ...G, uSide: p.light, uShift: { value: f.shift }, uStorey: { value: f.level }, uLayer: { value: p.layer }, uPlanTex: { value: ctx.glass?.planTex || null }, uRoomDay: pics[cut ? 'things_day' : 'walls_day'], uRoomLamps: pics[cut ? 'things_lamps' : 'walls_lamps'] } })), o = new THREE.Mesh(g, m);
      o.name = `${f.id}/picture${cut ? ':cut' : ''}`; o.userData = { picture: true, unseen: true, shadowMaterial: null, depthMaterial: null }; o.matrixAutoUpdate = false; f.parent.add(o); return o; });
    ctx.pipeline?.collect?.();
  }
  /** the light in front of every side of the house now, against that of the pictures */
  function light() {
    const L = G.uSkyLow.value, z = G.uSkyZen.value, E = G.uSunE.value, d = G.uSunDir.value; soil.copy(L[0]).add(L[1]).add(L[2]).add(L[3]).multiplyScalar(.2).addScaledVector(z, .2).multiplyScalar(Math.PI).addScaledVector(E, Math.max(d.y, 0)).multiplyScalar(SOIL / 2);
    for (const p of plans.values()) p.sides.forEach(([, , nx, ny], i) => { let n = 0; low.set(0, 0, 0); LOBES.forEach(([x, y], k) => { const w = Math.max(0, nx * x + ny * y) ** 2; low.addScaledVector(L[k], w); n += w; }); p.light.value[i].copy(low).multiplyScalar(Math.PI / 2 / Math.max(n, 1e-6)).add(soil).addScaledVector(E, Math.max(0, d.x * nx - d.z * ny) * SHADE).divideScalar(p.base[i]); });
  }
  /** only what can be seen through the sides of the house that face the camera: the list of triangles changes when it comes around a corner */
  function choose(p, x, y) {
    let on = 0; p.sides.forEach(([px, py, nx, ny], i) => { if ((x - px) * nx + (y - py) * ny > -.5) on |= 1 << i; }); if (on === p.seen) return; p.seen = on; const to = p.idx.array; let n = 0, solid = 0;
    for (const [cut, mask, first, count] of p.groups) { if (!cut && mask & on) { to.set(p.all.subarray(first, first + count), n); n += count; } } solid = n; for (const [cut, mask, first, count] of p.groups) if (cut && mask & on) { to.set(p.all.subarray(first, first + count), n); n += count; }
    p.idx.clearUpdateRanges(); p.idx.addUpdateRange(0, n); p.idx.needsUpdate = true; p.geometry[0].setDrawRange(0, solid); p.geometry[1].setDrawRange(solid, n - solid);
  }
  const self = {
    get failed() { return failed; }, /** the light model of this plan can be shown */ stands: id => ready && plans.has(id),
    /** floor: { id, i, group } of building.js; id: its plan; shift: number of its first office minus that of the plan */ add(f, id, shift) { if (floors.has(f.id)) return; const q = { id: f.id, level: f.i, parent: f.group, plan: id, shift, meshes: null }; floors.set(f.id, q); if (ready) build(q); },
    show(id, on) { const f = floors.get(id); if (!f?.meshes) return; f.on = on; for (const m of f.meshes) m.userData.unseen = !on; },
    /** with the camera of the picture */ look(camera) { if (!ready) return; const p = camera.position; for (const f of floors.values()) if (f.on) choose(plan(f.plan), p.x, -p.z); },
    /** once per picture: the hour changes while the camera rests */ light() { if (ready) light(); },
    get stats() { return Object.fromEntries([...plans].map(([k, p]) => [k, [p.corners[1], p.geometry[0].drawRange.count / 3, p.geometry[1].drawRange.count / 3]])); },
  };
  self.ready = load().catch(e => { failed = true; if (e.status !== 404 && e.response?.status !== 404 /* a building without these pictures; the second form comes from the loader of three.js */) ctx.report?.('rooms seen from outside', e); });
  return self;
}
