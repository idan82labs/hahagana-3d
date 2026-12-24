// Shared Chromium launcher (SwiftShader WebGL2) for screenshots and tests.
import { createRequire } from 'node:module';
const req = createRequire(import.meta.url);
let chromium; try { ({ chromium } = req('playwright')); } catch { const { execSync } = await import('node:child_process'); ({ chromium } = req(execSync('npm root -g').toString().trim() + '/playwright')); }
export async function launch(extra = []) {
  return chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--disable-gpu-watchdog', '--js-flags=--max-old-space-size=4096', ...extra] });
}
export function args(argv = process.argv.slice(2)) {
  const o = {}; for (let i = 0; i < argv.length; i++) if (argv[i].startsWith('--')) { const k = argv[i].slice(2); o[k] = argv[i + 1] === undefined || argv[i + 1].startsWith('--') ? true : argv[++i]; } return o;
}
export function watch(page, sink = console.error) {
  page.on('console', m => { if (['error', 'warning'].includes(m.type()) && !/GPU stall due to ReadPixels/.test(m.text())) sink(`[${m.type()}] ${m.text().slice(0, 1200)}`); });
  page.on('pageerror', e => sink('[pageerror] ' + (e.stack || e.message).slice(0, 1200)));
  page.on('requestfailed', r => sink('[requestfailed] ' + r.url()));
}
