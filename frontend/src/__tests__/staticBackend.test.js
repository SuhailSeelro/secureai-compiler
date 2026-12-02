import { describe, it, expect, vi } from 'vitest';
import { createStaticRouter } from '../services/staticBackend.js';
import { ApiError } from '../services/apiError.js';

const python = vi.fn(async (method, path, body) => ({ status: 200, body: { echoed: { method, path, body } } }));
const route = createStaticRouter(python);
const fails = async (promise, status, pattern) => {
  const e = await promise.then(() => null, (err) => err);
  expect(e).toBeInstanceOf(ApiError);
  expect(e.status).toBe(status);
  if (pattern) expect(e.message).toMatch(pattern);
};

describe('browser-demo router', () => {
  it('sends compiler, optimiser, scanner, execute and template calls to Python', async () => {
    for (const [method, path] of [['POST', '/analysis/pipeline'], ['POST', '/analysis/optimize'], ['POST', '/security/scan'], ['POST', '/execute'], ['POST', '/compile'], ['GET', '/templates']]) {
      python.mockClear();
      const r = await route(path, { method, body: { language: 'minic', code: 'x' } });
      expect(python).toHaveBeenCalledWith(method, path, { language: 'minic', code: 'x' });
      expect(r.echoed.path).toBe(path);
    }
  });

  it('turns Python error responses into ApiErrors with the server-style message', async () => {
    const failing = createStaticRouter(async () => ({ status: 422, body: { detail: "Cannot run 'ir': semantic error at line 1: Use of undeclared variable 'zz'" } }));
    await fails(failing('/analysis/ir', { method: 'POST', body: {} }), 422, /undeclared variable/);
    const unsupported = createStaticRouter(async () => ({ status: 400, body: { detail: 'Running or compiling Python, C++ and Java is not available in the browser demo' } }));
    await fails(unsupported('/execute', { method: 'POST', body: {} }), 400, /not available in the browser demo/);
  });

  it('answers status, health, dashboard and settings locally without calling Python', async () => {
    python.mockClear();
    expect((await route('/health')).demo).toBe('browser');
    const st = await route('/compiler/status');
    expect(st.sandbox.level).toBe('browser');
    expect(st.languages.find((l) => l.id === 'minic').executable).toBe(true);
    expect(st.languages.filter((l) => l.id !== 'minic').every((l) => !l.executable)).toBe(true);
    const d = await route('/dashboard');
    expect(d.stats.projects).toBe(0);
    expect(d.toolchain.every((t) => t.path === null)).toBe(true);
    expect((await route('/settings')).sandbox).toBe('browser');
    expect(await route('/projects')).toEqual([]);
    expect(await route('/executions')).toEqual({ total: 0, items: [] });
    expect(await route('/security/scans')).toEqual({ total: 0, items: [] });
    expect(python).not.toHaveBeenCalled();
  });

  it('refuses writes, AI and PDF with clear messages', async () => {
    await fails(route('/projects', { method: 'POST', body: {} }), 403, /not available in the browser demo/);
    await fails(route('/projects/3', { method: 'PUT', body: {} }), 403, /Saving projects/);
    await fails(route('/projects/3'), 404);
    await fails(route('/settings', { method: 'PUT', body: {} }), 403, /fixed/);
    await fails(route('/ai/assist', { method: 'POST', body: {} }), 403, /AI assistant/);
    await fails(route('/ai/status'), 403, /Ollama/);
    await fails(route('/reports/pdf', { method: 'POST', body: {}, raw: true }), 501, /PDF/);
    await fails(route('/projects/3/export', { raw: true }), 501);
    await fails(route('/nope'), 404, /Unknown API route/);
  });
});
