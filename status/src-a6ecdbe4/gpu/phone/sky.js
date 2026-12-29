// Sky, clouds and skyline all around as the paths of a phone need them: the picture stays on the graphics card, below it a second, small one: the sky as a lamp. Layout and pass as skyBands() in src/rt/photo_images.js.
import * as THREE from 'three';
import { G } from '../../render/globals.js';
import { COMMON } from '../../render/glsl/common.glsl.js';
import { SKY, SKY_HD, SKY_LIGHT } from '../../render/sky.js';
import { FAR_PANO } from '../../world/far_pano.glsl.js';
import { pass, draw, guard } from '../../render/sky/gpu.js';

const SCALE = 1 / 32; let sky = null; // the pass stays: every other hour needs it again
const skyPass = () => sky ||= pass('photo', /* glsl */`${COMMON}${SKY}${SKY_HD}${SKY_LIGHT}${FAR_PANO} uniform vec4 uSize; /* size of the whole picture, scale, first row of this band */ uniform float uLamp; layout(location=0) out highp uvec4 o;
uint e5(vec3 c) { c = clamp(c, 0., 65408.); float m = max(max3(c), 1.6e-5), e = max(floor(log2(m)) + 16., 0.), d = exp2(e - 24.); if (floor(m / d + .5) >= 512.) { d *= 2.; e += 1.; } uvec3 q = uvec3(floor(c / d + .5)); return q.r | q.g << 9u | q.b << 18u | uint(e) << 27u; }
vec3 around(vec3 d) { vec4 e = farPano(d); return (uLamp > .5 ? skyLit(d, textureLod(uEnv, d, 0.)) : skyRadianceHD(d)) * (1. - e.a) + e.rgb; } // uLamp: what surfaces are lit by, without the graduated filter that only the eye looks through
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy); float t = 2. * (float(p.y) + uSize.w + .5) / uSize.y - 1., a = abs(t), el = (a < .5 ? a * 24. : 12. + (a - .5) * 156.) * sign(t) * PI / 180.;
  uint q[4]; for (int i = 0; i < 4; i++) { float az = (float(p.x * 4 + i) + .5) / uSize.x * TAU; vec3 d = vec3(cos(el) * cos(az), sin(el), cos(el) * sin(az)); q[i] = e5(around(d) * uSize.z); } o = uvec4(q[0], q[1], q[2], q[3]);
}`, { ...G, uSize: { value: new THREE.Vector4() }, uLamp: { value: 0 } });
/** in bands of so many rows, `pause` is awaited after each -> { w, h, lamp, scale, only: pixels of the lamp, fill(texture): into a GPUTexture rgb9e5ufloat of w x (h + lamp) } */
export async function skyOnCard({ renderer, wg }, { w = 2048, lamp = 64, rows = 64, pause = async () => {} } = {}) {
  const { device } = wg, U = GPUBufferUsage, h = w / 4, row = w * 4, m = skyPass(), u = m.uniforms, rt = new THREE.WebGLRenderTarget(w / 4, rows, { minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, format: THREE.RGBAIntegerFormat, type: THREE.UnsignedIntType, internalFormat: 'RGBA32UI', depthBuffer: false, generateMipmaps: false }), all = device.createBuffer({ label: 'sky', size: row * (h + lamp), usage: U.COPY_SRC | U.COPY_DST }), back = device.createBuffer({ label: 'sky as a lamp', size: row * lamp, usage: U.COPY_DST | U.MAP_READ });
  try {
    for (let y = 0; y < h + lamp; y += rows) { const l = y >= h, k = l ? Math.min(rows, h + lamp - y) : rows; u.uLamp.value = l ? 1 : 0; u.uSize.value.set(w, l ? lamp : h, 1 / SCALE, l ? y - h : y); m.uniformsNeedUpdate = true; guard(renderer, () => draw(renderer, m, rt)); const t = wg.texture(rt.texture); if (!t) throw new Error('the sky is not on the graphics card'); wg.encoder().copyTextureToBuffer({ texture: t }, { buffer: all, offset: y * row, bytesPerRow: row }, [w / 4, k]); if (l && y === h) wg.encoder().copyBufferToBuffer(all, h * row, back, 0, back.size); wg.submit(); await pause(); }
    await back.mapAsync(GPUMapMode.READ); const only = new Uint32Array(back.getMappedRange().slice(0)); back.unmap();
    return { w, h, lamp, scale: SCALE, only, fill(texture) { const e = device.createCommandEncoder(); e.copyBufferToTexture({ buffer: all, bytesPerRow: row }, { texture }, [w, h + lamp]); device.queue.submit([e.finish()]); all.destroy(); }, /** not wanted any more */ drop: () => all.destroy() };
  } catch (e) { all.destroy(); throw e; } finally { rt.dispose(); back.destroy(); }
}
