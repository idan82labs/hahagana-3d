// Pointer, wheel and keyboard → gestures. One finger / left button = primary, two fingers / right button / Shift = pan, pinch and wheel = zoom.
// Handlers: down(kind), move(kind,dx,dy,p), up(kind,vx,vy), pinch({scale,dx,dy,twist,x,y}), wheel({dy,dx,x,y,pinch}), click(x,y,type), dbl(x,y), hover(x,y)|hover(null),
// role(p) → 'stick' | 'look' | null (walk mode on touch screens), stick(x,y), key(code,event) → true when consumed.
const TYPING = 'input:not([type=button]):not([type=checkbox]):not([type=radio]), textarea, select, [contenteditable=""], [contenteditable=true], [role=slider], [role=listbox], [role=menu], [role=radiogroup], [role=tablist], dialog[open]';
const NAV = new Set(['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'KeyW', 'KeyA', 'KeyS', 'KeyD', 'KeyQ', 'KeyE', 'PageUp', 'PageDown', 'Equal', 'Minus', 'NumpadAdd', 'NumpadSubtract', 'Home', 'ShiftLeft', 'ShiftRight']);
export function createInput(el, h) {
  const P = new Map(), keys = new Set(), off = [], on = (t, k, f, o) => { t.addEventListener(k, f, o); off.push(() => t.removeEventListener(k, f, o)); }; let tap = null, two = null, last = performance.now(), hoverAt = null, multi = false;
  const kindOf = p => p.role || (p.button === 2 || p.button === 1 || p.mod ? 'pan' : 'main'), live = () => [...P.values()].filter(p => !p.role), typing = e => e.target?.closest?.(TYPING);
  const touch2 = () => { const [a, b] = live(); return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, d: Math.hypot(a.x - b.x, a.y - b.y) || 1, a: Math.atan2(b.y - a.y, b.x - a.x) }; }, seen = () => { last = performance.now(); };
  on(el, 'pointerdown', e => {
    if (e.pointerType === 'mouse' && P.size) return; seen(); try { el.setPointerCapture(e.pointerId); } catch { /* synthetic events */ } if (document.activeElement && document.activeElement !== el && document.activeElement !== document.body) document.activeElement.blur?.(); el.focus?.({ preventScroll: true });
    const p = { id: e.pointerId, x: e.clientX, y: e.clientY, x0: e.clientX, y0: e.clientY, t0: e.timeStamp, t: e.timeStamp, vx: 0, vy: 0, far: 0, type: e.pointerType, button: e.button, mod: e.shiftKey || e.ctrlKey || e.metaKey, role: null };
    p.role = h.role?.(p) || null; P.set(p.id, p); const n = live().length; if (n === 1) { multi = false; h.down?.(kindOf(p), p); } else if (n === 2) { multi = true; two = touch2(); }
  });
  on(el, 'pointermove', e => {
    const p = P.get(e.pointerId); if (!p) { if (e.pointerType !== 'touch') hoverAt = [e.clientX, e.clientY]; return; }
    if (e.pointerType === 'mouse' && e.buttons === 0) return end(e); // the release happened outside the window
    seen(); const dx = e.clientX - p.x, dy = e.clientY - p.y, dt = Math.max(1, e.timeStamp - p.t); if (!dx && !dy) return; p.x = e.clientX; p.y = e.clientY; p.t = e.timeStamp; p.far = Math.max(p.far, Math.hypot(p.x - p.x0, p.y - p.y0)); const k = Math.min(1, dt / 45); p.vx += (dx / dt - p.vx) * k; p.vy += (dy / dt - p.vy) * k;
    if (p.role === 'stick') return h.stick?.(p.x - p.x0, p.y - p.y0, p); const L = live();
    if (L.length >= 2 && !p.role) { const q = touch2(); let w = q.a - two.a; w = Math.atan2(Math.sin(w), Math.cos(w)); h.pinch?.({ scale: q.d / two.d, dx: q.x - two.x, dy: q.y - two.y, twist: w, x: q.x, y: q.y }); two = q; } else h.move?.(kindOf(p), dx, dy, p);
  });
  const end = e => {
    const p = P.get(e.pointerId); if (!p) return; seen(); P.delete(p.id); try { el.releasePointerCapture(p.id); } catch { /* already gone */ } if (p.role === 'stick') return h.stick?.(0, 0, null);
    const L = live(); if (L.length === 1) { two = null; Object.assign(L[0], { vx: 0, vy: 0 }); return; } if (L.length) return; const slow = e.timeStamp - p.t > 70, lim = p.type === 'mouse' ? 5 : 12;
    if (e.type !== 'pointercancel' && !multi && p.far < lim && e.timeStamp - p.t0 < 500 && p.button === 0) {
      h.up?.(kindOf(p), 0, 0, p); if (tap && e.timeStamp - tap.t < 330 && Math.hypot(p.x - tap.x, p.y - tap.y) < 24) { tap = null; h.dbl?.(p.x, p.y, p.type); } else { tap = { x: p.x, y: p.y, t: e.timeStamp }; h.click?.(p.x, p.y, p.type, p); }
    } else h.up?.(kindOf(p), slow || multi ? 0 : p.vx * 1000, slow || multi ? 0 : p.vy * 1000, p);
  };
  on(el, 'pointerup', end); on(el, 'pointercancel', end); on(el, 'lostpointercapture', e => { if (P.has(e.pointerId)) end(e); }); on(el, 'pointerleave', () => { hoverAt = 'out'; }); on(el, 'contextmenu', e => e.preventDefault());
  on(el, 'wheel', e => { e.preventDefault(); seen(); const m = e.deltaMode === 1 ? 32 : e.deltaMode === 2 ? 400 : 1, c = v => Math.max(-240, Math.min(240, v * m)); h.wheel?.({ dy: c(e.shiftKey && !e.deltaY ? 0 : e.deltaY), dx: c(e.deltaX), x: e.clientX, y: e.clientY, pinch: e.ctrlKey }); }, { passive: false });
  for (const g of ['gesturestart', 'gesturechange']) on(el, g, e => e.preventDefault());
  on(window, 'keydown', e => { if (e.altKey || ((e.ctrlKey || e.metaKey) && e.code !== 'ShiftLeft') || e.defaultPrevented || typing(e)) return; if (!e.repeat && h.key?.(e.code, e)) { seen(); e.preventDefault(); return; } if (NAV.has(e.code)) { if (!keys.has(e.code)) h.keydown?.(e.code); keys.add(e.code); if (!e.code.startsWith('Shift')) { seen(); e.preventDefault(); } } });
  on(window, 'keyup', e => { keys.delete(e.code); }); const clear = () => keys.clear(); on(window, 'blur', clear); on(document, 'visibilitychange', clear);
  on(document, 'mousemove', e => { if (document.pointerLockElement === el && (e.movementX || e.movementY)) { seen(); h.look?.(e.movementX, e.movementY); } }); on(document, 'pointerlockchange', () => h.lock?.(document.pointerLockElement === el));
  const k = c => (keys.has(c) ? 1 : 0);
  return {
    keys, get busy() { return P.size > 0; }, get idle() { return (performance.now() - last) / 1000; }, poke: seen,
    /** hover position once per frame (or null when unchanged, 'out' when the pointer left) */
    takeHover() { const q = hoverAt; hoverAt = null; return q; },
    /** arrows / WASD / QE / ± as axes */
    axes() { return { ax: k('ArrowRight') - k('ArrowLeft'), ay: k('ArrowUp') - k('ArrowDown'), wx: k('KeyD') - k('KeyA'), wy: k('KeyW') - k('KeyS'), q: k('KeyE') - k('KeyQ'), z: Math.max(k('Equal'), k('NumpadAdd'), k('PageUp')) - Math.max(k('Minus'), k('NumpadSubtract'), k('PageDown')), run: k('ShiftLeft') || k('ShiftRight') }; },
    dispose() { off.forEach(f => f()); P.clear(); keys.clear(); },
  };
}
