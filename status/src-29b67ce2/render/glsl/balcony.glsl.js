// Light of the lamps in the soffits of the balconies and over the terrace of floor 1. The model shows them as discs with the soft glow of a recessed lens (bld_facade_typ.glb, bld_facade_L01.glb, bld_exterior.glb);
// this is what they throw on deck, end walls, frames, plants and seats: 740 lm each, half intensity at 37 degrees, the same lamp the light program uses for the rooms behind (engine/crates/rt-bake, balcony_lamps).
// Things standing on deck and tables shade it lamp by lamp (deckShade, needs topHeight() and DECK_SHADE; mirror images do without); on phones and for the light thrown back they take their share in uber_light.glsl.js (floorShade, standingShade). loc: position in the storey (three.js axes, y above its floor), lv: storey, n: normal.
// The rows stand in building.json (light.balconies), the storeys that have one and where the tenant has it on in the evening as bits: some are lit and some are not, as in the brochure. No rows: no light.
import { HOUSE, ROWS } from './house.glsl.js';
export const BALCONY = /* glsl */`${HOUSE}
uniform vec4 uDeckRow[${ROWS}]; // first lamp, step to the next one (plan, m)
uniform vec4 uDeckOut[${ROWS}]; // towards the open air (plan) · from where to where the deck reaches in that direction
uniform vec4 uDeckBox[${ROWS}]; // … and across it · how many lamps, height above the floor
uniform vec4 uDeckOn[${ROWS}];  // storeys that have this row, storeys where it is on
/** which row of lamps a place belongs to (-1: none). q: plan (m), lv: storey, side: towards the open air */
int balconyRow(vec2 q, int lv, out vec2 side) {
  side = vec2(0., -1.); if (lv < 0) return -1; vec4 o, b; float d, t;
${Array.from({ length: ROWS }, (_, i) => `  if ((int(uDeckOn[${i}].x) >> lv & 1) == 1) { o = uDeckOut[${i}]; b = uDeckBox[${i}]; d = dot(q, o.xy); t = dot(q, vec2(-o.y, o.x)); if (d > o.z && d < o.w && t > b.x && t < b.y) { side = o.xy; return ${i}; } }`).join('\n') /* a loop costs phones more */}
  return -1;
}
/** the tenant switches them */
bool balconyOn(int r, int lv) { return (int(uDeckOn[r].y) >> lv & 1) == 1; }
/** share of the lamp disc at this place that glows. loc.y is below the floor: the disc sits in the slab of the storey above */
float balconyDisc(vec3 loc, int lv) { vec2 s; if (loc.y < -.05) lv -= 1; int r = balconyRow(vec2(loc.x, -loc.z), lv, s); return r < 0 || balconyOn(r, lv) ? 1. : 0.; }
#ifdef DECK_SHADE
/** share of a lamp that gets past tables, seats and plants to the deck or a seat: the ray towards it asks the top-view heights (topHeight) at the level of table tops, where taller things count too, and at the level of seats */
float deckShade(vec3 loc, vec3 l, int lv) {
  vec2 g = vec2(l.x, -l.y) / max(l.z, .2); float s = 1.;
  if (loc.y < .66) s -= smoothstep(.45, .68, topHeight(loc.xz + g * (.735 - loc.y), uFurnXf, lv, .04));
  if (loc.y < .38) { float h = topHeight(loc.xz + g * (.45 - loc.y), uFurnXf, lv, .04); s = min(s, 1. - smoothstep(.34, .42, h) * (1. - smoothstep(.5, .56, h))); }
  return s;
}
#endif
/** illuminance (klx) with the evening lamps on */
vec3 balconyLight(vec3 loc, int lv, vec3 n) {
  if (loc.y < -.05 && n.y < -.5) { loc.y += uHouseRise.y; lv -= 1; } // a soffit is part of the slab of the storey above
  if (loc.y > uHouseRise.y - .1 || loc.y < -.05) return vec3(0.);
  vec2 q = vec2(loc.x, -loc.z), side; int r = balconyRow(q, lv, side); if (r < 0) return vec3(0.);
  vec4 w = uDeckRow[r]; vec2 k = uDeckBox[r].zw; vec3 m = vec3(n.x, -n.z, n.y); float at = floor(clamp(dot(q - w.xy, w.zw) / dot(w.zw, w.zw), 0., k.x - 1.) + .5), up = k.y - loc.y, e = 0.;
  bool on = balconyOn(r, lv); if (on && up > .02) for (int i = -2; i <= 2; i++) { float j = at + float(i); if (j < 0. || j > k.x - 1.) continue; vec3 l = vec3(w.xy + w.zw * j - q, up); float d = dot(l, l) + .004; l *= inversesqrt(d); float c = l.z * l.z * l.z * max(dot(m, l), 0.) / d;
    #ifdef DECK_SHADE
    if (m.z > .3 && c > 1e-3) c *= deckShade(loc, l, lv);
    #endif
    e += c; }
  float back = (on ? .022 + .03 * max(-m.z, 0.) : .006) * (1. - smoothstep(.2, .7, dot(m.xy, side))); // thrown back by deck, walls and soffit; on the soffit also what comes out of the lit rooms, the only light of a balcony whose lamps are off
  return vec3(1.473, .919, .405) * (.471 * e + back); // colour of the lens with the luminance 1, 471 cd on the axis
}
`;
