// Observable app state. store.get('time'), store.set({time: 19}), store.on('time', fn), store.on('*', fn)
export function createStore(initial) {
  const s = { ...initial }, subs = new Map();
  const emit = (k, v, old) => { for (const f of subs.get(k) || []) f(v, old, k); for (const f of subs.get('*') || []) f(k, v, old); };
  return {
    get: k => (k === undefined ? s : s[k]),
    set(patch) { const ch = []; for (const [k, v] of Object.entries(patch)) if (s[k] !== v) { ch.push([k, v, s[k]]); s[k] = v; } for (const c of ch) emit(...c); return ch.length > 0; },
    /** tells everybody who listens to `k` that something behind it has changed */ touch: k => emit(k, s[k], s[k]),
    /** merge into an object-valued key, e.g. store.merge('layouts', {'L05-3':'open'}) */
    merge(k, patch) { this.set({ [k]: { ...s[k], ...patch } }); },
    on(k, f, now = false) { if (!subs.has(k)) subs.set(k, new Set()); subs.get(k).add(f); if (now) f(s[k], undefined, k); return () => subs.get(k).delete(f); },
  };
}
export const DEFAULTS = {
  time: 19.35,          // local hours; the sun date is fixed (21 April)
  level: null,          // 'L05' = floor explorer focus
  office: null,         // 'L05-03'
  layouts: {}, palettes: {}, // officeId -> layout / palette id (missing = default)
  mode: 'orbit',        // orbit | walk | office | tour | photo
  cutaway: null,        // level id above which everything is hidden (null = off)
  explode: 0,           // 0..1
  lights: 'auto',       // auto | on | off
  weather: 'clear',     // clear | clouds | wet
  people: true,         // figures on the plaza, in the cafe, in some offices (src/world/people.js)
  quality: 'auto', lang: 'he', ev: 0,
  rays: 'auto',         // live ray tracing: auto (density follows the graphics card, 60 pictures a second) | dense (as many rays as 30 pictures a second allow) | off
  paths: 'off',         // path tracing on the graphics card when the view rests (src/gpu): auto (computers that are fast enough) | off
};
