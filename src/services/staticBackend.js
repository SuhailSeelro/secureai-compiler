// "Backend" of the browser-only demo (build with `npm run build:static`). Python-backed routes go to the Pyodide worker;
// everything else is answered here with fixed data or a clear "not available in the browser demo" error.
import { ApiError } from './apiError.js';

const NOT_SAVED = 'Saving projects is not available in the browser demo. Your editor content is kept in this browser automatically; use the full app on your own computer to save projects.';
const NO_AI = 'The AI assistant needs a local Ollama server and is not available in the browser demo.';
const NO_PDF = 'PDF reports are not available in the browser demo; use the full app on your own computer.';
const FIXED_SETTINGS = 'Settings are fixed in the browser demo.';

const TOOLS = [{ id: 'pyodide', name: 'In-browser Python (Pyodide)', language: 'python', path: null, available: true,
  required_for: 'compiler pipeline, optimiser, security scanner and MiniC programs', version: 'Pyodide 314.0.8 (WebAssembly)' }];
const LANGUAGES = [
  { id: 'python', name: 'Python', extension: '.py', executable: false, pipeline: 'lexical analysis' },
  { id: 'cpp', name: 'C++', extension: '.cpp', executable: false, pipeline: 'lexical analysis' },
  { id: 'java', name: 'Java', extension: '.java', executable: false, pipeline: 'lexical analysis' },
  { id: 'minic', name: 'MiniC (educational)', extension: '.mc', executable: true, pipeline: 'full compiler pipeline' },
];
const SANDBOX = { level: 'browser', mechanism: 'runs entirely inside your browser tab; nothing is sent to a server', trusted_local_only: false,
  network_isolated: true, filesystem_restricted: true, memory_limit: false, process_cleanup: true, notes: [] };
const LIMITS = { timeout_seconds: 25, compile_timeout_seconds: 25, memory_mb: 0, max_output_bytes: 200000, max_code_bytes: 200000 };
const SETTINGS = { ollama_endpoint: '', ollama_model: '', exec_timeout_seconds: 25, compile_timeout_seconds: 25, exec_memory_mb: 0,
  python_path: '', gxx_path: '', javac_path: '', java_path: '', max_output_bytes: 200000, max_code_bytes: 200000, sandbox: 'browser' };

const toError = ({ status, body }) => new ApiError(typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail), status);

/** @param callPython async (method, path, body) => {status, body} */
export function createStaticRouter(callPython) {
  const viaPython = async (method, path, body) => {
    const r = await callPython(method, path, body);
    if (r.status >= 400) throw toError(r);
    return r.body;
  };
  return async function staticRequest(path, { method = 'GET', body, raw } = {}) {
    method = method.toUpperCase();
    if (raw) throw new ApiError(path.startsWith('/reports') ? NO_PDF : NOT_SAVED, 501);
    const write = method !== 'GET';

    if (path.startsWith('/analysis/') || path === '/security/scan' || path === '/execute' || path === '/compile' || path === '/templates') return viaPython(method, path, body);

    if (path === '/health') return { status: 'ok', app: 'SecureAI Compiler', version: 'browser-demo', database: true, demo: 'browser' };
    if (path === '/compiler/status') return { tools: TOOLS, languages: LANGUAGES, sandbox: SANDBOX, limits: LIMITS };
    if (path === '/dashboard') {
      return { stats: { projects: 0, executions: 0, successful_executions: 0, average_run_ms: null, security_scans: 0, security_findings: 0,
          findings_by_severity: { critical: 0, high: 0, medium: 0, low: 0, info: 0 } },
        languages: LANGUAGES, toolchain: TOOLS, sandbox: SANDBOX, recent_projects: [], recent_activity: [], ai: { endpoint: '', model: '' } };
    }
    if (path === '/settings') { if (write) throw new ApiError(FIXED_SETTINGS, 403); return SETTINGS; }
    if (path.startsWith('/ai/')) throw new ApiError(NO_AI, 403);
    if (path === '/projects') { if (write) throw new ApiError(NOT_SAVED, 403); return []; }
    if (path.startsWith('/projects/')) { if (write) throw new ApiError(NOT_SAVED, 403); throw new ApiError('Project not found', 404); }
    if (path === '/executions') return write ? { deleted: 0 } : { total: 0, items: [] };
    if (path.startsWith('/executions/')) throw new ApiError('Execution not found', 404);
    if (path === '/security/scans') return write ? { deleted: 0 } : { total: 0, items: [] };
    if (path.startsWith('/security/scans/')) throw new ApiError('Scan not found', 404);
    if (path.startsWith('/reports/')) throw new ApiError(NO_PDF, 501);
    throw new ApiError(`Unknown API route /api${path}`, 404);
  };
}

/** Creates the Pyodide worker and returns an async caller with a watchdog (a stuck call restarts the worker). */
export function workerCaller({ timeoutMs = 25000 } = {}) {
  const base = new URL('./', window.location.href).href;
  const pending = new Map();
  let worker = null;
  let ready = null;
  let seq = 0;

  function fail(error) {
    pending.forEach((p) => { clearTimeout(p.timer); p.reject(error); });
    pending.clear();
  }
  function start() {
    worker = new Worker(new URL('./pyWorker.js', import.meta.url), { type: 'module' });
    ready = new Promise((resolve, reject) => {
      worker.onmessage = (e) => {
        const m = e.data;
        if (m.type === 'ready') return resolve(m);
        if (m.type === 'error') return reject(new ApiError(`Could not start the in-browser Python runtime: ${m.message}`, 0));
        const p = pending.get(m.id);
        if (!p) return undefined;
        pending.delete(m.id);
        clearTimeout(p.timer);
        return m.error ? p.reject(new ApiError(m.error, 500)) : p.resolve(m.result);
      };
      worker.onerror = () => reject(new ApiError('The in-browser Python runtime could not be loaded (a recent browser is required).', 0));
      worker.postMessage({ type: 'init', baseUrl: base });
    });
    ready.catch(() => {});   // handled by callers; avoids an unhandled-rejection warning
  }
  function restart(error) {
    worker.terminate();
    fail(error);
    start();
  }
  start();
  return async (method, path, body) => {
    try { await ready; } catch (e) { restart(e); throw e; }
    return new Promise((resolve, reject) => {
      const id = ++seq;
      const timer = setTimeout(() => restart(new ApiError(`Stopped: the operation took longer than ${Math.round(timeoutMs / 1000)} seconds.`, 408)), timeoutMs);
      pending.set(id, { resolve, reject, timer });
      worker.postMessage({ id, method, path, body });
    });
  };
}
