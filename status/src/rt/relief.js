// How much light the relief of every texture set swallows on average (red of its arh map), read back once from the last mip level: compressed textures have no pixels on the CPU.
import * as THREE from 'three';
import { G } from '../render/globals.js';
import { stageOf } from './flags.js';

/** changed(): new numbers in `micro` (texture layer -> 0..1) */
export function createRelief(ctx, job, changed) {
  const { renderer, pipeline } = ctx, X = ctx.materials.textures, micro = new Map(), n = Math.max(1, X?.stats.layers || 1); let sets = 0, due = Infinity, mat = null;
  pipeline?.addPass?.(stageOf(ctx), () => {
    if (performance.now() < due || !pipeline.gfx.there(/^rt:/)) return; due = Infinity; const gfx = pipeline.gfx, t = new THREE.WebGLRenderTarget(n, 1, { minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, depthBuffer: false }), px = new Uint8Array(n * 4);
    mat ??= gfx.material('rt:relief', 'uniform highp sampler2DArray uArhArr; layout(location=0) out vec4 o; void main() { o = textureLod(uArhArr, vec3(.5, .5, floor(gl_FragCoord.x)), 12.); }', { uArhArr: G.uArhArr }); gfx.draw(mat, t);
    job('relief', async () => { try { await renderer.readRenderTargetPixelsAsync(t, 0, 0, n, 1, px); } finally { t.dispose(); } let new_ = false; for (const [set, layer] of X.layer) if (X.isReady(set) && px[layer * 4] && micro.get(layer) !== px[layer * 4] / 255) { micro.set(layer, px[layer * 4] / 255); new_ = true; } if (new_) changed(); });
  });
  return { micro, update() { if (X && X.stats.sets !== sets && X.arrays.arh.gl) { sets = X.stats.sets; due = performance.now() + (ctx.deterministic ? 0 : 600); } } };
}
