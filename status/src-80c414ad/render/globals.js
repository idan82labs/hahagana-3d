// Uniforms shared by EVERY shader in the product (opaque, glass, foliage, far view, and the shading of ray-traced hits).
// Spread them into a ShaderMaterial: `uniforms: { ...G, uMine: {value: 0} }` – the objects are shared, so one write updates all.
// Vectors are three.js world (Y up). Radiance = kilonits, illuminance = kilolux (CONTRACT.md section 6).
import * as THREE from 'three';
const v3 = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z);
export const G = {
  uTime: { value: 0 }, uFrame: { value: 0 }, uDt: { value: 1 / 60 },
  uResolution: { value: new THREE.Vector2(1, 1) }, uJitter: { value: new THREE.Vector2() },
  uCamPos: { value: v3() }, uViewProj: { value: new THREE.Matrix4() }, uInvViewProj: { value: new THREE.Matrix4() }, uPrevViewProj: { value: new THREE.Matrix4() },
  uExposure: { value: 1 },
  // --- sun & sky (written by render/sky.js)
  uSunDir: { value: v3(0, 1, 0) },                 // towards the sun (moon at night)
  uSunE: { value: v3(100, 96, 90) },               // rgb illuminance on a plane facing the sun, after the atmosphere; 0 below the horizon
  uSkySH: { value: Array.from({ length: 9 }, () => v3()) }, // irradiance-ready SH of sky + far ground (no sun disc)
  uSkyLow: { value: Array.from({ length: 4 }, () => v3(4, 5, 7)) }, // mean radiance of the low sky lobes facing B +x, +y, -x, -y
  uSkyZen: { value: v3(3, 4.5, 8) },               // mean radiance of the zenith band
  uSunKeys: { value: new Float32Array(7) },        // w_j(t) of the baked sun-bounce keys (sum <= 1); multiply by uSunE
  uEnv: { value: null }, uEnvMips: { value: 6 },   // prefiltered GGX cubemap: sky, clouds, far landscape, simplified site
  uAerialTex: { value: null }, uAerialRange: { value: 12000 }, // aerial perspective, see render/sky.js
  // --- sun shadows (render/shadows.js)
  uShadowTex: { value: null }, uShadowMat: { value: Array.from({ length: 4 }, () => new THREE.Matrix4()) }, uShadowTexel: { value: new THREE.Vector4(1, 1, 1, 1) }, uShadowCount: { value: 0 },
  // --- screen-space ambient occlusion of the current frame (render/gtao.js); 1x1 white when off
  uAOTex: { value: null },
  // --- lamp channels 0..1: x office, y common, z facade, w sign / x street, y retail, z screen, w vehicle
  uLampA: { value: new THREE.Vector4(1, 1, 1, 1) }, uLampB: { value: new THREE.Vector4(1, 1, 1, 1) },
  // --- per-office state, 1 texel per office index: r palette, g lamp dimmer, b flags (1 highlight, 2 hidden, 4 selected), a layout variant (0 plan, 1 other)
  uOfficeTex: { value: null }, uOfficeCount: { value: 1 },
  // --- material table + texture arrays (render/materials.js)
  uMatTex: { value: null }, uPaletteTex: { value: null }, uAlbedoArr: { value: null }, uNormalArr: { value: null }, uArhArr: { value: null },
  // --- phones with WebGPU: mirror images that the live rays have traced for the frame before (glsl/mirror.glsl.js); x y size, z how much of them is taken
  uRays: { value: null }, uRaysAt: { value: new THREE.Vector4() },
  // --- phones: what has holes (trees, furniture behind the windows) is drawn from this share of a pixel on. Several samples per pixel show the share themselves; the quick picture has one, there it is half (render/quick.js)
  uCutAt: { value: .05 },
  // --- weather
  uWet: { value: 0 },
};
export const LAMP_CHANNEL = { office: 0, common: 1, facade: 2, sign: 3, street: 4, retail: 5, screen: 6, vehicle: 7 };
export const LAYER = { OPAQUE: 0, GLASS: 1, OVERLAY: 2, PROXY: 3 };
