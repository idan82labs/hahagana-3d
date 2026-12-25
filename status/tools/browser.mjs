// Shared Chromium launcher (SwiftShader WebGL2) for screenshots and tests.
import { createRequire } from 'node:module'; import { existsSync } from 'node:fs';
const req = createRequire(import.meta.url);
let chromium; try { ({ chromium } = req('playwright')); } catch { const { execSync } = await import('node:child_process'); try { ({ chromium } = req(execSync('npm root -g').toString().trim() + '/playwright')); } catch { /* builds work without a browser */ } }
// Software WebGL2: Chromium's SwiftShader. STATUS_GL=llvmpipe uses Mesa instead (apt: libegl1 libegl-mesa0): a second, independent GLSL compiler and rasteriser to check shaders against; loads faster, draws our scenes slower.
const MESA = '/usr/share/glvnd/egl_vendor.d/50_mesa.json', GL = process.env.STATUS_GL || 'swiftshader';
export async function launch(extra = []) {
  if (!chromium) throw new Error('Playwright is not installed');
  const mesa = GL === 'llvmpipe' && existsSync(MESA), gl = mesa ? ['--use-gl=angle', '--use-angle=gl-egl'] : ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'];
  return chromium.launch({ args: [...gl, '--ignore-gpu-blocklist', '--disable-gpu-watchdog', '--js-flags=--max-old-space-size=4096', ...extra], ...(mesa && { env: { ...process.env, LIBGL_ALWAYS_SOFTWARE: '1', EGL_PLATFORM: 'surfaceless' } }) });
}
export function args(argv = process.argv.slice(2)) {
  const o = {}; for (let i = 0; i < argv.length; i++) if (argv[i].startsWith('--')) { const k = argv[i].slice(2); o[k] = argv[i + 1] === undefined || argv[i + 1].startsWith('--') ? true : argv[++i]; } return o;
}
export function watch(page, sink = console.error) {
  page.on('console', m => { if (['error', 'warning'].includes(m.type()) && !/GPU stall due to ReadPixels/.test(m.text())) sink(`[${m.type()}] ${m.text().slice(0, 1200)}`); });
  page.on('pageerror', e => sink('[pageerror] ' + (e.stack || e.message).slice(0, 1200)));
  page.on('requestfailed', r => sink('[requestfailed] ' + r.url()));
}
