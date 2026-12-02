// Runs the *shipped* Python bridge inside real Pyodide (WebAssembly) under Node and checks it against normal CPython.
// Usage: npm run test:pyodide   (needs `npm install`; python3 on PATH for the comparison)
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { loadPyodide } from 'pyodide';
import { createBridge } from '../src/services/pyBridgeCore.js';
import { collectPyApp, frontendDir } from './collect.mjs';

let failed = 0;
const check = (name, ok, extra = '') => { console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${extra ? '  ' + extra : ''}`); if (!ok) failed++; };

// Optional argument: path of a built dist-static/ folder. Then the runtime is loaded from the *deployable artifact* (its pyodide/
// folder and pyapp.json) instead of node_modules, which checks that the shipped files are complete and loadable.
const dist = process.argv[2];
const t0 = Date.now();
let bridge;
if (dist) {
  const dir = path.resolve(dist);
  const { loadPyodide: loadFromDist } = await import(pathToFileURL(path.join(dir, 'pyodide', 'pyodide.mjs')).href);
  const pyapp = JSON.parse(fs.readFileSync(path.join(dir, 'pyapp.json'), 'utf8'));
  bridge = await createBridge({ loadPyodide: loadFromDist, indexURL: path.join(dir, 'pyodide') + path.sep, pyapp });
  console.log(`Loaded from ${dir}`);
} else {
  bridge = await createBridge({ loadPyodide, pyapp: collectPyApp() });
}
console.log(`Pyodide started in ${Date.now() - t0} ms: ${bridge.version.split(' ')[0]}\n`);

const MINIC = 'int a = 2 * 3;\nint unused = 5;\nbool d = false;\nif (d) { print("never"); }\nprint(a);\n';
const LOOP = 'int i = 0;\nwhile (true) { i++; }';
const cases = [
  ['POST', '/analysis/pipeline', { language: 'minic', code: MINIC }],
  ['POST', '/analysis/pipeline', { language: 'minic', code: 'int x = ;' }],
  ['POST', '/analysis/pipeline', { language: 'cpp', code: '#include <iostream>\nint main() { return 0; }' }],
  ['POST', '/analysis/lex', { language: 'python', code: 'def f(x):\n    return x ** 2  # sq\ns = f"hi {x}"' }],
  ['POST', '/analysis/ast', { language: 'minic', code: MINIC }],
  ['POST', '/analysis/ir', { language: 'minic', code: 'int n = 0; int s = 0;\nfor (int i = 1; i < 6; i++) { int p = i * n + i; int q = i * n + i; s = s + p + q; n = n + 2; }\nprint(s);' }],
  ['POST', '/analysis/optimize', { language: 'minic', code: 'int a = 5;\nint b = a * 2 + 3;\nfloat f = 1;\nprint(b, f * 2, 7 / 2, -7 % 3, 1.5 + 1);' }],
  ['POST', '/security/scan', { language: 'python', code: 'import os, hashlib\npassword = "hunter2"\nuser = input()\nos.system("ls " + user)\neval(user)\nhashlib.md5(b"x")' }],
  ['POST', '/security/scan', { language: 'cpp', code: 'int main(int c, char** v){ char b[8]; gets(b); strcpy(b, v[1]); printf(v[1]); system(v[1]); }' }],
  ['POST', '/security/scan', { language: 'java', code: 'String q = "SELECT * FROM u WHERE n=\'" + name + "\'"; MessageDigest.getInstance("MD5");' }],
  ['POST', '/execute', { language: 'minic', code: 'int s = 0;\nfor (int i = 1; i <= 10; i++) { s += i; }\nprint("sum", s, 7 / 2, 7 / 2.0);' }],
  ['POST', '/execute', { language: 'minic', code: 'int d = 0;\nprint(1);\nprint(1 / d);' }],
  ['POST', '/execute', { language: 'minic', code: 'int x = "a";\nprint(y);' }],
  ['GET', '/templates', undefined],
];

// 1) the same calls under CPython (3.12+), compared byte for byte (timings are the only legitimately different fields)
const cpy = execFileSync('python3', ['-c', `
import json, sys
sys.path[:0] = [${JSON.stringify(path.join(frontendDir, 'static-demo'))}, ${JSON.stringify(path.join(frontendDir, '..', 'backend'))}]
import bridge
cases = json.load(sys.stdin)
print(json.dumps([json.loads(bridge.handle(m, p, json.dumps(b) if b is not None else '')) for m, p, b in cases]))
`], { input: JSON.stringify(cases), maxBuffer: 1 << 28 }).toString();
const expected = JSON.parse(cpy);
const strip = (v) => JSON.parse(JSON.stringify(v, (k, x) => (k === 'duration_ms' ? 0 : x)));
cases.forEach(([m, p, b], i) => {
  const got = bridge.call(m, p, b);
  check(`${m} ${p} ${b ? b.language : ''} identical to CPython`, JSON.stringify(strip(got)) === JSON.stringify(strip(expected[i])), `(HTTP ${got.status})`);
});

// 2) behaviour checks
const run = bridge.call('POST', '/execute', { language: 'minic', code: 'int s = 0;\nfor (int i = 1; i <= 10; i++) { s += i; }\nprint("sum", s);' }).body;
check('MiniC runs in the browser runtime', run.status === 'success' && run.stdout === 'sum 55\n' && run.sandbox === 'browser', JSON.stringify(run.stdout));
const opt = bridge.call('POST', '/analysis/optimize', { language: 'minic', code: MINIC }).body;
check('optimiser output', opt.optimized_source === 'print(6);\n' && opt.source_changed === true);
const scan = bridge.call('POST', '/security/scan', { language: 'python', code: 'import os\nos.system(input())' }).body;
check('security scan finds the taint flow and stores nothing', scan.total === 1 && scan.findings[0].severity === 'critical' && scan.id === null);
const py = bridge.call('POST', '/execute', { language: 'python', code: 'print(1)' });
check('Python execution is refused with a clear message', py.status === 400 && /not available in the browser demo/.test(py.body.detail));
const t1 = Date.now();
const loop = bridge.call('POST', '/execute', { language: 'minic', code: LOOP }).body;
check('infinite MiniC loop stops at the step limit', loop.status === 'runtime_error' && /Step limit/.test(loop.stderr), `${Date.now() - t1} ms`);
const big = bridge.call('POST', '/analysis/pipeline', { language: 'minic', code: 'int x = 0;\n' + 'x = x + 1;\n'.repeat(3000) + 'print(x);' });
check('3000-statement program analysed', big.status === 200 && big.body.stages.every((s) => s.status === 'ok'));
const bad = bridge.callRaw('POST', '/analysis/pipeline', 'this is not json');
check('malformed JSON gives an error response instead of crashing the runtime', bad.status === 500 && /Internal error/.test(bad.body.detail), JSON.stringify(bad.body));
check('runtime still works after the error', bridge.call('GET', '/templates').status === 200);

console.log(failed ? `\n${failed} check(s) FAILED` : '\nAll checks passed');
process.exit(failed ? 1 : 0);
