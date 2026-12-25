// Goes into the page together with count.js: __TRACE.run() writes down what stands between the steps of the surface shader (src/render/glsl/uber*.js), material by material, so that a wrong picture on another graphics chip can be traced to the line that makes it.
// One switch in all programs of the main pass chooses the value; a second one leaves out single parts. → { 'material': { '05 albedo': 'median of r / g / b', … } }, sent to measure.mjs as VALUE lines
window.__TRACE = (() => {
  const dbg = { value: 0 }, off = { value: 0 }, HEAD = 'layout(location=0) out vec4 outColor;', done = new WeakSet(), missing = new Set(), names = {};
  const at = (n, name, v) => { names[n] = name; return ` DBG(${n}, ${v})`; };
  // [text in the shader, what goes behind it] or, with a third entry, what stands there instead
  const MARKS = [
    [HEAD, '\nuniform int uDbg, uOff; vec3 gDbg = vec3(0.);\n#define DBG(i, v) if (uDbg == (i)) gDbg = vec3(v);\n'],
    ['uvFrame(Ng, px, py, dux, duy, T, B);', at(1, 'row', 'vec3(float(vMat), m3.x, m4.y)') + at(2, 'tint', 'tint') + at(3, 'uv, tile', 'vec3(vUv, m3.y)') + at(4, 'step per pixel, distance', 'vec3(length(px), length(py), dist)')],
    ['alb = t.alb; dh = t.dh * (m3.z * turn);', at(5, 'albedo of the set', 'alb') + at(6, 'slope of the set, strength', 'vec3(dh, m3.z)') + at(7, 'ao, gloss, height of the set', 't.arh')],
    ['alb *= tint; alb *= 1. + broad * .16 * m6.x;', at(8, 'albedo x tint', 'alb') + at(9, 'macro r, g, broad', 'vec3(mac.r, mac2.g, broad)')],
    ['dirt = min(dirt * k, .7);', at(10, 'dirt, n, k', 'vec3(dirt, n, k)') + at(11, 'crease, occ, in', 'vec3(crease, occ, in_)')],
    ['float rub = edge * k * (.35 + .8 * smoothstep(.3, .75, n));', at(12, 'rub, up, side', 'vec3(rub, up, side)')],
    ['s.sigma = s.metal > .5 ? 0. : smoothstep(.55, .95, rough) * .8;', at(13, 'albedo after wear', 'alb') + at(14, 'rough, coat rough, coat', 'vec3(rough, s.coatRough, s.coat)') + at(15, 'normal', 's.N') + at(16, 'micro, ao, screen ao', 'vec3(s.micro, ao, s.ssao)') + at(17, 'metal, sheen, aniso', 'vec3(s.metal, s.sheen, s.aniso)')],
    ['diff = s.alb * (1. - s.metal) * (1. - max3(Fr));', at(18, 'NoV, rough', 'vec3(NoV, s.rough, 0.)') + at(19, 'split sum, compensation', 'vec3(ab, ms.g)') + at(20, 'Fr', 'Fr') + at(21, 'diffuse', 'diff') + at(22, 'albedo in shade()', 's.alb')],
    ['bmao = mao, lao = mao;', at(23, 'bounce ao', 'mao') + at(24, 'large, ao, ssao', 'vec3(large, ao, ssao)')],
    ['Lr *= so; Lc *= soc; float sunLit = 1.;', at(25, 'E', 'E') + at(26, 'Lr', 'Lr') + at(27, 'so, soc, base', 'vec3(so, soc, base)') + at(28, 'baked bounce ao', 'bmao')],
    ['Lo += (diff * E * INV_PI + Fr * Lr) * base + sh * (1. - Fc) * shCol * E * INV_PI + Fc * Lc;', at(29, 'ambient', 'Lo') + at(30, 'sh, Fc, F0', 'vec3(sh, Fc, s.F0.g)')],
    ['  Lo *= mix(1., s.cavity, .8);', at(31, 'with sun', 'Lo')],
    ['vec3 c = shade(s, V, dist);', at(32, 'result', 'c')],
    ['vec4 m = outdoorMap(p); float hgt = max(p.y - 1., 0.); skyVis = mix(m.a, 1., clamp(hgt * .02, 0., 1.));', at(33, 'lamp map', 'm.rgb') + at(34, 'sky seen', 'vec3(m.a, skyVis, hgt)')],
    ['if (n.y < -.2) E = mix(E, groundRadiance(p, normalize(vec3(n.x, min(n.y, -.5), n.z)), .8) * PI, .85 - .85 * smoothstep(-.9, -.2, n.y));', at(35, 'E of the sky', 'E')],
    ['E *= ao; vec3 o = vec3(max(.45 + .55 * n.y, .25));', at(36, 'thrown by the facade', 'thrown')],
    ['rtfxLamp = (lampSum(m, hgt, o) + thrown) * ao;', at(37, 'sides of the lamps', 'o') + at(38, 'lamps', 'rtfxLamp')],
    ['t3.rgb *= t3.rgb * uLmScale[v + 3].rgb;', at(39, 'light map 0', 't0.xyz') + at(40, 'light map 1', 't1.xyz') + at(41, 'light map 3', 't3.rgb')],
    ['outColor = vec4(min(applyAerial(c, vW), vec3(6e4)), rtfxWay > 0. ? 1. + dist + rtfxWay : 1. - rtfxGoes);', ' if (uDbg > 0) outColor = vec4(gDbg, 1.);'],
    ['if (wk > 0.) wear(', '', 'if (wk > 0. && (uOff & 1) == 0) wear('], ['vec3 bounceAO(Surf s, float large) { return', '', 'vec3 bounceAO(Surf s, float large) { if ((uOff & 2) != 0) return vec3(1.); return'],
    ['m7.z + m7.w > 0. && uObj.z < .5) {', '', 'm7.z + m7.w > 0. && uObj.z < .5 && (uOff & 4) == 0) {'], ['thrown = facadeGlints(p, n);', '', 'if ((uOff & 8) == 0) thrown = facadeGlints(p, n);'], ['g = facadeGlints(vW, s.N);', '', 'if ((uOff & 8) == 0) g = facadeGlints(vW, s.N);'],
    ['if (wk * soft > 0. && foot < .3) {', '', 'if (wk * soft > 0. && foot < .3 && (uOff & 16) == 0) {'], ['if (n.y < .995) { // people', '', 'if (n.y < .995 && (uOff & 32) == 0) { // people'], ['(m0.a < .45 && (fl & F_WET) == 0)) && s.metal < .5) {', '', '(m0.a < .45 && (fl & F_WET) == 0)) && s.metal < .5 && (uOff & 64) == 0) {'],
    ['if (skyVis < .985) {', '', 'if (skyVis < .985 && (uOff & 128) == 0) {'], ['if (m6.x > 0. && units == 0) {', '', 'if (m6.x > 0. && units == 0 && (uOff & 256) == 0) {'], ['if (plain < 1.) {', '', 'if (plain < 1. && (uOff & 512) == 0) {'],
  ], PARTS = { 1: 'wear', 2: 'bounce ao', 4: 'edges', 8: 'glints', 16: 'waviness', 32: 'sides of lamps', 64: 'even gloss', 128: 'open sky', 256: 'second frequency', 512: 'mirrored house' };
  function patch(few) { // few: only the switch and the result, to see whether the marks themselves change the picture
    let n = 0; __STATUS.scene.traverse(o => { for (const m of [o.material].flat()) { if (!m?.isShaderMaterial || !/^uber:main/.test(m.name) || done.has(m)) continue; done.add(m); let s = m.fragmentShader; for (const [find, add, instead] of MARKS) { const i = s.indexOf(find); if (i < 0) { missing.add(find.slice(0, 60)); continue; } if (few && !/uDbg|DBG\((1|32|22|16|23|25), /.test(add)) continue; s = s.slice(0, i) + (instead ?? find) + (few ? add.replace(/ DBG\((?!(1|32|22|16|23|25), )\d+, (vec3\([^;]*?\)|[\w.]+)\)(?= DBG|$)/g, '') : add) + s.slice(i + find.length); } m.fragmentShader = s; m.uniforms.uDbg = dbg; m.uniforms.uOff = off; m.needsUpdate = true; n++; } }); return n;
  }
  /** the same picture with exact arithmetic: ANGLE turns the fast mathematics of Apple's compiler off for a program that asks isnan() (ProgramExecutableMtl.mm, hasIsnanOrIsinf) */
  function exact(names = /^uber:main/) { let n = 0; __STATUS.scene.traverse(o => { for (const m of [o.material].flat()) if (m?.isShaderMaterial && names.test(m.name) && !done.has(m)) { done.add(m); m.fragmentShader = m.fragmentShader.replace('vec3 c = shade(s, V, dist);', 'vec3 c = shade(s, V, dist); if (isnan(c.r + c.g + c.b)) c = vec3(0.);'); m.needsUpdate = true; n++; } }); return n; }
  function read() { // the target of the main pass, as it is
    const c = __STATUS, r = c.renderer, gl = r.getContext(), T = c.pipeline.targets.hdr, t = T.texture, F = gl.READ_FRAMEBUFFER, was = gl.getParameter(gl.READ_FRAMEBUFFER_BINDING), pack = gl.getParameter(gl.PIXEL_PACK_BUFFER_BINDING), fb = gl.createFramebuffer(), w = T.width, h = T.height, px = new Float32Array(w * h * 4);
    gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null); gl.bindFramebuffer(F, fb); gl.framebufferTexture2D(F, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, r.properties.get(t).__webglTexture, 0); gl.readPixels(0, 0, w, h, gl.RGBA, gl.FLOAT, px); gl.bindFramebuffer(F, was); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, pack); gl.deleteFramebuffer(fb); return { px, w, h };
  }
  const shot = v => { dbg.value = v; __STATUS.pipeline.render(.016, __STATUS); return read(); }, f3 = v => (Number.isFinite(v) ? String(+v.toPrecision(3)) : v > 0 ? 'INF' : v < 0 ? '-INF' : 'NAN');
  function places(most) { // material row -> pixels
    const { px, w, h } = shot(1), P = new Map(); for (let y = 1; y < h - 1; y++) for (let x = 1; x < w - 1; x++) { const i = (y * w + x) * 4, k = px[i]; if (!(k > 0) || k !== Math.floor(k) || px[i + 3] !== 1 || px[i + 4] !== k || px[i - 4] !== k || px[i + w * 4] !== k || px[i - w * 4] !== k || px[i + 2] !== Math.floor(px[i + 2])) continue; let a = P.get(k); if (!a) P.set(k, a = []); if (a.length < most) a.push(i); else if (Math.random() < .1) a[Math.floor(Math.random() * most)] = i; } return P;
  }
  function stats(list, { px }) { const out = []; let nan = 0, big = 0; for (let q = 0; q < 3; q++) { const a = []; for (const i of list) { const v = px[i + q]; if (Number.isNaN(v)) nan++; else { a.push(v); if (Math.abs(v) > 1e3) big++; } } a.sort((x, y) => x - y); out.push(a.length ? [f3(a[a.length >> 1]), f3(a[Math.floor(a.length * .05)]), f3(a[Math.floor(a.length * .95)])] : ['-', '-', '-']); } return out.map(v => v[0]).join(' / ') + `   [${out.map(v => v[1] + ' .. ' + v[2]).join(' | ')}]` + (nan ? ` NAN ${nan}` : '') + (big ? ` BIG ${Math.round(100 * big / list.length / 3)} %` : ''); }
  const send = v => fetch('/value', { method: 'POST', body: JSON.stringify(v) });
  async function run({ views = Object.keys(names).map(Number), parts = Object.keys(PARTS).map(Number), top = 12, want = ['curb_white', 'curb_stone', 'street_paint', 'sign_black', 'alu_white', 'alu_dark', 'paint_white', 'site_concrete', 'street_galv', 'street_black', 'asphalt'], few = false } = {}) {
    const nap = ms => new Promise(ok => setTimeout(ok, ms)), ids = __STATUS.materials.table.ids, n = patch(few); let out = {}, P = null, size = '', pick = null, k = 0; await nap(4000); patch(few);
    const tell = async () => { for (const [name, v] of Object.entries(out)) await send({ [name]: v }); out = {}; };
    const take = async (label, v, part = 0) => { // the map of the materials is made again only when the picture has another size: its pixels lie inside of faces, the jitter of the camera does not matter
      off.value = part; let S = shot(v); off.value = 0; if (`${S.w} ${S.h}` !== size) { P = places(1500); size = `${S.w} ${S.h}`; off.value = part; S = shot(v); off.value = 0; const by = [...P].sort((a, b) => b[1].length - a[1].length); pick = new Set(by.slice(0, top).map(e => e[0])); for (const [i] of by) if (want.includes(ids[i]) && P.get(i).length > 30) pick.add(i); }
      for (const i of pick) if (P.get(i)?.length > 20) (out[`${ids[i]} (${i})`] ||= {})[label] = stats(P.get(i), S); if (++k % 8 === 0) await tell(); await nap(30); };
    for (const v of views) await take(`${String(v).padStart(2, '0')} ${names[v]}`, v); for (const p of parts) await take(`without ${PARTS[p]}`, 32, p); await tell();
    dbg.value = 0; __STATUS.pipeline.history?.reset?.(); await send({ patched: n, missing: [...missing], size, problems: (window.__PROBLEMS || []).map(s => s.slice(0, 600)) }); return 1;
  }
  return { run, patch, exact, names, parts: PARTS, /** which value the picture shows, 0 = the picture */ show(v, without = 0) { dbg.value = v; off.value = without; __STATUS.pipeline.setView(v ? 'raw' : ''); return 1; } };
})();
