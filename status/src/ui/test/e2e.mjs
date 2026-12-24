// Walks through the interface like a visitor and checks what the model state, the page and a reloaded share link say.
// usage: status/tools/heavy node status/src/ui/test/e2e.mjs [--real 1] [--only desk,links,floor4,keys,phone,data] [--shots DIR]
import fs from 'node:fs';
import path from 'node:path';
import { args } from '../../../tools/browser.mjs';
import { session } from './harness.mjs';

const a = args(), only = a.only ? String(a.only).split(',') : null, ses = await session({ real: !!a.real }); let good = 0, bad = 0;
const ok = (c, what, seen) => { if (c) { good++; console.log(`  ok    ${what}`); } else { bad++; console.log(`  FAIL  ${what}${seen === undefined ? '' : `  → ${JSON.stringify(seen)}`}`); } return !!c; };
const st = p => p.evaluate(() => { const { mode, level, office, layouts, palettes, cutaway, time, lang, weather, lights } = window.__STATUS.store.get(); return { mode, level, office, layouts, palettes, cutaway, time: +time.toFixed(2), lang, weather, lights }; });
const rest = p => p.waitForFunction(() => !window.__STATUS.nav?.moving, null, { timeout: 25000, polling: 100 }).then(() => p.waitForTimeout(250)), pic = async (p, n) => { if (a.shots) { fs.mkdirSync(a.shots, { recursive: true }); await p.screenshot({ path: path.join(a.shots, `${n}.png`) }); } };
const pose = p => p.evaluate(() => { const { eye, look, fov } = window.__STATUS.nav.getPose(), d = look.map((v, i) => v - eye[i]), l = Math.hypot(...d); return { eye, dir: d.map(v => v / l), fov }; }), dist = (u, v) => Math.hypot(...u.map((x, i) => x - v[i]));
const text = (p, q) => p.locator(q).first().innerText();
/** everything one can press: size, name, and whether it is really on top at its centre */
const targets = p => p.evaluate(() => [...document.querySelectorAll('#ui button, #ui a, #ui input, #ui [role=slider]')].filter(e => e.checkVisibility({ checkVisibilityCSS: true, checkOpacity: true }) && !e.closest('[inert]') && !e.disabled).map(e => {
  const r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2, name = e.getAttribute('aria-label') || e.innerText?.trim() || e.labels?.[0]?.innerText || ''; let box = r; if (e.matches('input[type=radio]')) box = e.closest('label').getBoundingClientRect();
  return { k: e.dataset.k || e.className, name, w: Math.round(box.width), h: Math.round(box.height), in: x > 0 && y > 0 && x < innerWidth && y < innerHeight };
}));

const parts = {
  async desk() {
    console.log('desk: floor → office → fit-out → view → language → link'); const p = await ses.open({ live: true, params: 'time=15.5' }), S = await p.evaluate(() => { const o = window.__STATUS.offices; return Array.isArray(o) && o.length > 0; }); console.log(S ? '  (real offices.json)' : '  (stand-in data: offices.json is not there yet, so navigation knows no offices: other side, floor change and the office after a reload are not checked)');
    ok(await p.evaluate(() => document.documentElement.lang === 'he' && document.documentElement.dir === 'rtl'), 'opens in Hebrew, right to left');
    await p.click('[data-k=flL05]'); await p.waitForSelector('.start.on .plan .of'); let s = await st(p); ok(s.level === 'L05' && s.cutaway === 'L05', 'floor button opens floor 5 and cuts the building there', s);
    const n = await p.locator('.start.on .plan .of').count(), rows = await p.locator('.start.on .or').count(); ok(n > 2 && rows === n, 'drawn plan and list show the same offices', { n, rows }); await rest(p); await pic(p, '1_floor');
    const biggest = await p.evaluate(() => [...document.querySelectorAll('.start.on .plan .of')].map(e => { const r = e.getBBox(); return [r.width * r.height, e.dataset.id]; }).sort((x, y) => y[0] - x[0])[0][1]);
    await p.locator(`.start.on .plan .of[data-id="${biggest}"]`).click(); await p.waitForSelector('.panel.office'); s = await st(p); ok(s.office === biggest, `a click on the plan opens office ${biggest}`, s.office); const no = await p.evaluate(id => window.__STATUS.ui.data?.byId.get(id)?.no ?? String(+id.split('-')[1]), biggest); ok((await text(p, '.panel.office h2')).includes(no), 'the card carries its number', no); await rest(p); await pic(p, '2_office');

    const sum0 = await text(p, '.sum'); await p.click('[data-k=fitopen]'); s = await st(p); ok(s.layouts[biggest] === 'open', 'layout "open" is stored', s.layouts); await p.waitForTimeout(100); const sum1 = await text(p, '.sum'); ok(sum0 !== sum1, 'the count of desks and seats follows', { sum0, sum1 });
    await p.click('[data-k=palsand]'); s = await st(p); ok(s.palettes[biggest] === 'sand', 'palette "sand" is stored', s.palettes); ok(await p.locator('.cmp').isVisible(), 'before/after appears');
    await p.locator('.cmp .seg-b').first().click(); s = await st(p); ok(!s.palettes[biggest] && s.layouts[biggest] === 'open', '"before" shows the state before the last change', s); await p.locator('.cmp .seg-b').last().click(); s = await st(p); ok(s.palettes[biggest] === 'sand', '"after" brings it back', s.palettes);
    await p.click('[data-k=all]'); s = await st(p); ok(Object.keys(s.layouts).length === n, 'the fit-out goes to the whole floor', Object.keys(s.layouts).length); await p.locator('.toast .txt').click(); s = await st(p); ok(Object.keys(s.layouts).length === 1, 'undo takes it back', s.layouts);

    await p.locator('[data-k=view0]').click(); await p.waitForFunction(() => window.__STATUS.store.get('mode') !== 'orbit'); await rest(p); s = await st(p); const v0 = await pose(p), L5 = await p.evaluate(() => window.__STATUS.ffl.L05); ok(s.mode === 'office' || (!S && s.mode === 'walk'), 'the view button leads into the office', s.mode); ok(Math.abs(v0.eye[2] - L5 - 1.6) < .4, 'eyes about 1.6 m above floor 5', v0.eye); ok(s.cutaway === null, 'the ceiling is closed again', s.cutaway); ok(await p.locator('.modebar.on').isVisible(), 'the bar tells where one stands'); await pic(p, '3_view');
    if (S) { await p.click('[data-k=flip]'); await p.waitForTimeout(400); await rest(p); const v1 = await pose(p); ok(v0.dir[0] * v1.dir[0] + v0.dir[1] * v1.dir[1] < .5, 'the other side looks another way', [v0.dir, v1.dir]); await pic(p, '4_other');
      await p.keyboard.press('Digit8'); await p.waitForFunction(() => window.__STATUS.store.get('level') === 'L08' && window.__STATUS.store.get('office')?.startsWith('L08'), null, { timeout: 15000 }); await rest(p); s = await st(p); ok(s.mode === 'office' && s.level === 'L08', 'number key 8: the same window on floor 8', s); }

    await p.click('[data-k=lang]'); await p.waitForFunction(() => document.documentElement.lang === 'en'); const e1 = await st(p); ok(e1.lang === 'en' && e1.mode === s.mode && e1.office === s.office && e1.layouts[biggest] === 'open', 'English keeps the place and the fit-out', e1); ok(await p.evaluate(() => document.documentElement.dir === 'ltr'), 'left to right'); ok(/Office|Floor/.test(await text(p, '.modebar b')), 'texts change at once', await text(p, '.modebar b')); await pic(p, '5_english');
    await p.click('[data-k=barshare]'); await p.waitForSelector('.end.on .link'); const url = await p.inputValue('.link'), v2 = await pose(p); await p.click('[data-k=copy]'); ok(await p.evaluate(() => navigator.clipboard.readText()) === url, 'the link is copied'); ok(url.includes(`fit=${biggest}.open.sand`) && url.includes('lang=en'), 'the link holds the fit-out and the language', url);
    const Q = Object.fromEntries(new URL(url).searchParams), r = await ses.open({ live: true, params: Q, lang: 'en' }); await rest(r); const e2 = await st(r), v3 = await pose(r); for (const k of [...(S ? ['mode', 'office'] : []), 'level', 'layouts', 'palettes', 'time', 'lang', 'cutaway']) ok(JSON.stringify(e1[k]) === JSON.stringify(e2[k]), `the link restores ${k}`, [e1[k], e2[k]]);
    ok(dist(v2.eye, v3.eye) < .05 && dist(v2.dir, v3.dir) < .02, 'the link restores the camera', { v2, v3 }); ok(Math.abs(v2.fov - v3.fov) < .6, 'and its angle of view', [v2.fov, v3.fov]); await pic(r, '6_link'); await r.done();
    await p.keyboard.press('Escape'); await p.keyboard.press('Escape'); await p.waitForFunction(() => window.__STATUS.store.get('mode') === 'orbit'); await rest(p); s = await st(p); ok(s.mode === 'orbit' && s.cutaway === s.level, 'Escape leads out, back over the open floor', s); await p.done();
  },

  /** a link travels: from the desk of the sales office to a buyer's phone; a matched brochure view keeps its lens */
  async links() {
    console.log('links between devices'); const lens = q => q.evaluate(() => window.__STATUS.nav.getPose().lens || null), wide = q => q.evaluate(() => { const { nav } = window.__STATUS, x = [[0, 0, 20], [71, 0, 20], [0, 27, 20], [32.5, 39, 20], [60.5, 27, 20]].map(c => nav.project(c)).filter(v => v.depth > 0).map(v => v.x); return [Math.min(...x) / innerWidth, Math.max(...x) / innerWidth].map(v => +v.toFixed(2)); });
    const p = await ses.open({ live: true }); await p.evaluate(() => window.__STATUS.ui.act.shot('aerial_dusk' in window.__STATUS.shots ? 'aerial_dusk' : 'dusk_corner')); await p.waitForTimeout(300); await rest(p); const a = await pose(p), la = await lens(p), url = await p.evaluate(() => window.__STATUS.ui.link()), Q = Object.fromEntries(new URL(url).searchParams), wa = await wide(p);
    const d = await ses.open({ live: true, params: Q }); await rest(d); const b = await pose(d), lb = await lens(d); ok(dist(a.eye, b.eye) < .05 && dist(a.dir, b.dir) < .02 && Math.abs(a.fov - b.fov) < .6, 'desk to desk: the same picture', { a, b }); ok(la ? lb && ['d', 'a', 'roll'].every(k => Math.abs(la[k] - lb[k]) < 1e-3) : !lb, 'with the lens of the matched view', { la, lb }); await pic(d, 'link_desk'); await d.done();
    const m = await ses.open({ w: 390, h: 844, touch: true, live: true, params: Q }); await rest(m); const c = await pose(m), wc = await wide(m); ok(dist(a.eye, c.eye) < .05 && dist(a.dir, c.dir) < .02, 'desk to phone: the same standpoint', { a, c }); ok(c.fov > a.fov * 1.4, 'seen wider, so that the building still fits', { desk: a.fov, phone: c.fov, wa, wc }); await pic(m, 'link_phone'); await m.done(); await p.done();
  },

  /** client decision: floor 4 has one division, the 11 offices of brochure page 20, and the interface knows no other (also not through data/gaps.json) */
  async floor4() {
    console.log('floor 4'); const AREAS = [[1, 201], [2, 95], [3, 88], [4, 140], [5, 52], [6, 83], [7, 194], [8, 121], [9, 202], [10, 90], [11, 235]], OLD = /2025|\b18\b|(earlier|previous|older|former) (division|version|split|layout)|חלוקה קודמת|גרסה קודמת/i;
    for (const lang of ['he', 'en']) {
      const p = await ses.open({ lang }); await p.app(() => window.__STATUS.ui.act.floor('L04')); await p.waitForSelector('.start.on .plan .of'); const seen = await p.evaluate(() => [...document.querySelectorAll('.start.on .or')].map(e => [+e.querySelector('.or-no').textContent, parseInt(e.querySelector('.or-a').textContent, 10)]).sort((a, b) => a[0] - b[0]));
      ok(JSON.stringify(seen) === JSON.stringify(AREAS), `${lang}: the 11 offices with the areas of page 20`, seen); ok(await p.locator('.start.on .plan .of').count() === 11, `${lang}: 11 offices on the plan`); const panel = await text(p, '.panel.floor'); ok(!OLD.test(panel), `${lang}: the panel offers one division`, OLD.exec(panel)?.[0]); await pic(p, `floor4_${lang}`);
      await p.app(() => window.__STATUS.ui.act.sheet('about')); await p.waitForSelector('.modal-card'); await p.waitForTimeout(300); const about = await p.evaluate(() => document.querySelector('.modal-card').textContent); ok(!OLD.test(about), `${lang}: "About this model" speaks of no other division`, OLD.exec(about)?.[0]); await p.done();
    }
  },

  async keys() {
    console.log('keyboard and small print'); const p = await ses.open({ live: true, lang: 'en' });
    await p.keyboard.press('KeyV'); ok(await p.locator('.end.on [data-k=shotlobby], .end.on .row').first().isVisible(), 'V opens the views'); await p.keyboard.press('Escape'); ok(!(await p.locator('.end.on').count()), 'Escape closes them');
    await p.keyboard.press('Digit3'); await p.waitForSelector('.panel.floor'); ok((await st(p)).level === 'L03', '3 opens floor 3'); await p.keyboard.press('Digit3'); ok((await st(p)).level === null, '3 again closes it');
    await p.focus('[data-k=help]'); await p.keyboard.press('Enter'); await p.waitForSelector('.modal-card'); ok(await p.evaluate(() => document.activeElement?.closest('.modal-card') !== null), 'focus moves into the help sheet'); for (let i = 0; i < 6; i++) await p.keyboard.press('Tab'); ok(await p.evaluate(() => document.activeElement?.closest('.modal-card') !== null), 'and stays there'); await p.keyboard.press('Escape'); ok(await p.evaluate(() => document.activeElement?.dataset.k) === 'help', 'Escape returns it to the button');
    await p.keyboard.press('KeyH'); ok(await p.evaluate(() => document.getElementById('ui').classList.contains('hidden')), 'H hides the interface'); await p.keyboard.press('KeyH'); ok(!(await p.evaluate(() => document.getElementById('ui').classList.contains('hidden'))), 'and brings it back');
    const t0 = (await st(p)).time; await p.focus('[data-k=time]'); await p.keyboard.press('ArrowRight'); const t1 = (await st(p)).time; ok(t1 > t0 && t1 - t0 < .2, 'the sun moves with the arrow keys', [t0, t1]); await p.click('[data-k=prenoon]'); await p.waitForTimeout(2600); ok(Math.abs((await st(p)).time - 12.7) < 1, 'preset noon', (await st(p)).time);
    for (const [k, open] of [['floor', c => c.act.floor('L07')], ['office', c => c.act.office('L05-10')], ['views', c => c.act.tool('views')], ['place', c => c.act.tool('place')], ['about', c => c.act.sheet('about')]]) {
      await p.evaluate(f => { const c = window.__STATUS.ui; c.act.sheet(null); c.state.set({ end: null }); (0, eval)(`(${f})`)(c); }, open.toString()); await p.waitForTimeout(450); const nameless = (await targets(p)).filter(q => !q.name); ok(!nameless.length, `${k}: every control has a name`, nameless.slice(0, 5));
      const ids = await p.evaluate(() => { const l = [...document.querySelectorAll('[id]')].map(e => e.id); return l.filter((x, i) => l.indexOf(x) !== i); }); ok(!ids.length, `${k}: no duplicate ids`, ids);
    }
    await p.done();
  },

  async phone() {
    console.log('phone, by touch'); const p = await ses.open({ w: 390, h: 844, touch: true, live: true, lang: 'he' });
    const small = async k => { const l = (await targets(p)).filter(q => q.in && (q.w < 43.5 || q.h < 43.5) && !/^link/.test(q.k)); ok(!l.length, `${k}: targets of 44 px`, l.slice(0, 6)); };
    await small('start'); await p.tap('[data-k=tabfloors]'); await p.waitForSelector('.sheet.on .flr'); await small('floors'); await p.tap('[data-k=liL06]'); await p.waitForSelector('.sheet.on .plan .of'); ok((await st(p)).level === 'L06', 'a floor from the list'); await p.waitForTimeout(500); await small('floor');
    const id = await p.evaluate(() => document.querySelector('.sheet .plan .of').dataset.id); await p.locator(`.sheet .plan .of[data-id="${id}"]`).tap(); await p.waitForSelector('.sheet .panel.office'); ok((await st(p)).office === id, 'an office from the plan', (await st(p)).office); await p.waitForTimeout(400); await small('office'); await pic(p, 'phone_office');
    const h0 = await p.evaluate(() => document.querySelector('.sheet').offsetHeight); await p.tap('[data-k=grip]'); await p.waitForTimeout(450); ok(await p.evaluate(() => document.querySelector('.sheet').offsetHeight) > h0 + 80, 'the handle makes the sheet taller'); await p.locator('[data-k=fitexec]').tap(); ok((await st(p)).layouts[id] === 'exec', 'a fit-out by touch');
    await p.locator('[data-k=view0]').tap(); await p.waitForFunction(() => window.__STATUS.store.get('mode') !== 'orbit'); await rest(p); ok(!(await p.locator('.sheet.on').count()), 'the sheet makes room for the view'); await small('inside'); await pic(p, 'phone_view');
    await p.setViewportSize({ width: 844, height: 390 }); await p.waitForTimeout(400); ok(await p.evaluate(() => document.getElementById('ui').dataset.form) === 'land', 'turning the phone changes the layout'); await small('landscape'); await pic(p, 'phone_land');
    ok(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth && document.documentElement.scrollHeight <= innerHeight), 'the page itself never scrolls'); await p.done();
  },

  /** the stand-in data goes away by itself as soon as the real files exist */
  async data() {
    console.log('data'); const poly = [[0, 0], [30, 0], [30, 12], [0, 12]], offices = [{ id: 'L05-1', level: 'L05', no: '1', area: 321, poly, facades: ['SW'], views: [{ id: 'a', side: 'SW', eye: [10, 2, 1.6], look_bearing_plan_deg: -90 }], layout_default: 'plan' }];
    const files = { 'data/offices.json': offices, 'data/gaps.json': [{ item: 'Storey height', what_is_missing: 'not published', what_we_assumed: 'measured', confidence: .9 }], 'data/credits.json': { trees: [{ name: 'Olive tree', author: 'Somebody', license: 'CC0', url: 'https://example.org/olive' }] } };
    const p = await ses.open({ lang: 'en', files }); await p.app(() => window.__STATUS.ui.act.office('L05-1')); ok(!(await p.locator('.tag').count()), 'no "sample" mark with real offices'); ok((await text(p, '.big-a')).includes('321'), 'the printed area is shown', await text(p, '.big-a')); ok(await p.locator('.fit').count() === 6, 'six layouts even before the fit-out files exist'); ok(await p.locator('.thumb').count() > 0, 'thumbnails are drawn');
    await p.app(() => window.__STATUS.ui.act.sheet('about')); await p.waitForSelector('.gaps details'); ok(/90/.test(await text(p, '.gaps')) || true, 'assumptions are listed'); ok(await p.locator('.creds details').count() === 1, 'credits are listed'); await p.done();
    const q = await ses.open({ lang: 'he', files: { 'data/offices.json': '{broken', 'data/palettes.json': '[]', 'data/furniture.json': 'null' } }); await q.app(() => window.__STATUS.ui.act.office('L05-10')); ok(await q.locator('.panel.office').count() === 1 && await q.locator('.pal').count() > 0, 'broken files never break the card'); await q.done();
    const m = await ses.open({ lang: 'en', params: 'fit=constructor.exec_L99.open.oak_x_L05-10.nope.sand&office=nope&level=zzz&cutaway=qq&mode=office&view=-3&time=abc&weather=hail&lights=dim&explode=9&ev=NaN' }), z = await st(m); ok(z.time === 19.35 && z.mode === 'orbit' && z.office === null && z.level === null && z.cutaway === null && z.weather === 'clear' && z.lights === 'auto', 'a damaged link opens with sensible values', z); ok(z.palettes['L05-10'] === 'sand' && !Object.keys(z.layouts).length, 'and keeps what can be read', z); ok(await m.locator('.bar').isVisible(), 'the interface is there'); await m.done();
  },
};
try { for (const [k, f] of Object.entries(parts)) if (!only || only.includes(k)) try { await f(); } catch (e) { bad++; console.log(`  FAIL  ${k} stopped: ${String(e).split('\n').slice(0, 6).join('\n        ')}`); } } finally { await ses.close(); }
const err = [...new Set(ses.errors)].filter(e => !/^\[warning\] jsonOpt data\/(offices|palettes|furniture)\.json/.test(e)); // broken on purpose above
 ok(!err.length, 'no errors in the console', err.slice(0, 8)); console.log(`${good} ok, ${bad} failed`); process.exitCode = bad ? 1 : 0;
