// Phones and Macs: shaders are made a few at a time, and nothing is drawn that would have to wait for them.
// Safari hands everything a page asks of the graphics card to another process. If that one leaves a question unanswered for 15 seconds, the page loses its 3D view (WebKit: WebProcess.cpp, gpuProcessTimeoutDuration, and
// RemoteGraphicsContextGLProxy.cpp). Two things take long over there:
// - to link a program: a large one takes a second or more, and whatever is asked for at the same time waits in the same queue;
// - the first draw with a program and a form of vertices: only then the code for the chip is made (ANGLE, Metal: mtl_state_cache.mm), and everything behind it waits.
// And what a browser needs to translate a shader stays in memory until its program is finished: eighty of them at once took 7 GB in Safari on a Mac, which then gave the 3D view up for good.
// So at most `links` programs are on their way, a mesh stays out of the picture until its programs are there, near and large things come first, then the others by their size, and so many of them per frame as the phone makes in a second behind the loading
// screen, in a tenth of a second later. After such a frame the page waits for the card, so that nothing piles up.
// On phones it does not wait any more once the model is on show (`soft`): the question took 27 to 52 ms in Safari, in the middle of a movement. There a mark (fence) goes along with what is new, and nothing else is let in before it has come back; while
// the view moves it is one new thing at a time. The mark is only looked at from the second picture on, at its very start (core/brake.js, flow.each): every question waits until the other process has come that far, and by then it has nothing else to do.
// Other computers do without: their browsers have no such limit, the many cores are faster when they get everything at once, and a hole in the picture would be worse than a short wait.

import { CALM, flow, stillness } from '../core/brake.js';
import { direct } from '../core/quality.js';

const SPAN = { loading: 1000, open: 100 } /* ms that new things of one frame may take */, NEAR = 150, LARGE = .04 /* closer than so many metres and larger than this share of the height of the picture: without them it would have a hole */;
const now = () => performance.now(), list = m => (Array.isArray(m) ? m : [m]), LATE = 4000 /* ms: a mark that does not come back must not keep things out of the picture for good */;

/** renderer, gl, cam: as in the pipeline; scene: the one that its frames are drawn with; at(target, run): calls run() in the state of the renderer in which programs are made while drawing; links: how many programs may be on their way; most: how many new things a frame may show (with WebGPU many: the pipelines are made and used once before anything asks for them, src/wg/layer.js); soft: marks instead of waiting; sudden(): the view is being flung about */
export function createGate({ renderer, gl, cam, scene, at, links = 3, most = 8, soft = direct && typeof gl.fenceSync === 'function', sudden = () => false }) {
  const still = stillness(); let mark = null /* { f: the fence, n: how many new things came with it, t: when, k: pictures since then } */, asks = Infinity /* programs that this frame may begin */, turn = 0;
  const forms = new WeakMap(), names = new Map(), drawn = new Set(), linking = new Set(), want = [], cast = new Set(); let known = new WeakMap(), life = 0 /* number of the graphics context */, fresh = 0, room = most > 8 ? most : 2, begun = 0;
  const S = { /** seconds behind the loading screen may be longer */ loading: true, /** things in the view that are still missing, how many of them are near and large, and how much of the height of the picture the largest of those takes */ waiting: 0, near: 0, hole: 0, /** programs, first draws */ programs: 0, first: 0, /** longest wait for the card after a frame, ms */ longest: 0 };

  /** the arrays of a geometry, as a number: together with the program they decide about the code for the chip */
  function form(g) {
    let id = forms.get(g); if (id !== undefined) return id; let s = '';
    for (const k of Object.keys(g.attributes).sort()) { const a = g.attributes[k], d = a.isInterleavedBufferAttribute ? a.data : a; s += `${k}${a.itemSize}${a.normalized ? 'n' : ''}${d.array?.constructor.name || ''}${a.isInstancedBufferAttribute || d.isInstancedInterleavedBuffer ? 'i' : ''} `; }
    for (const k in g.morphAttributes) s += '~' + k; id = names.get(s); if (id === undefined) names.set(s, id = names.size); forms.set(g, id); return id;
  }
  const type = m => (m.isInstancedMesh ? 1 : 0) | (m.instanceColor ? 2 : 0) | (m.isBatchedMesh ? 4 : 0) | (m._colorsTexture ? 8 : 0) | (m.isSkinnedMesh ? 16 : 0) | (m.isPoints ? 32 : 0) | (m.isLine ? 64 : 0);
  /** what is known about a material on this kind of mesh: state 0 nothing, 1 its program is on the way, 2 it is there, 3 it may be drawn */
  function entry(material, mesh, screen) {
    let of = known.get(material); if (!of || of.version !== material.version) known.set(material, of = { version: material.version, kinds: new Map() });
    const k = form(mesh.geometry) * 256 + type(mesh) * 2 + (screen ? 1 : 0); let e = of.kinds.get(k); if (!e) of.kinds.set(k, e = { material, mesh, screen, of, state: 0, program: null, code: '' }); return e;
  }
  function ask(e) { // three.js makes the program (or finds it among those it has) without waiting for it
    const one = Object.create(e.mesh, { material: { value: e.material } }); at(e.screen, () => renderer.compile({ traverse: f => f(one), traverseVisible() {} }, cam, scene)); e.of.version = e.material.version; // two-sided glass: compile() counts it up
    const p = e.program = renderer.properties.get(e.material).currentProgram; if (!p) { e.state = 3; return; } e.code = `${p.id}|${form(e.mesh.geometry)}|${e.screen ? 1 : 0}`; e.state = 1; if (!p.seen) { p.seen = true; S.programs++; linking.add(p); }
  }
  const settle = () => { for (const p of linking) if (p.isReady()) linking.delete(p); };
  /** has the card taken in what was new? How long that took decides about how much may come next */
  function taken() {
    if (!mark) return true; if (++mark.k < 2) return false; const t = now() - mark.t; if (gl.getSyncParameter(mark.f, gl.SYNC_STATUS) !== gl.SIGNALED && t < LATE) return false;
    gl.deleteSync(mark.f); room = Math.min(most, room * 2, Math.max(1, Math.floor(SPAN.open * mark.n / Math.max(1, t)))); mark = null; return true;
  }
  /** at the beginning of a picture: all questions of this frame */ let looked = false; if (soft) flow.each(rest => { if (S.loading) return; looked = true; taken(); if (linking.size && (rest >= CALM || !(++turn % 3))) settle(); });
  /** brings the materials of a mesh further → 0 something is missing, 1 everything is there but would be drawn for the first time, 2 may be drawn */
  function bring(entries) {
    let r = 2; for (const e of entries) {
      if (e.state === 0 && linking.size < links && asks > 0) { asks--; ask(e); } if (e.state === 1 && !linking.has(e.program)) e.state = 2; if (e.state === 2 && drawn.has(e.code)) e.state = 3; r = Math.min(r, Math.max(0, e.state - 1));
    } return r;
  }
  const pass = entries => { for (const e of entries) { e.state = 3; drawn.add(e.code); } fresh++; S.first++; };
  /** radius / distance. What has no bounds of its own says it itself (userData.size: the largest thing it draws within so many metres), glows and soft shadows are no hole, anything else that is unknown is one */
  const size = it => (it.r >= 0 ? it.r / Math.max(it.d, .5) : it.mesh.userData.size?.(NEAR) ?? (list(it.mesh.material)[0].transparent ? 0 : 1e3)), /** of the height of the picture */ share = it => Math.min(9, it.big * (cam.projectionMatrix?.elements[5] || 1)), /** 1 = near and large */ hole = it => (it.d - Math.max(0, it.r) < NEAR && share(it) > LARGE ? 1 : 0), lack = [];

  return {
    form, stats: S, /** what is missing in the view: [name, share of the height of the picture, metres], the largest first */ get missing() { return lack.map(it => [it.mesh.name || list(it.mesh.material)[0]?.name || it.mesh.parent?.name || '?', +share(it).toFixed(3), it.r >= 0 ? Math.round(it.d) : null]); },
    /** it: item of the pipeline that is in the view. false: leave it out of this frame, step() decides */
    ok(it) { const m = it.mesh, a = m.material; if (it.gA === a && it.gV === a.version && it.gG === m.geometry && it.gD === it.depth && it.gL === life) return true; if (!Array.isArray(a) && !a.visible) return true; want.push(it); return false; },
    /** the same for what throws a shadow */
    casts(it) { if (it.gS === it.shadow && it.gH === it.mesh.geometry && it.gM === life) return true; cast.add(it); return false; },
    /** may it be drawn with its own programs, without anybody waiting for them? */
    has(it) { const m = it.mesh, a = m.material; if (it.gA === a && it.gV === a.version && it.gG === m.geometry && it.gD === it.depth && it.gL === life) return true; if (this.free(it) < 2) return false; it.gA = a; it.gV = a.version; it.gG = m.geometry; it.gD = it.depth; it.gL = life; return true; },
    /** what was drawn beside the pictures (quick.js): 0 its programs are missing, 1 it may be drawn, but for the first time (then passed() has to be told), 2 it may be drawn */
    free(it) { const m = it.mesh, es = list(m.material).filter(q => q.visible).map(q => entry(q, m, false)); for (const e of es) { if (e.state === 1 && !linking.has(e.program)) e.state = 2; if (e.state === 2 && drawn.has(e.code)) e.state = 3; } return Math.max(0, Math.min(3, ...es.map(e => e.state)) - 1); },
    passed(it) { const m = it.mesh; for (const q of list(m.material)) if (q.visible) { const e = entry(q, m, false); e.state = 3; drawn.add(e.code); } },
    /** once per frame, after the things in the view are known. screen(it): drawn straight into the canvas; shadow(it): its shadow has to be drawn → true when something new appears */
    step(screen, shadow) {
      const loose = soft && !S.loading, moves = loose && still(cam) < CALM, open = !loose || (looked ? !mark : taken()); if (!loose || !looked && (!moves || !(++turn % 3))) settle(); looked = false; let some = false, left = !open ? 0 : moves ? 1 : room; begun = 0; asks = !open ? 0 : moves ? 1 : Infinity; const rush = moves && sudden(); for (const it of want) it.big = size(it); want.sort((a, b) => hole(b) - hole(a) || b.big - a.big); S.waiting = S.near = S.hole = lack.length = 0;
      for (const it of want) {
        if (rush && left + asks > 0 && !hole(it)) left = asks = 0; // cups and chairs come when the eye can see them; a first draw is a picture that comes late
        const m = it.mesh, a = m.material, on = screen(it), es = list(a).filter(q => q.visible).map(q => entry(q, m, on)); if (it.depth) es.push(entry(it.depth, m, false)); const r = bring(es);
        if (r === 0 || (r === 1 && left <= 0)) { S.waiting++; lack.push(it); if (hole(it)) { S.near++; S.hole = Math.max(S.hole, share(it)); } if (!r) for (const { program } of es) { const p = program?.program?.live; if (p) p.share = Math.max(p.share || 0, share(it)); } /* src/wg/layer.js compiles what is large first */ continue; } if (r === 1) { left--; pass(es); } it.gA = a; it.gV = a.version; it.gG = m.geometry; it.gD = it.depth; it.gL = life; it.seen = some = true;
      } want.length = 0; if (rush) left = asks = 0;
      for (const it of cast) { const es = list(it.shadow).map(q => entry(q, it.mesh, false)), r = bring(es); if (r === 0 || (r === 1 && left <= 0)) continue; if (r === 1) { left--; pass(es); } it.gS = it.shadow; it.gH = it.mesh.geometry; it.gM = life; cast.delete(it); shadow(it); some = true; }
      if (fresh) begun = now(); return some;
    },
    /** after the frame has been sent: waits until the card has taken in what was new */
    after() {
      if (!fresh) return; if (soft && !S.loading) { const f = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0); if (f) { gl.flush(); mark = { f, n: fresh, t: begun, k: 0 }; fresh = 0; return; } } const t = now(); gl.getError(); const end = now(); S.longest = Math.max(S.longest, Math.round(end - t));
      const next = Math.floor(SPAN[S.loading ? 'loading' : 'open'] * fresh / Math.max(1, end - begun)); room = Math.min(most, room * 2, Math.max(1, next)); fresh = 0;
    },
    /** makes programs ahead of time, a few at once. meshes: with the materials that they will be drawn with; resolves when all are there */
    async prepare(meshes) {
      const left = meshes.flatMap(m => list(m.material).map(q => entry(q, m, false))), mine = life, open = () => mine === life && left.some(e => e.state === 0 || linking.has(e.program)); for (let i = 0; open();) { settle(); while (i < left.length && linking.size < links) { if (left[i].state === 0) ask(left[i]); i++; } if (open()) await new Promise(r => setTimeout(r, 25)); }
    },
    /** the graphics context is new: nothing of the old one counts */
    lost() { life++; mark = null; known = new WeakMap(); linking.clear(); drawn.clear(); cast.clear(); want.length = lack.length = 0; S.waiting = S.near = S.hole = 0; },
  };
}
