// What a storey is called where there is room for a few letters only: the lift, the floor strip, the number of an office. Pure.
/** number of a storey: 0 = ground floor, 1, 2 … above, -1, -2 … below it. An id like L07 or B2 says it, else its place in the list */
export function numberOf(d, house) { const m = /^([A-Z]+)0*(\d+)$/.exec(d.id); return m && d.role !== 'ground' && (m[1] === 'L' || d.role === 'basement') ? +m[2] * (d.role === 'basement' ? -1 : 1) : d.i - Math.max(0, house?.at.ground ?? 0); }
/** in Hebrew text the minus of -1 would stand behind the number: marks of direction keep it before it */ const below = (n, he) => (he && n < 0 ? `\u2066${n}\u2069` : String(n));
/** short name: `no` of levels.json, else ground / roof / the number */
export const shortName = (d, he, house) => (d.no !== undefined && d.no !== null ? String(d.no) : d.role === 'ground' ? (he ? 'קרקע' : 'G') : d.role === 'roof' ? (he ? 'גג' : 'Roof') : below(numberOf(d, house), he));
