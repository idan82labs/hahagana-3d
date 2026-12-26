// Tables of the clear atmosphere on the GPU: transmittance (once), multiple scattering (shipped), sky view + in-scatter layers + aerial volume (when the sun moves).
import * as THREE from 'three';
import { MS } from './ms-table.js';
import { MH, MM } from './model.js';
import { pass, draw, target2D, targetArray, target3D, toHalf } from './gpu.js';
import { TRANS_FS, SKYVIEW_FS, AERIAL_FS, NU, NV, AERIAL } from './atmosphere.glsl.js';

export function createAtmosphere(renderer, extra) {
  const px = new Uint16Array(MS.length); for (let i = 0; i < px.length; i++) px[i] = toHalf(MS[i]);
  const ms = new THREE.DataTexture(px, MM, MH + 1, THREE.RGBAFormat, THREE.HalfFloatType); ms.minFilter = ms.magFilter = THREE.LinearFilter; ms.needsUpdate = true;
  const trans = target2D(256, 64), view = targetArray(NU, NV, 5), aerial = target3D(AERIAL.nx, AERIAL.ny, AERIAL.nz);
  const U = { uTransLut: { value: trans.texture }, uMsLut: { value: ms }, uSunY: { value: 1 }, uScale: { value: 1 }, uLayer: { value: 0 }, uSlice: { value: 0 }, ...extra };
  const mt = pass('transmittance', TRANS_FS), mv = pass('view', SKYVIEW_FS, U), ma = pass('aerial', AERIAL_FS, U); draw(renderer, mt, trans); mt.dispose();
  return {
    uniforms: U, viewTexture: view.texture, aerialTexture: aerial.texture, passes: [mv, ma],
    /** elevation in degrees (apparent), scale = pre-exposure of the sky-view table; slices [from, to) of the aerial volume */
    update(el, scale, { layers = [0, 1, 2, 3, 4], from = 0, to = AERIAL.nz } = {}) {
      U.uSunY.value = Math.sin(el * Math.PI / 180); U.uScale.value = scale; for (const l of layers) { U.uLayer.value = l; draw(renderer, mv, view, l); }
      for (let i = from; i < to; i++) { U.uSlice.value = i; draw(renderer, ma, aerial, i); }
    },
    dispose() { for (const x of [trans, view, aerial, ms, mv, ma]) x.dispose(); },
  };
}
