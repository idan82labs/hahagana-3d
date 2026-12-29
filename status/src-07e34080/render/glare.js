// Phones with one pass (direct.js, quick.js): the light that a lens scatters around lamps, light lines, signals and signs. The computer version takes it from its picture with 16 bits per colour (bloom.js); here that light never leaves the chip.
// So every opaque surface leaves a number in the fourth channel of the picture, which nothing else needs: how much of its light would be scattered. Whatever is drawn over it, a pane or a railing, weakens the number like the light itself.
//   0        nothing                           LEAF     the edge of a leaf or a hole in cloth: quick.js does not smooth it (one sample per pixel)
//   FROM … 1 scattered light, 0 … MOST times what is white on the screen
// Two small passes and one row of mipmaps, whatever the size of the picture is: a sixteenth of the pixels gathers all of them, so a line of light thinner than a pixel keeps its power; then five coarser sizes of it are added up, each enlarged with a soft curve.
import * as THREE from 'three';

export const LEAF = 4 / 255, FROM = 6 / 255, MOST = 4;
/** share of a lamp's light that is scattered; exposed light from which on a surface counts, and counts fully; above `cap` the glow grows slowly: a bare lamp glows, it does not flood the picture. As in bloom.js, without the hundredth that every pixel loses there */
const SHARE = [.11 /* in the open */, .06 /* in a room: lamps are near and large */], RAMP = [1.2, 9], CAP = 14, FALL = [.74, .66] /* light of each size against the one before it */, LEVELS = 6;

/** for the surfaces (direct.js). uShowGlare: x share, 0 = nobody asks; exposed: light times exposure */
export const GLARE = /* glsl */`uniform float uShowGlare;
float showGlare(vec3 exposed) { float m = max(exposed.r, max(exposed.g, exposed.b)); if (uShowGlare <= 0. || m < ${RAMP[0].toFixed(1)}) return 0.; float l = dot(exposed, vec3(.2126, .7152, .0722)), k = l / ${CAP.toFixed(1)};
  float g = uShowGlare * smoothstep(${RAMP[0].toFixed(1)}, ${RAMP[1].toFixed(1)}, m) * (k > 1. ? l * pow(k, -.65) : l) / ${MOST.toFixed(1)}; return ${FROM.toFixed(5)} + ${(1 - FROM).toFixed(5)} * min(g, 1.); }`;
/** the same for lamps that are drawn as lines (rails.js): c = exposed light, linear red, green and blue */
export const glareOf = (c, share) => { const m = Math.max(...c); if (share <= 0 || m < RAMP[0]) return 0; const l = .2126 * c[0] + .7152 * c[1] + .0722 * c[2], k = l / CAP, t = Math.min(1, (m - RAMP[0]) / (RAMP[1] - RAMP[0])); return FROM + (1 - FROM) * Math.min(1, share * t * t * (3 - 2 * t) * (k > 1 ? l * k ** -.65 : l) / MOST); };
/** inside: 0 in the open … 1 in a room; high: 1 = the sun stands high. Nothing glows by day except in rooms */
export const strength = (inside, high) => { const k = Math.max(inside, 1 - high); return k > .04 ? k : 0; };
/** of the frame that is being drawn: direct.js writes it, quick.js reads it */ export const glow = { strength: 0, inside: 0 };
export const share = inside => SHARE[0] + (SHARE[1] - SHARE[0]) * inside;

/** for the way to the canvas (quick.js): adds the glow to a colour of the screen. The tone curve of grade.js cannot be turned round; b (1 + e) / (x + b) is within .03 of it for greys and can: back to light, the glow on top, and to the screen again */
export const GLOW = /* glsl */`uniform sampler2D uGlare; uniform float uGlow;
vec3 glowing(vec3 c, vec2 uv) { vec3 g = textureLod(uGlare, uv, 0.).rgb * uGlow; if (max(g.r, max(g.g, g.b)) < 5e-4) return c; const float B = .137, E = .0104; c = min(c, vec3(1.)); vec3 x = B * c / (1. + E - c) + g; return (1. + E) * x / (x + B) + (fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(.06711056, .00583715)))) - .5) / 255.; }`;

export function createGlare({ gfx, renderer, gl }) {
  let W = 0, H = 0, small = null, sum = null, drawn = 0; const black = new THREE.DataTexture(new Uint8Array(4), 1, 1); black.needsUpdate = true;
  /** 4 x 4 places of the picture for every pixel here; its colours are already those of the screen, where lamps are nearly white: the third power brings their tint back */
  const pick = gfx.material('glare-pick', /* glsl */`uniform sampler2D uSrc; uniform vec2 uUsed; in vec2 vUv; layout(location=0) out vec4 o; void main() {
    vec2 n = vec2(textureSize(uSrc, 0)) * uUsed, s = fwidth(vUv) * n; vec2 p = vUv * n - .5 * s; ivec2 z = ivec2(n) - 1; vec3 sum = vec3(0.);
    for (int i = 0; i < 16; i++) { vec4 c = texelFetch(uSrc, clamp(ivec2(p + (vec2(i & 3, i >> 2) + .5) * .25 * s), ivec2(0), z), 0); float g = c.a - ${FROM.toFixed(5)}; if (g > 0.) { vec3 h = c.rgb / max(max(c.r, max(c.g, c.b)), .02); h *= h * h; sum += h * (g / max(dot(h, vec3(.2126, .7152, .0722)), .1)); } }
    o = vec4(sum * ${(MOST / 16 / (1 - FROM)).toFixed(5)}, 1.); }`, { uSrc: { value: new THREE.ExternalTexture(null) }, uUsed: { value: new THREE.Vector2(1, 1) } });
  /** every size enlarged with a cubic B-spline, four filtered looks each */
  const add = gfx.material('glare-sum', /* glsl */`uniform sampler2D uSrc; uniform float uW[${LEVELS}]; in vec2 vUv; layout(location=0) out vec4 o;
    vec3 soft(int level) { vec2 s = vec2(textureSize(uSrc, level)), p = vUv * s - .5, i = floor(p), f = p - i, g = 1. - f, w0 = g * g * g / 6., w1 = 2. / 3. - f * f * (2. - f) * .5, w3 = f * f * f / 6., w2 = 1. - w0 - w1 - w3, a = w0 + w1, b = w2 + w3, x = (i - .5 + w1 / a) / s, y = (i + 1.5 + w3 / b) / s; float l = float(level);
      return (textureLod(uSrc, x, l).rgb * a.x + textureLod(uSrc, vec2(y.x, x.y), l).rgb * b.x) * a.y + (textureLod(uSrc, vec2(x.x, y.y), l).rgb * a.x + textureLod(uSrc, y, l).rgb * b.x) * b.y; }
    void main() { vec3 c = vec3(0.); for (int i = 0; i < ${LEVELS}; i++) c += soft(i) * uW[i]; o = vec4(c, 1.); }`, { uSrc: { value: null }, uW: { value: new Float32Array(LEVELS) } });
  const free = () => { small?.dispose(); sum?.dispose(); small = sum = null; };
  return {
    black, resize(w, h) { if (w !== W || h !== H) free(); W = w; H = h; }, /** the graphics card has forgotten everything */ lost() { small = sum = null; drawn = 0; }, dispose() { free(); pick.dispose(); add.dispose(); black.dispose(); },
    /** tex: a finished picture, x and y the share of it that is in use; k: strength; inside: as above → texture with the glow. The first pictures of a visit draw it in any case: its two programs are made then and not in the middle of a movement */
    draw(tex, x, y, k, inside) {
      if (!k && drawn > 1) return black; drawn++;
      if (!small) { const a = Math.ceil(W / 128) * 32, b = Math.ceil(H / 128) * 32 /* so that every size is exactly half of the one before */; small = gfx.target(a, b, { name: 'glare', generateMipmaps: true, minFilter: THREE.LinearMipmapNearestFilter }); sum = gfx.target(a, b, { name: 'glareSum' }); }
      let u = pick.uniforms; u.uSrc.value.sourceTexture = tex; u.uUsed.value.set(x, y); pick.uniformsNeedUpdate = true; gfx.draw(pick, small); renderer.setRenderTarget(null); renderer.state.activeTexture(gl.TEXTURE0); renderer.state.bindTexture(gl.TEXTURE_2D, renderer.properties.get(small.texture).__webglTexture); gl.generateMipmap(gl.TEXTURE_2D);
      u = add.uniforms; const fall = FALL[0] + (FALL[1] - FALL[0]) * inside; let all = 0; for (let i = 0; i <= LEVELS; i++) all += fall ** i; for (let i = 0; i < LEVELS; i++) u.uW.value[i] = (i ? fall ** (i + 1) : 1 + fall) / all; // the first size stands for the half and the quarter of bloom.js
      u.uSrc.value = small.texture; add.uniformsNeedUpdate = true; gfx.draw(add, sum); return k ? sum.texture : black;
    },
  };
}
