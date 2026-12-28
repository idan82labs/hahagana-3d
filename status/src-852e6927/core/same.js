// Lists of uniforms go to the graphics card only when something in them is new.
// three.js compares single numbers, vectors and matrices with what the program has got already. Lists (the light of the sky, the storeys, the lamps of the front …) it sends again with every change of material, about a dozen of them, some hundred times a picture, and they are the same
// nearly every time. In Safari each call is written down, goes to another process and is read there, and one new number makes that process copy all numbers of the program again before the next draw.
/** the lists that three.js sends: place in the program, then the numbers (matrices: a flag between them) */ const LISTS = { uniform1fv: 1, uniform2fv: 1, uniform3fv: 1, uniform4fv: 1, uniform1iv: 1, uniform2iv: 1, uniform3iv: 1, uniform4iv: 1, uniformMatrix4fv: 2 };
/** gl: the context. A place belongs to one program and is asked for once (WebGLUniforms), so what it has got is remembered on the place itself; after a lost context there are new places. → { sent, kept } calls */
export function same(gl) {
  const stats = { sent: 0, kept: 0 };
  for (const [name, at] of Object.entries(LISTS)) {
    const send = gl[name]; if (typeof send !== 'function') continue;
    gl[name] = function (place, a, b) {
      const v = at === 1 ? a : b, n = v?.length; if (!place || !n || arguments.length !== at + 1 || at === 2 && n === 16) return send.apply(gl, arguments); // one matrix is compared by three.js itself
      let was = place.__was, i = 0; if (was?.length === n) { while (i < n && was[i] === v[i]) i++; if (i === n) { stats.kept++; return; } } else was = place.__was = new Float64Array(n);
      for (; i < n; i++) was[i] = v[i]; stats.sent++; return at === 1 ? send.call(gl, place, a) : send.call(gl, place, a, b);
    };
  }
  return stats;
}
