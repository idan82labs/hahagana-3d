// Phones and Safari: a page can order pictures faster than the graphics card draws them, and nobody holds it up. The orders pile up on the other side, every touch is answered seconds later, to core/climb.js a slow phone looks fast, and the first
// question that needs an answer from the card (render/exposure.js asks for the light a few times a second) waits until all of them are drawn: up to 30 s in Chromium with software graphics. After 15 s Safari would take the 3D view away. (On GitHub's Macs nothing piled up in Safari, with or without this: it is a precaution.)
// So marks (fences) go along with the pictures, and the next one is only ordered when the card has come near enough. Other browsers on computers hold their pages up themselves. ?pace=0 | 1 for tests
const STUCK = 10e3 /* ms: a mark that does not come back must not stop the picture for good; one more picture for a card that is only busy would be worse */;

/** gl: WebGL 2, most: pictures that may be under way, few: the same once they come slowly */
export function createPace(gl, most = 4, few = 2) {
  const marks = []; let slow = false, since = 0; // [number of the picture, fence]
  const self = {
    /** pictures that were ordered */ count: 0,
    /** before a frame. slowly: the last ones took long → false: leave this one out, the card is busy with those before */
    free(slowly = false) {
      slow = slowly; const i = marks.findLastIndex(m => m[0] <= self.count + 1 - (slow ? few : most)); if (i < 0) return true; const now = performance.now(); since ||= now;
      if (gl.clientWaitSync(marks[i][1], 0, 0) === gl.TIMEOUT_EXPIRED && now - since < STUCK) return false; since = 0; for (const m of marks.splice(0, i + 1)) gl.deleteSync(m[1]); return true; },
    /** after a frame. On a fast card every second one gets a mark: a question costs a little, too */
    sent() { if (++self.count % 2 && !slow) return; const f = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0); if (f) marks.push([self.count, f]); },
  };
  return self;
}
