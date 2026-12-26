// For tour.js (measure.mjs --spy jpeg.js,levels.js,tour.js, page with ?levels=1, WebGPU): reads every level of every layer of the three material arrays (render/mat_textures.js) back from the graphics card and names those that are empty.
// A level that never arrived is black and mirrors like water, and nothing says so. For broken ones it then tries the ways to write them again: as the app does while pictures are drawn, with the card at rest, and through a buffer of our own.
(() => {
  const code = `@group(0) @binding(0) var t: texture_2d_array<f32>; @group(0) @binding(1) var<storage, read_write> o: array<vec4f>;
@compute @workgroup_size(1) fn m(@builtin(global_invocation_id) g: vec3u) { let n = textureDimensions(t, g.y).x; let layers = textureNumLayers(t); var s = vec3f(0.); var z = 0.; for (var i = 0u; i < 256u; i++) { let c = textureLoad(t, (vec2u(i & 15u, i >> 4u) * 2u + 1u) * n / 32u, g.x, g.y).rgb; s += c; if (all(c == vec3f(0.))) { z += 1.; } } o[g.y * layers + g.x] = vec4f(s / 256., z / 256.); }`;
  let pipe = null;
  /** mean colour and share of black texels: [level][layer] = [r, g, b, black] */
  self.readLevels = async (D, tex) => {
    pipe ||= D.createComputePipeline({ layout: 'auto', compute: { module: D.createShaderModule({ code }), entryPoint: 'm' } }); const L = tex.depthOrArrayLayers, M = tex.mipLevelCount, n = L * M * 16, a = D.createBuffer({ size: n, usage: 128 | 4 }), b = D.createBuffer({ size: n, usage: 1 | 8 }), e = D.createCommandEncoder(), p = e.beginComputePass();
    p.setPipeline(pipe); p.setBindGroup(0, D.createBindGroup({ layout: pipe.getBindGroupLayout(0), entries: [{ binding: 0, resource: tex.createView({ dimension: '2d-array' }) }, { binding: 1, resource: { buffer: a } }] })); p.dispatchWorkgroups(L, M); p.end(); e.copyBufferToBuffer(a, 0, b, 0, n); D.queue.submit([e.finish()]);
    await b.mapAsync(1); const F = new Float32Array(b.getMappedRange().slice(0)); a.destroy(); b.destroy(); return Array.from({ length: M }, (_, l) => Array.from({ length: L }, (_, i) => [...F.subarray((l * L + i) * 4, (l * L + i) * 4 + 4)].map(v => +v.toFixed(3))));
  };
  self.levels = async (c, say, name) => {
    const D = c.wg.device, T = c.materials.textures || c.materials.stats?.textures, names = [...(T?.layer.keys() || [])], broken = [];
    for (const [k, u] of [['albedo', 'uAlbedoArr'], ['normal', 'uNormalArr'], ['arh', 'uArhArr']]) {
      const tex = c.wg.layer.gpuOf(c.G[u].value.sourceTexture); if (!tex) { say(`${name} ${k}`, 'no texture'); continue; } c.wg.layer.submit(); const R = await readLevels(D, tex), bad = []; let ok = 0, part = 0;
      for (let i = 0; i < tex.depthOrArrayLayers; i++) { const z = R.map(l => l[i][3]), q = z.map((v, l) => (v > .1 ? `${l}:${v}` : '')).filter(Boolean); if (q.length) { bad.push(`${names[i] || i}[${q.join(' ')}]`); part += z.some(v => v > .1 && v < .99); broken.push({ k, i, set: names[i], tex, z }); } else ok++; }
      say(`${name} ${k}`, { format: tex.format, size: tex.width, layers: tex.depthOrArrayLayers, levels: tex.mipLevelCount, right: ok, broken: bad.length, onlyPartly: part }); for (let i = 0; i < bad.length; i += 12) say(`${name} ${k} black [level:share]`, bad.slice(i, i + 12).join(' ').slice(0, 880));
    }
    const ready = new Set(T?.ready?.() || []); say(`${name} sets`, { all: names.length, complete: ready.size, half: names.filter(s => T?.finest(s)).length }); return broken.filter(b => ready.has(b.set));
  };
  /** the broken ones once more, in three ways */
  self.repair = async (c, say, broken) => {
    const D = c.wg.device, q = D.queue, info = t => (/astc-4x4|bc7|etc2-rgba8/.test(t.format) ? [4, 16] : /etc2-rgb8|bc1/.test(t.format) ? [4, 8] : [1, 4]), file = async (set, k) => { const t = await c.assets.ktx2.loadAsync(c.assets.url(`assets/tex/${set}/${k}.ktx2`)); return t.mipmaps; };
    const ways = {
      'as the app does, pictures running': async (t, i, M) => { for (const m of M) { const l = Math.round(Math.log2(t.width / m.width)); if (l < 0 || l >= t.mipLevelCount) continue; const [b, n] = info(t), w = Math.ceil(m.width / b); q.writeTexture({ texture: t, mipLevel: l, origin: [0, 0, i] }, m.data.buffer, { offset: m.data.byteOffset, bytesPerRow: w * n, rowsPerImage: w }, [w * b, w * b, 1]); } },
      'card at rest': async (t, i, M) => { c.pipeline.hold = true; await q.onSubmittedWorkDone(); await new Promise(r => setTimeout(r, 200)); await ways['as the app does, pictures running'](t, i, M); await q.onSubmittedWorkDone(); c.pipeline.hold = false; },
      'through a buffer of our own': async (t, i, M) => { const e = D.createCommandEncoder(); for (const m of M) { const l = Math.round(Math.log2(t.width / m.width)); if (l < 0 || l >= t.mipLevelCount) continue; const [b, n] = info(t), w = Math.ceil(m.width / b), row = Math.ceil(w * n / 256) * 256, B = D.createBuffer({ size: row * w, usage: 4, mappedAtCreation: true }), u = new Uint8Array(B.getMappedRange()); for (let y = 0; y < w; y++) u.set(m.data.subarray(y * w * n, (y + 1) * w * n), y * row); B.unmap(); e.copyBufferToTexture({ buffer: B, bytesPerRow: row, rowsPerImage: w }, { texture: t, mipLevel: l, origin: [0, 0, i] }, [w * b, w * b, 1]); } q.submit([e.finish()]); },
    }; let j = 0; const keys = Object.keys(ways);
    for (const b of broken.slice(0, 9)) { const way = keys[j++ % 3]; try { const M = await file(b.set, b.k); await ways[way](b.tex, b.i, M); await new Promise(r => setTimeout(r, 300)); const R = await readLevels(D, b.tex); say(`written again, ${way}`, `${b.set}/${b.k}: black before ${b.z.slice(0, 5).join(' ')}, after ${R.slice(0, 5).map(l => l[b.i][3]).join(' ')}`); } catch (e) { say(`written again, ${way}`, 'failed: ' + String(e).slice(0, 200)); } }
  };
})();
