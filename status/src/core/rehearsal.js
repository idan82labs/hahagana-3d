// Phones: the first look from high up stopped Safari four times in a row for up to 0.8 s altogether, once per visit and at every hour; the same movement a second time ran without a single late picture (Mac with an M1, 27 December 2026).
// Drawing every model once into the corner of a pixel beforehand did not help, whole pictures from there do. So before the loading screen goes, a few are drawn from all around the house, quick and full ones (render/quick.js), and none of them
// gets to the canvas.

/** where the eye goes: share of a turn from where it is, metres above the ground */ const PLACES = [[0, 42], [.25, 30], [.5, 42], [.75, 30]];
/** two of each quick one: what stands in the view (render/instancer.js) is known one picture later */ const KINDS = ['quick', 'quick', 'full'];

/** Generator, one step per picture: says before every one where the eye is and of which kind it is, and gives everything back at the end.
 *  from: three.js position of the camera; home: [x, z] of the middle of the house; stand([eye], [look at]) or stand(null); pair: render/quick.js; most: ms after which it stops wherever it is */
export function* rehearsal({ from, home, stand, pair, most = 2500, clock = () => performance.now() }) {
  const dx = from.x - home[0], dz = from.z - home[1], r = Math.max(50, Math.min(140, Math.hypot(dx, dz))), a = Math.atan2(dz, dx), t0 = clock();
  for (const [turn, h] of PLACES) for (const kind of KINDS) {
    if (clock() - t0 > most) break; const b = a + turn * 2 * Math.PI; stand([home[0] + Math.cos(b) * r, h, home[1] + Math.sin(b) * r], [home[0], h * .55, home[1]]); pair.part = kind; yield kind;
  }
  stand(null); pair.part = ''; yield ''; yield ''; // the real view again, and once more: with everything that stands in it
}
