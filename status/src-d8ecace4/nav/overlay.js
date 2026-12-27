// The little DOM that navigation needs: a veil for hard cuts, the ring that shows where a click walks to, the touch joystick, and a plain list
// of floors in front of a lift (only when the interface does not show its own, see event 'elevator').
const css = `#nav-layer{position:fixed;inset:0;pointer-events:none;overflow:hidden;z-index:1;font:inherit}
#nav-layer .veil{position:absolute;inset:0;background:#0c0e11;opacity:0;transition:opacity .28s ease}
#nav-layer svg{position:absolute;inset:0;width:100%;height:100%}#nav-layer path{fill:rgba(255,255,255,.16);stroke:#fff;stroke-width:2;filter:drop-shadow(0 0 3px rgba(0,0,0,.45));opacity:0;transition:opacity .16s}#nav-layer path.on{opacity:.92}
#nav-layer .stick{position:absolute;width:116px;height:116px;margin:-58px;border-radius:50%;border:2px solid rgba(255,255,255,.55);background:rgba(12,14,17,.22);opacity:0;transition:opacity .2s}#nav-layer .stick.on{opacity:1}#nav-layer .stick.hint{opacity:.5}
#nav-layer .stick i{position:absolute;left:50%;top:50%;width:48px;height:48px;margin:-24px;border-radius:50%;background:rgba(255,255,255,.85);box-shadow:0 1px 6px rgba(0,0,0,.4)}
#nav-layer .lift{position:absolute;left:50%;bottom:max(96px,env(safe-area-inset-bottom));transform:translateX(-50%);max-width:min(92vw,420px);pointer-events:auto;background:rgba(18,21,25,.9);color:#fff;border-radius:14px;padding:12px 14px 14px;box-shadow:0 8px 30px rgba(0,0,0,.35)}
#nav-layer .lift p{margin:0 0 8px;font-size:15px;font-weight:600}#nav-layer .lift div{display:flex;flex-wrap:wrap;gap:6px}
#nav-layer .lift button{min-width:44px;height:44px;padding:0 12px;border:1px solid rgba(255,255,255,.28);border-radius:10px;background:transparent;color:inherit;font:inherit;font-size:16px;cursor:pointer}#nav-layer .lift button:hover,#nav-layer .lift button:focus-visible{background:rgba(255,255,255,.16);outline:2px solid #fff;outline-offset:1px}#nav-layer .lift button[aria-current=true]{background:#fff;color:#14171b}
@media (prefers-reduced-motion:reduce){#nav-layer .veil,#nav-layer path,#nav-layer .stick{transition-duration:.01s}}`;
export function createOverlay(ctx) {
  const mk = (t, c, p) => { const e = document.createElement(t); if (c) e.className = c; p?.append(e); return e; }, root = mk('div'); root.id = 'nav-layer'; root.append(Object.assign(document.createElement('style'), { textContent: css })); ctx.canvas.after(root);
  const veil = mk('div', 'veil', root), NS = 'http://www.w3.org/2000/svg', svg = document.createElementNS(NS, 'svg'), path = document.createElementNS(NS, 'path'); svg.setAttribute('aria-hidden', 'true'); svg.append(path); root.insertBefore(svg, veil); const stick = mk('div', 'stick'), knob = mk('i', '', stick); stick.setAttribute('aria-hidden', 'true'); if (ctx.ui) root.insertBefore(stick, veil); let panel = null, last = '';
  const wait = ms => new Promise(r => setTimeout(r, ms));
  return {
    root, get dark() { return +veil.style.opacity > 0; },
    async veil(on, ms = 280) { veil.style.transitionDuration = `${ms}ms`; veil.style.opacity = on ? 1 : 0; await wait(ms); },
    /** outline of the floor ring: window points or null */
    ring(P) { const d = P && ctx.ui ? `M${P.map(p => `${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join('L')}Z` : ''; if (d) path.setAttribute('d', d); if (!!d !== !!last) path.classList.toggle('on', !!d); last = d; },
    stick(x, y, kx = 0, ky = 0) { stick.classList.toggle('on', x !== null); if (x === null) return; stick.style.left = `${x}px`; stick.style.top = `${y}px`; knob.style.transform = `translate(${kx}px,${ky}px)`; stick.classList.remove('hint'); },
    stickHint(on) { stick.classList.toggle('hint', on); if (on) { stick.style.left = '92px'; stick.style.top = `${innerHeight - 200}px`; knob.style.transform = ''; } },
    /** floors: [{id, name_he, name_en}] or null */
    lift(floors, now, go) {
      panel?.remove(); panel = null; if (!floors || !ctx.ui) return; const he = ctx.store.get('lang') !== 'en'; panel = mk('div', 'lift'); panel.dir = he ? 'rtl' : 'ltr'; panel.setAttribute('role', 'group'); panel.setAttribute('aria-label', he ? 'מעלית' : 'Elevator'); mk('p', '', panel).textContent = he ? 'מעלית: לאיזו קומה?' : 'Elevator: which floor?'; const row = mk('div', '', panel);
      for (const f of floors) { const b = mk('button', '', row), n = +f.id.slice(1); b.type = 'button'; b.textContent = f.id === 'L00' ? (he ? 'קרקע' : 'G') : f.id === 'L11' ? (he ? 'גג' : 'Roof') : String(n); b.setAttribute('aria-label', (he ? f.name_he : f.name_en) || f.id); if (f.id === now) b.setAttribute('aria-current', 'true'); b.onclick = () => go(f.id); } root.append(panel);
    },
    dispose() { root.remove(); },
  };
}
