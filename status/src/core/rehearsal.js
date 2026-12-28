// Phones: the first look from high up stopped Safari four times in a row for up to 0.8 s altogether, once per visit and at every hour; the same movement a second time ran without a single late picture (Mac with an M1, 27 December 2026).
// Drawing every model once into the corner of a pixel beforehand did not help, whole pictures from there do. So before the loading screen goes, a few are drawn from all around the house, quick and full ones (render/quick.js), and none of them
// gets to the canvas. After them the full programs of the opening view are made (since release 44): the first picture that a visitor sees is as good as the phone can draw it, and not only the one after half a minute.

/** where the eye goes: share of a turn from where it is, metres above the ground */ const PLACES = [[0, 42], [.25, 30], [.5, 42], [.75, 30]];

/** Generator, one step per picture: says before every one where the eye is and of which kind it is, and gives everything back at the end.
 *  from: three.js position of the camera; home: [x, z] of the middle of the house; stand([eye], [look at]) or stand(null); pair: render/quick.js; waiting(): how many things in the view still have no program; most: ms after which it stops wherever it is; best: ms that the full programs of the opening view may take after that, one second where they would not be ready then; rest: ms that those already begun may take */
export function* rehearsal({ from, home, stand, pair, waiting = () => 0, most = 3000, best = 1500, rest = 1500, clock = () => performance.now() }) {
  const dx = from.x - home[0], dz = from.z - home[1], r = Math.max(50, Math.min(140, Math.hypot(dx, dz))), a = Math.atan2(dz, dx), t0 = clock(), late = () => clock() - t0 > most;
  for (const [turn, h] of PLACES) {
    const b = a + turn * 2 * Math.PI, show = kind => { pair.part = kind; return kind; }; if (late()) break; stand([home[0] + Math.cos(b) * r, h, home[1] + Math.sin(b) * r], [home[0], h * .55, home[1]]);
    yield show('quick'); yield show('quick'); /* what stands in the view (render/instancer.js) is known one picture later */ while (waiting() > 0 && !late()) yield show('quick'); if (!pair.short) yield show('full'); // a visit that begins with quick pictures alone has no others yet
  }
  stand(null); if (pair.short && !pair.stays) { const t1 = clock(), soon = (all, left, t) => t < 1000 || t + left * t / Math.max(.5, all - left) < best * 1.3 /* a new phone makes them from nothing: that takes longer than anybody likes to wait in front of a picture that stands still */; let all = 0, left = 0; pair.early = true; pair.part = 'quick'; do { yield 'quick'; left = pair.stats.left; all = Math.max(all, left); } while (left > 0 && clock() - t1 < best && soon(all, left, clock() - t1));
    pair.ends = true; const t2 = clock(); while (pair.making && clock() - t2 < rest) yield 'quick'; pair.ends = false; } // what is under way comes to its end first: the first movement of a visit had 35 instead of 45 pictures a second as long as the browser was still making programs behind it
  pair.part = ''; yield ''; yield ''; // the real view again, and once more: with everything that stands in it
}
