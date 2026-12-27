// Tables of the clear atmosphere on the GPU: transmittance (once), multiple scattering (shipped), sky view + in-scatter layers + aerial volume (when the sun moves).
import * as THREE from 'three';
import { MS } from './ms-table.js';
import { MH, MM } from './model.js';
import { pass, draw, target2D, targetArray, target3D, toHalf } from './gpu.js';
import { TRANS_FS, SKYVIEW_FS, AERIAL_FS, NU, NV, AERIAL } from './atmosphere.glsl.js';

/** pair (phones): the sky view and the haze twice. What is made in pieces grows in the back one and is shown when it is complete */
export function createAtmosphere(renderer, extra, pair = false) {
  const px = new Uint16Array(MS.length); for (let i = 0; i < px.length; i++) px[i] = toHalf(MS[i]);
  const ms = new THREE.DataTexture(px, MM, MH + 1, THREE.RGBAFormat, THREE.HalfFloatType); ms.minFilter = ms.magFilter = THREE.LinearFilter; ms.needsUpdate = true;
  const trans = target2D(256, 64), sets = [0, 1].slice(0, pair ? 2 : 1), views = sets.map(() => targetArray(NU, NV, 5)), hazes = sets.map(() => target3D(AERIAL.nx, AERIAL.ny, AERIAL.nz)); let v = 0, h = 0;
  const U = { uTransLut: { value: trans.texture }, uMsLut: { value: ms }, uSunY: { value: 1 }, uScale: { value: 1 }, uLayer: { value: 0 }, uSlice: { value: 0 }, ...extra };
  const mt = pass('transmittance', TRANS_FS), mv = pass('view', SKYVIEW_FS, U), ma = pass('aerial', AERIAL_FS, U); draw(renderer, mt, trans); mt.dispose();
  return {
    uniforms: U, get viewTexture() { return views[v].texture; }, get aerialTexture() { return hazes[h].texture; }, /** the tables behind them (pair) */ get backView() { return views[1 - v].texture; }, showView() { v = 1 - v; }, showHaze() { h = 1 - h; }, passes: [mv, ma],
    /** elevation in degrees (apparent), scale = pre-exposure of the sky-view table; slices [from, to) of the aerial volume; back: into those that nobody sees yet */
    update(el, scale, { layers = [0, 1, 2, 3, 4], from = 0, to = AERIAL.nz, back = false } = {}) { const view = views[back ? 1 - v : v], aerial = hazes[back ? 1 - h : h];
      U.uSunY.value = Math.sin(el * Math.PI / 180); U.uScale.value = scale; for (const l of layers) { U.uLayer.value = l; draw(renderer, mv, view, l); }
      for (let i = from; i < to; i++) { U.uSlice.value = i; draw(renderer, ma, aerial, i); }
    },
    dispose() { for (const x of [trans, ...views, ...hazes, ms, mv, ma]) x.dispose(); },
  };
}
