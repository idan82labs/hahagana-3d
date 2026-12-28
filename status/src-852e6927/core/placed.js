// World matrices: only what has moved gets a new one.
// For three.js everything that takes its matrix from position, rotation and size has moved in every picture, the scene itself first of all, and what stands below something that has moved gets a new matrix, too: with 700 things that made 960 products of matrices per
// picture, all but a handful of them with the result of the one before. Here each thing is compared with where it stood last time.
/** scene: from now on its updateMatrixWorld goes this way. What changes `matrix` by hand has to set matrixWorldNeedsUpdate, as three.js asks for. An object with an updateMatrixWorld of its own is left to it, with everything below it; where that only does something first, this is its property `first`. → { seen, worked } things in the last walk */
export function placed(scene) {
  const own = Object.getPrototypeOf(Object.getPrototypeOf(scene)).updateMatrixWorld /* of Object3D */, stats = { seen: 0, worked: 0 };
  function walk(o, force) {
    const f = o.updateMatrixWorld; if (f !== own && o !== scene) { if (!f.first) return f.call(o, true); f.first(); } // cameras, skeletons: they have more to do, and do it as before. The house only looks from where it is seen, then the walk goes on through it
    stats.seen++; const p = o.position, q = o.quaternion, s = o.scale; let w = o.__stood; if (!w) { w = o.__stood = { x: NaN, y: 0, z: 0, a: 0, b: 0, c: 0, d: 0, u: 0, v: 0, w: 0, of: null }; force = true; }
    if (o.matrixAutoUpdate && (w.x !== p.x || w.y !== p.y || w.z !== p.z || w.a !== q._x || w.b !== q._y || w.c !== q._z || w.d !== q._w || w.u !== s.x || w.v !== s.y || w.w !== s.z)) {
      w.x = p.x; w.y = p.y; w.z = p.z; w.a = q._x; w.b = q._y; w.c = q._z; w.d = q._w; w.u = s.x; w.v = s.y; w.w = s.z; o.updateMatrix(); }
    if (w.of !== o.parent) { w.of = o.parent; force = true; }
    if (o.matrixWorldNeedsUpdate || force) { stats.worked++; if (o.matrixWorldAutoUpdate) { if (o.parent) o.matrixWorld.multiplyMatrices(o.parent.matrixWorld, o.matrix); else o.matrixWorld.copy(o.matrix); } o.matrixWorldNeedsUpdate = false; force = true; }
    const c = o.children; for (let i = 0, n = c.length; i < n; i++) walk(c[i], force);
  }
  scene.updateMatrixWorld = force => { stats.seen = stats.worked = 0; walk(scene, !!force); }; return stats;
}
