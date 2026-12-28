// Builds a ctx like src/main.js, a clay model from the plan data, and runs src/nav. Everything a test needs is on window.T.
import * as THREE from 'three';
import { create } from '../index.js';
import { makeCtx, makeT } from './ctx.mjs';

const Q = new URLSearchParams(location.search), base = new URL('../../../', import.meta.url).href, get = async (p, f = null) => { try { const r = await fetch(base + p); return r.ok ? await r.json() : f; } catch { return f; } };
const canvas = document.getElementById('view'), renderer = new THREE.WebGLRenderer({ canvas, antialias: Q.get('aa') !== '0', preserveDrawingBuffer: true, logarithmicDepthBuffer: true }); renderer.setPixelRatio(1); renderer.outputColorSpace = THREE.SRGBColorSpace;
const { ctx, store, events, log, fx } = await makeCtx({ THREE, get, canvas, Q, renderer }), { scene, camera, frames } = ctx;

// --- clay model ---------------------------------------------------------------------------------------------------------------------------------
scene.background = new THREE.Color(0xcfe0ee); const sun = new THREE.DirectionalLight(0xfff4e2, 2.2); sun.position.copy(frames.b2three(-60, -80, 90)); scene.add(sun, new THREE.HemisphereLight(0xdfeaf5, 0xa09888, 1.7));
const M = (c, o = {}) => new THREE.MeshLambertMaterial({ color: c, side: THREE.DoubleSide, ...o }), mat = { slab: M(0xe9e6df), floor: M(0xd8cbb4), wall: M(0xf4f1ea), solid: M(0xc7c2b8), glass: M(0x8fb7d6, { transparent: true, opacity: .22, depthWrite: false }), edge: M(0x9db8c9, { transparent: true, opacity: .45, depthWrite: false }), furn: M(0xb08a5a), site: M(0x7f9b63), ground: M(0xb9b4aa), ceiling: M(0xfafafa), door: M(0x4a90a4), mullion: M(0xffffff) };
const extrude = (P, z0, h, m) => { const s = new THREE.Shape(P.map(p => new THREE.Vector2(p[0], p[1]))), g = new THREE.ExtrudeGeometry(s, { depth: h, bevelEnabled: false }); g.rotateX(-Math.PI / 2); g.translate(0, z0, 0); return new THREE.Mesh(g, m); }, disc = (c, r, n = 14) => Array.from({ length: n }, (_, i) => [c[0] + Math.cos(i / n * 2 * Math.PI) * r, c[1] + Math.sin(i / n * 2 * Math.PI) * r]);
const nav = ctx.nav = await create(ctx), world = nav.debug.world, groups = {}, doors = new Map();
if (Q.get('model') !== '0') {
  for (const d of world.defs) await world.level(d.id);
  for (const d of world.defs) {
    const L = world.lv[d.id], g = groups[d.id] = new THREE.Group(); scene.add(g); g.position.y = d.ffl; const roof = d.role === 'roof', top = roof ? 1.1 : d.h - .35, ceil = d.role === 'ground' ? d.h - .35 : world.ceil; g.add(extrude(L.edge, -.35, .34, mat.slab), extrude(L.outline, -.01, .01, mat.floor)); if (!roof) { const c = extrude(L.outline, ceil, .05, mat.ceiling); c.name = 'ceiling'; g.add(c); }
    for (const o of L.obs.items) { const h = o.kind === 'furn' || o.kind === 'site' ? Math.min(o.top, o.kind === 'site' ? (/lamp|tree/.test(o.id) ? 5 : 1) : 3) : o.kind === 'edge' ? 1.1 : o.kind === 'glass' ? top : ceil, m = extrude(o.P || disc(o.c, o.r), 0, h, mat[o.kind]); m.userData.kind = o.kind; if (o.kind === 'site') m.position.y = Math.min(0, world.ground(...(o.c || o.P[0]))); g.add(m); }
    const lift = new Set(); for (const q of L.doors) { const w = q.w / 2, a = [q.c[0] - q.u[0] * w, q.c[1] - q.u[1] * w], b = [q.c[0] + q.u[0] * w, q.c[1] + q.u[1] * w], n = [q.n[0] * .03, q.n[1] * .03], m = extrude([[a[0] - n[0], a[1] - n[1]], [b[0] - n[0], b[1] - n[1]], [b[0] + n[0], b[1] + n[1]], [a[0] + n[0], a[1] + n[1]]], 0, 2.1, mat.door); g.add(m); doors.set(d.id + q.id, m); lift.add(q.id); }
    if (!roof) for (const f of L.plan.facade || []) { const l = Math.hypot(f.b[0] - f.a[0], f.b[1] - f.a[1]), st = f.stations?.length ? f.stations : [0]; for (const s of st) { const x = f.a[0] + (f.b[0] - f.a[0]) * s / l, y = f.a[1] + (f.b[1] - f.a[1]) * s / l, b = new THREE.Mesh(new THREE.BoxGeometry(.06, d.h, .06), mat.mullion); b.position.set(x, d.h / 2, -y); g.add(b); } }
  }
  const N = 170, S = 340, [cx, cy] = ctx.house.extent.c, gg = new THREE.PlaneGeometry(S, S, N, N); gg.rotateX(-Math.PI / 2); const P = gg.attributes.position; for (let i = 0; i < P.count; i++) { const x = P.getX(i) + cx, y = -P.getZ(i) + cy; P.setX(i, x); P.setZ(i, -y); P.setY(i, world.ground(x, y) - (world.sd2(x, y) < 0 ? .3 : .01)); } gg.computeVertexNormals(); scene.add(new THREE.Mesh(gg, mat.ground)); const grid = new THREE.GridHelper(340, 68, 0x8d887d, 0xa39e93); grid.position.set(cx, -1.04, -cy); scene.add(grid);
}
const paint = () => { const c = store.get('cutaway'), e = store.get('explode') || 0; let above = false; world.defs.forEach((d, i) => { const g = groups[d.id]; if (!g) return; g.visible = !above; g.position.y = d.ffl + e * i * 5; for (const m of g.children) if (m.name === 'ceiling') m.visible = d.id !== c && e < .02; if (d.id === c) above = true; }); };
store.on('cutaway', paint); store.on('explode', paint); paint(); events.addEventListener('door', e => { const m = doors.get(e.detail.level + e.detail.id); if (m) m.visible = !e.detail.open; });
store.on('layouts', () => { for (const id in groups) { const g = groups[id], L = world.lv[id]; if (!g) continue; for (const m of [...g.children]) if (m.userData.kind === 'furn') g.remove(m); for (const o of L.obs.items) if (o.kind === 'furn') { const m = extrude(o.P || disc(o.c, o.r), 0, Math.min(o.top, 3), mat.furn); m.userData.kind = 'furn'; g.add(m); } } });
const cap = document.getElementById('cap'); events.addEventListener('tour', e => { const d = e.detail; cap.textContent = d.state === 'end' || d.state === 'stop' ? '' : `${d.title_he || ''} · ${d.caption_he || ''}`; });
const resize = () => { renderer.setSize(innerWidth, innerHeight, false); camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix(); nav.resize(innerWidth, innerHeight); }; addEventListener('resize', resize); resize();

// --- loop: real time by default; T.run(seconds) steps a fixed clock as fast as possible and records every frame ------------------------------------
const T = window.T = makeT({ ctx, nav, log, fx, THREE, manual: Q.get('manual') === '1', draw() { renderer.render(scene, camera); } });
let last = performance.now(); const tick = t => { requestAnimationFrame(tick); const dt = Math.min(.1, (t - last) / 1000); last = t; if (T.manual) return; T.frame(dt || 1 / 60); if (T.shoot) T.draw(); }; requestAnimationFrame(tick); ctx.emit('ready'); window.__READY = true;
