// Runs after `vite build --mode static`: adds pyapp.json (Python sources) and the self-hosted Pyodide runtime to dist-static/.
import fs from 'node:fs';
import path from 'node:path';
import { collectPyApp, frontendDir } from './collect.mjs';

const out = path.join(frontendDir, 'dist-static');
const pyodideSrc = path.join(frontendDir, 'node_modules', 'pyodide');
const NEEDED = ['pyodide.mjs', 'pyodide.asm.mjs', 'pyodide.asm.wasm', 'python_stdlib.zip', 'pyodide-lock.json'];

if (!fs.existsSync(out)) throw new Error('dist-static/ not found: run `vite build --mode static` first');
// Guard: the demo build must contain the in-browser backend. If VITE_STATIC_DEMO was not applied (e.g. .env.static missing),
// the site would try to call a server that does not exist, so stop the build with a clear message instead.
const bundled = fs.readdirSync(path.join(out, 'assets')).filter((n) => n.endsWith('.js')).map((n) => fs.readFileSync(path.join(out, 'assets', n), 'utf8')).join('\n');
if (!bundled.includes('not available in the browser demo')) {
  throw new Error('dist-static was built WITHOUT the browser demo. Make sure frontend/.env.static exists (VITE_STATIC_DEMO=true) or set that variable, then rebuild.');
}
const files = collectPyApp();
fs.writeFileSync(path.join(out, 'pyapp.json'), JSON.stringify(files));
fs.mkdirSync(path.join(out, 'pyodide'), { recursive: true });
for (const f of NEEDED) {
  const from = path.join(pyodideSrc, f);
  if (!fs.existsSync(from)) throw new Error(`Missing ${from}: run \`npm install\` first`);
  fs.copyFileSync(from, path.join(out, 'pyodide', f));
}
const mb = (n) => (n / 1024 / 1024).toFixed(1);
console.log(`dist-static ready: ${Object.keys(files).length} Python files, Pyodide ${NEEDED.length} files (${mb(NEEDED.reduce((s, f) => s + fs.statSync(path.join(out, 'pyodide', f)).size, 0))} MB)`);
