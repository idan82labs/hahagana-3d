// The numbers of a frame that all passes of the rays share: one uniform block, described once for WGSL and for the code that fills it (light.js).
// [name, type, uniform of the renderer it comes from (or a function of them), length of an array]
const down = [0, -1, 0], up = [0, 1, 0];
/** irradiance (kilolux) of the sky on a surface that looks along n, from the nine numbers of sky.js */
export function irradiance(sh, n, out = [0, 0, 0]) { const [x, y, z] = n, w = [1, y, z, x, x * y, y * z, 3 * z * z - 1, x * z, x * x - y * y]; for (let k = 0; k < 3; k++) { let s = 0; for (let i = 0; i < 9; i++) s += w[i] * sh[i].getComponent(k); out[k] = Math.max(s, 0); } return out; }
const gain = get => Math.min(Math.max(get('uExposure') || 1, 1e-6), 1e6);
export const FRAME = [
  // written by the code (index.js). size: full picture, picture of the rays · walk: roots of the static hierarchy and of the top level, most cells per ray, big pixels per small one and side
  // far: how far a ray goes (m) · gain: exposure of the picture, dim: 1 / gain · tiles: how many of 8 x 8 small pixels · soft: size of the picture that rough surfaces are blurred in · sign: row of the material whose lit back stands in front of panes · most: how long the average may get (code of settle)
  // turn: number of the frame, share of the small pixels that get a ray (0 all, 1 half, 2 a quarter), frames since the camera moved (up to 255), 1 = there is a last picture
  ['size', 'vec4u', null], ['walk', 'vec4u', null], ['turn', 'vec4u', null],
  // way through the place (x, y) of the picture (-1 ... 1), 1 m along the axis of view: eye + eyeX * x + eyeY * y, for the grid of the main pass, which is shifted by `jit` within a pixel; the same for the last picture, unshifted
  ['eye', 'vec3f', null], ['far', 'f32', null], ['eyeX', 'vec3f', null], ['tiles', 'u32', null], ['eyeY', 'vec3f', null], ['sign', 'u32', null], ['wasEye', 'vec3f', null], ['most', 'u32', null], ['wasX', 'vec3f', null], ['gain', 'f32', get => gain(get)], ['wasY', 'vec3f', null], ['dim', 'f32', get => 1 / gain(get)], ['wasCam', 'vec3f', null], ['soft', 'vec2u', null],
  ['jit', 'vec2f', null], ['was', 'mat4x4f', null], ['rowX', 'vec3f', null], ['rowY', 'vec3f', null], ['rowW', 'vec3f', null], // was: world -> last picture; rows of the matrix world -> this one, both without the shift
  // from the renderer
  ['angle', 'f32', 'uPixelAngle'], ['cam', 'vec3f', 'uCamPos'], ['envMips', 'f32', 'uEnvMips'], ['sunDir', 'vec3f', 'uSunDir'], ['range', 'f32', 'uAerialRange'], ['sunE', 'vec3f', 'uSunE'], ['wet', 'f32', 'uWet'], ['skySun', 'vec3f', 'uSkySun'],
  ['sh', 'vec3f', 'uSkySH', 9], ['irrUp', 'vec3f', get => irradiance(get('uSkySH'), up)], ['irrDown', 'vec3f', get => irradiance(get('uSkySH'), down)], ['low', 'vec3f', 'uSkyLow', 4], ['zen', 'vec3f', 'uSkyZen'], ['keys', 'f32', 'uSunKeys', 7],
  ['shadowMat', 'mat4x4f', 'uShadowMat', 4], ['shadowBox', 'vec4f', 'uShadowBox', 4], ['shadowTexel', 'vec4f', 'uShadowTexel'], ['shadowPar', 'vec4f', 'uShadowPar'], ['cascades', 'u32', 'uShadowCount'], ['offices', 'u32', 'uOfficeCount'], ['inside', 'f32', get => get('uRtfxOn')?.w ?? -1],
  ['lampA', 'vec4f', 'uLampA'], ['lampB', 'vec4f', 'uLampB'], ['skyPar', 'vec4f', 'uSkyPar'], ['nightZen', 'vec3f', 'uNightZen'], ['nightHor', 'vec3f', 'uNightHor'], ['glow', 'vec3f', 'uGroundGlow'], ['paneRim', 'vec3f', 'uPaneRim'], ['paneGrad', 'vec3f', 'uPaneGrad'], ['paneBand', 'vec3f', 'uPaneBand'], ['fin', 'vec4f', 'uGlassFin'],
  ['grid', 'vec4f', 'uRtGrid'], ['groundXf', 'vec4f', 'uRtGroundXf'], ['groundNear', 'vec4f', 'uRtGroundNear'], ['groundPar', 'vec4f', 'uRtGroundPar'], ['room', 'vec4f', 'uRtRoom'], ['level', 'vec4f', 'uRtLevel', 12], ['glassT', 'vec3f', 'uRtGlassT'],
  ['volXf', 'vec4f', 'uRtVolXf'], ['volH', 'vec4f', 'uRtVolH'], ['volPart', 'f32', get => get('uRtVolH').y || .25], ['volShare', 'f32', get => get('uRtVolH').x], ['volZ', 'vec2f', 'uRtVolZ', 12], ['lmPar', 'vec4f', 'uRtLmPar'], ['lmScale', 'vec4f', 'uRtLmScale', 8], ['lmTint', 'vec3f', 'uRtLmTint', 4], ['outXf', 'vec4f', 'uOutXf'], ['outCol', 'vec3f', 'uOutCol', 3],
  // rooms (index.js). ready: the storey whose rooms stand in the hierarchies complete, -1 none: only there rays may begin inside of the building · rim: corners of the outlines (plan, two to a vec4f), rimAt: per storey the first one and, from bit 16, their number (0: nobody asks)
  ['ready', 'i32', 'ready'], ['rim', 'vec4f', 'rim', 40], ['rimAt', 'vec4u', 'rimAt', 3],
];
const SIZE = { f32: [4, 4], u32: [4, 4], i32: [4, 4], vec2f: [8, 8], vec2u: [8, 8], vec3f: [16, 12], vec4f: [16, 16], vec4u: [16, 16], mat4x4f: [16, 64] };
/** place of every field in the block (bytes), rules of WGSL for uniforms: elements of arrays lie 16 bytes apart. Small ones are packed four and two to a vec4f */
export const PLACES = (() => { let at = 0; const out = {}; for (const [name, type, , n] of FRAME) { const [align, size] = n && type !== 'mat4x4f' ? [16, 16] : SIZE[type], count = !n ? 1 : type === 'f32' ? Math.ceil(n / 4) : type === 'vec2f' ? Math.ceil(n / 2) : n; at = Math.ceil(at / align) * align; out[name] = at; at += size * count; } out.bytes = Math.ceil(at / 16) * 16; return out; })();
const decl = ([name, type, , n]) => `${name}: ${!n ? type : type === 'f32' ? `array<vec4f, ${Math.ceil(n / 4)}>` : type === 'vec2f' ? `array<vec4f, ${Math.ceil(n / 2)}>` : `array<${type}, ${n}>`}`;
export const FRAME_WGSL = `struct Frame { ${FRAME.map(decl).join(', ')} }\n`;
/** textures of the renderer that the light at the hits is taken from: name, type, uniform, sampler: lin (linear, clamped), rep (linear, repeated), cmp (shadow map), wrap (linear, u repeated) */
export const TEXTURES = [['env', 'texture_cube<f32>', 'uEnv'], ['lut', 'texture_2d_array<f32>', 'uSkyLut'], ['pano', 'texture_2d<f32>', 'uSkyPano'], ['aerial', 'texture_3d<f32>', 'uAerialTex'], ['shadow', 'texture_depth_2d_array', 'uShadowTex'], ['lampMap', 'texture_2d<f32>', 'uOutTex'], ['ground', 'texture_2d_array<f32>', 'uRtGround'], ['vol', 'texture_3d<f32>', 'uRtVol'], ['lm', 'texture_2d_array<f32>', 'uRtLm'], ['albedo', 'texture_2d_array<f32>', 'uAlbedoArr'], ['skyline', 'texture_2d<f32>', 'uFarPano']];
