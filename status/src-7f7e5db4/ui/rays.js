// Live ray tracing as the interface shows it: is it at work, and the quiet line while the picture of a resting view gets better. The numbers come from
// ctx.rtfx (src/render/rtfx.js): { enabled, settings, stats: { rate, perPixel, collected, mraysPerSecond, raysPerFrame } }. The module, or single numbers, may be missing.
import { h } from './dom.js';
import { t, num } from './i18n.js';

export const RAYS = ['auto', 'dense', 'off'];
/** rays per pixel after which the picture of a resting view is finished */
const FULL = 512;

/** the numbers of the module; null while it is missing or switched off */
export const rayStats = ctx => { const r = ctx.rtfx; return r?.stats && r.enabled !== false && ctx.store.get('rays') !== 'off' ? r.stats : null; };

/** rays per pixel that the picture of a resting view is made of: the module counts on for ever, but its average holds only so many */
export const gathered = ctx => { const n = rayStats(ctx)?.collected, top = ctx.rtfx?.settings?.average?.[1]; return Number.isFinite(n) ? Math.min(n, top > 0 ? top : n) : undefined; };

/** keeps ui.traced up to date: are rays at work? To be called about twice a second. Seen once is enough; another quality has to show it again, and gets a
 *  moment for it (shaders are built anew). `rate` is the surest sign: the others may be 0 in a picture without mirrors, or left over from before. The automatic
 *  quality may leave the rays out for a while: only after 20 seconds without them wet weather goes (index.js) */
export function rayWatch({ ctx, ui }) {
  let seen = false, gap = 0, tier = null;
  return () => {
    const q = rayStats(ctx), now = ctx.quality?.name, n = q && (q.rate ?? q.perPixel ?? q.collected), climbs = !!ctx.ladder?.on, wait = climbs && ctx.store.get('quality') === 'auto' ? 40 : 6; if (!q || now !== tier) { seen = false; gap = 0; } tier = now;
    if (q && (n === undefined || n > 0)) { seen = true; gap = 0; } else if (++gap >= 40 && climbs) seen = false;
    const on = seen || (!!q && gap < wait && ui.get('traced')); if (on !== ui.get('traced')) ui.set({ traced: on });
  };
}

/** thin bar and "128 rays per pixel" at the lower edge of the picture. Fades when the picture is finished, goes at once when the view moves */
export function raysLine({ ctx, store }) {
  const text = h('span'), el = h('div.gather', { 'aria-hidden': 'true' }, text, h('i')); let last = 0, still = 0, told = 1;
  return { el, update(dt) {
    const v = store.get('mode') === 'photo' ? 0 : Math.min(FULL, +rayStats(ctx)?.collected || 0); still = v > last ? 0 : still + dt; told += dt;
    if (v !== last) el.style.setProperty('--p', v / FULL);
    if (v >= 2 && v !== last && (told > .4 || v === FULL)) { told = 0; text.textContent = t('rays.now', { n: num(v) }); } // calm: the bar runs, the number steps
    el.classList.toggle('on', v >= 2 && v < FULL && still < 1.5); el.classList.toggle('done', v === FULL); last = v;
  } };
}

/** plain name of the graphics card out of what browsers tell, e.g. "ANGLE (NVIDIA, NVIDIA GeForce RTX 3060 (0x00002504) Direct3D11 vs_5_0 ps_5_0, D3D11)" -> "NVIDIA GeForce RTX 3060".
 *  '' = the browser keeps it to itself, 'soft' = no graphics card is used */
export function plainCard(raw) {
  let s = String(raw ?? '').replace(/,? or similar$/i, '').replace(/\((?:R|TM|C)\)|[®™©]/gi, ' ').trim(); if (/swiftshader|llvmpipe|softpipe|software|basic render/i.test(s)) return 'soft';
  s = s.replace(/^ANGLE \((.*)\).*$/i, '$1').replace(/^(.*?)Vulkan [\d.]+ \((.*)\)(?:,[^)]*)?$/i, '$1$2').replace(/ANGLE Metal Renderer:\s*/i, '');
  for (let was = ''; was !== s;) { was = s; s = s.replace(/\([^()]*\)/g, ' '); } // details in brackets, one inside the other
  const l = s.split(',').map(x => x.replace(/^\s*(?:Mesa\s+)?(?:DRI\s+)?/i, '').replace(/\s*(?:\/(?:PCIe|SSE|AGP)|Direct3D|D3D\d|OpenGL|Vulkan|Metal|vs_\d|on Vulkan).*$/i, '').replace(/\s+/g, ' ').trim()), name = l.length > 1 && l[1] ? l[1] : l[0];
  return /^(?:webkit|mozilla|google|angle|unknown|generic|null)\b/i.test(name) ? '' : name.slice(0, 48);
}
/** the same for the running page */
export function cardOf(renderer) {
  try { const gl = renderer.getContext(), e = gl.getExtension('WEBGL_debug_renderer_info'); return plainCard(gl.getParameter(e ? e.UNMASKED_RENDERER_WEBGL : gl.RENDERER)); } catch { return ''; }
}
