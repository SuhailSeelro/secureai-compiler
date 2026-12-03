// Collects the Python sources that run inside Pyodide: the server's own compiler/optimiser/scanner modules + bridge.py.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

export const frontendDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
// The Python sources live in ../backend/app (full project) or ./python/app (the standalone Netlify demo repository).
export const appDir = [path.resolve(frontendDir, '..', 'backend', 'app'), path.resolve(frontendDir, 'python', 'app')]
  .find((d) => fs.existsSync(path.join(d, 'compiler'))) || path.resolve(frontendDir, '..', 'backend', 'app');

export function collectPyApp() {
  const files = { 'bridge.py': fs.readFileSync(path.join(frontendDir, 'static-demo', 'bridge.py'), 'utf8'), 'app/__init__.py': '', 'app/services/__init__.py': '' };
  for (const dir of ['compiler', 'optimizer', 'security']) {
    for (const f of fs.readdirSync(path.join(appDir, dir)).filter((n) => n.endsWith('.py'))) files[`app/${dir}/${f}`] = fs.readFileSync(path.join(appDir, dir, f), 'utf8');
  }
  files['app/services/templates.py'] = fs.readFileSync(path.join(appDir, 'services', 'templates.py'), 'utf8');
  return files;
}
