// The leaf atlases as small pictures, read back once when they have arrived (compressed textures have no pixels on the CPU): the worker takes the colour of every card of leaves from them, see dye() in worker.js.
import * as THREE from 'three';
import { stageOf } from './flags.js';
/** texels per side */
export const INK = 256;

/** arrived([{ at: number of the atlas, px }]), px = RGBA8: square roots of the mean colour of what is leaf, share of it */
export function createLeaves(ctx, job, arrived) {
  const { renderer, pipeline, scene } = ctx, names = [], known = new Map(), done = new Set(); let due = 0, wait = 500, mat = null; const number = name => { let i = names.indexOf(name); if (i < 0) { i = names.push(name) - 1; due = 0; wait = 500; } return i; };
  pipeline?.addPass?.(stageOf(ctx), () => {
    const now = performance.now(); if (now < due || !pipeline.gfx.there(/^rt:/)) return; due = now + (ctx.deterministic ? 0 : wait = Math.min(1e4, wait * 1.3)); if (names.length > known.size) scene.traverse(o => { const v = o.material?.userData?.variant; if (v?.atlas && o.material.uniforms?.uAtlasAlb && !known.has(v.atlas)) known.set(v.atlas, o.material.uniforms.uAtlasAlb); });
    const fresh = [...known].filter(([name, { value: t }]) => !done.has(name) && t?.image?.width > 8).map(([name, { value }]) => {
      done.add(name); const t = new THREE.WebGLRenderTarget(INK, INK, { minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, depthBuffer: false });
      mat ??= pipeline.gfx.material('rt:leaves', `uniform sampler2D uAtlas; layout(location=0) out vec4 o;
void main() { float lod = max(log2(float(textureSize(uAtlas, 0).x) / ${INK * 8}.), 0.); vec2 p = floor(gl_FragCoord.xy); vec4 s = vec4(0.); for (int i = 0; i < 64; i++) { vec4 c = textureLod(uAtlas, (p + (vec2(i & 7, i >> 3) + .5) / 8.) / ${INK}., lod); s += vec4(c.rgb * c.a, c.a); } o = vec4(sqrt(s.rgb / max(s.a, .01)), s.a / 64.); }`, { uAtlas: { value: null } });
      mat.uniforms.uAtlas.value = value; pipeline.gfx.draw(mat, t); return { at: number(name), t, px: new Uint8Array(INK * INK * 4) };
    });
    if (fresh.length) job('leaves', async () => { for (const { t, px } of fresh) try { await renderer.readRenderTargetPixelsAsync(t, 0, 0, INK, INK, px); } finally { t.dispose(); } await arrived(fresh.map(({ at, px }) => ({ at, px }))); });
  });
  return { number };
}
