// Brute-force ambient occlusion with a CPU BVH: same radius fall-off as gtao.js. Returns a W*H Uint8Array (top row first).
import * as THREE from 'three';
import { MeshBVH } from '../../../../../vendor/three-mesh-bvh/index.module.js';
export async function referenceAO(scene, camera, W, H, R0, R1, spp = 128, budgetMs = 60000) {
  let n = 0; const ms = []; scene.updateMatrixWorld(); scene.traverse(m => { if (m.isMesh && m.userData.depthMaterial && m.name !== 'far' && m.name !== 'zfar') { ms.push(m); n += m.geometry.attributes.position.count; } });
  const P = new Float32Array(n * 3), v = new THREE.Vector3(); let o = 0; for (const m of ms) { const a = m.geometry.attributes.position; for (let i = 0; i < a.count; i++) { v.fromBufferAttribute(a, i).applyMatrix4(m.matrixWorld); P[o++] = v.x; P[o++] = v.y; P[o++] = v.z; } }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(P, 3)); const bvh = new MeshBVH(g), ray = new THREE.Ray(), rc = new THREE.Raycaster(), out = new Uint8Array(W * H).fill(255), t0 = performance.now();
  let seed = 1; const rnd = () => ((seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296), T = new THREE.Vector3(), B = new THREE.Vector3(), N = new THREE.Vector3(), Q = new THREE.Vector3(), f = new THREE.Vector3(); camera.getWorldDirection(f);
  for (let y = 0; y < H; y++) { for (let x = 0; x < W; x++) {
    rc.setFromCamera(new THREE.Vector2((x + .5) / W * 2 - 1, 1 - (y + .5) / H * 2), camera); const h = bvh.raycastFirst(rc.ray, THREE.DoubleSide); if (!h) continue; N.copy(h.face.normal); if (N.dot(rc.ray.direction) > 0) N.negate(); Q.copy(h.point).addScaledVector(N, 1e-4);
    const z = v.copy(h.point).sub(rc.ray.origin).dot(f), s = Math.min(1, Math.max(0, (z - 6) / 84)), R = R0 + (R1 - R0) * s * s * (3 - 2 * s); T.set(Math.abs(N.x) < .9 ? 1 : 0, Math.abs(N.x) < .9 ? 0 : 1, 0).cross(N).normalize(); B.copy(N).cross(T); let occ = 0; const S = Math.round(Math.sqrt(spp)), jx = rnd(), jy = rnd();
    for (let i = 0; i < S; i++) for (let j = 0; j < S; j++) { const u = (i + (rnd())) / S, p = 2 * Math.PI * (j + rnd()) / S, r = Math.sqrt(u); ray.origin.copy(Q); ray.direction.set(0, 0, 0).addScaledVector(T, r * Math.cos(p)).addScaledVector(B, r * Math.sin(p)).addScaledVector(N, Math.sqrt(1 - u)); const k = bvh.raycastFirst(ray, THREE.DoubleSide, 0, R); if (k) occ += Math.min(1, Math.max(0, (1 - k.distance / R) / .45)); }
    out[y * W + x] = Math.round(255 * (1 - occ / (S * S)));
  } if (y % 8 === 7) await new Promise(r => setTimeout(r)); if (performance.now() - t0 > budgetMs) break; }
  return out;
}
