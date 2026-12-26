// Baked light for ray hits: the four parts of the volume in render/mat_bake.js (daylight as c0 + c1·n for red, green, blue, and the lamps) stacked along z in one 3D texture, so that a hit
// needs one sampler. Nothing is baked yet = place() is -1 for every level = analytic light in trace.glsl.js.
import * as THREE from 'three';
import { rtUniforms as U } from './trace.glsl.js';

const { fromHalfFloat: num, toHalfFloat: half } = THREE.DataUtils;
/** The lamps: red, green, blue and how much more of their light goes up than sideways, as a share of the brightness. Blended between two probes, share times brightness swings: rings round every lamp on the ceiling. So here
 *  the share becomes an amount (brightness times share), which blends straight */
function amounts(from, to, o) { for (let i = 0; i < from.length; i += 4) { const r = from[i], g = from[i + 1], b = from[i + 2]; to[o + i] = r; to[o + i + 1] = g; to[o + i + 2] = b; to[o + i + 3] = half((.2126 * num(r) + .7152 * num(g) + .0722 * num(b)) * num(from[i + 3])); } }

export function createVolume(M) {
  let tex = null, seen = [], parts_ = 4; const V = M.uniforms, on = () => V.uVolOn.value > .5 && V.uVol.value.length === 4;
  /** phones have such a texture for their surfaces already, with a fifth part (uVolAll, mat_bake.js): it is taken as it is */
  function shared() {
    const all = V.uVolAll?.value, H = V.uVolH.value; if (!all || V.uVolOn.value < .5) return; if (tex !== all) { tex = all; parts_ = 5; const { width: w, height: h } = all.image, X = V.uVolXf.value; U.uRtVol.value = all; U.uRtVolXf.value.set(X.z, -X.w, .5 / w - X.x * X.z, .5 / h - X.y * X.w); U.uRtVolH.value.set(0, .2, (H.z - 1) / (5 * H.w), Math.min(.5, .4 / (X.z * w))); }
    U.uRtVolZ.value.forEach((z, l) => { const q = V.uVolZ?.value[l]; z.set(q?.x ?? H.x, (q?.y ?? H.y) / (5 * H.w)); });
  }
  return {
    /** z of the lowest layer of a level in uRtVol, -1 = not baked */
    place(level) { const l = tex ? V.uVolLevel.value[level] : -1, H = V.uVolH.value; return l >= 0 ? (l * H.z + .5) / (parts_ * H.w) : -1; },
    update() {
      if (!on()) return shared(); const parts = V.uVol.value, { width: w, height: h, depth: d } = parts[0].image, n = w * h * d * 4;
      if (!tex || tex.image.data.length !== 4 * n) {
        tex?.dispose(); tex = new THREE.Data3DTexture(new Uint16Array(4 * n), w, h, 4 * d); tex.type = THREE.HalfFloatType; tex.minFilter = tex.magFilter = THREE.LinearFilter; seen = []; U.uRtVol.value = tex; const X = V.uVolXf.value, H = V.uVolH.value;
        U.uRtVolXf.value.set(X.z, -X.w, .5 / w - X.x * X.z, .5 / h - X.y * X.w); U.uRtVolH.value.set(0, 0, (H.z - 1) / (4 * H.w), Math.min(.5, .4 / (X.z * w))); // z: highest layer, w: how far in front of a surface the light is read, 0.4 steps of the grid
      }
      const H = V.uVolH.value; U.uRtVolZ.value.forEach((z, l) => { const q = V.uVolZ?.value[l]; z.set(q?.x ?? H.x, (q?.y ?? H.y) / (4 * H.w)); }); // lowest probe and 1 / step of every storey
      parts.forEach((t, i) => { if (t.version === seen[i]) return; seen[i] = t.version; if (i < 3) tex.image.data.set(t.image.data, i * n); else amounts(t.image.data, tex.image.data, i * n); tex.needsUpdate = true; });
    },
  };
}
