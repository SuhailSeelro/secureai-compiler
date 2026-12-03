// Thin fetch wrapper around the FastAPI backend. Every failure becomes an Error with a readable message.
const BASE = '/api';

import { ApiError } from './apiError.js';
export { ApiError };

// Browser-only demo build (`npm run build:static`): requests are answered in the browser instead of by the FastAPI server.
const STATIC_DEMO = import.meta.env.VITE_STATIC_DEMO === 'true';
let staticRouter = null;
const viaStatic = (path, options) => {
  staticRouter ||= import('./staticBackend.js').then((m) => m.createStaticRouter(m.workerCaller()));
  return staticRouter.then((route) => route(path, options));
};

async function request(path, { method = 'GET', body, params, raw } = {}) {
  if (STATIC_DEMO) return viaStatic(path, { method, body, params, raw });
  const url = new URL(BASE + path, window.location.origin);
  if (params) Object.entries(params).forEach(([k, v]) => v !== undefined && v !== null && v !== '' && url.searchParams.set(k, v));
  let res;
  try {
    res = await fetch(url, { method, headers: body ? { 'Content-Type': 'application/json' } : undefined, body: body ? JSON.stringify(body) : undefined });
  } catch {
    throw new ApiError('Cannot reach the backend. Is it running on port 8000?', 0);
  }
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try { const j = await res.json(); if (j.detail) detail = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail); } catch { /* not json */ }
    throw new ApiError(detail, res.status);
  }
  if (raw) return res;
  return res.status === 204 ? null : res.json();
}

export const api = {
  health: () => request('/health'),
  status: (refresh) => request('/compiler/status', { params: { refresh: refresh ? 'true' : undefined } }),
  dashboard: () => request('/dashboard'),
  templates: () => request('/templates'),
  execute: (payload) => request('/execute', { method: 'POST', body: payload }),
  compile: (payload) => request('/compile', { method: 'POST', body: payload }),
  executions: (params) => request('/executions', { params }),
  execution: (id) => request(`/executions/${id}`),
  clearExecutions: () => request('/executions', { method: 'DELETE' }),
  pipeline: (language, code) => request('/analysis/pipeline', { method: 'POST', body: { language, code } }),
  optimize: (language, code) => request('/analysis/optimize', { method: 'POST', body: { language, code } }),
  scan: (language, code, file_name, project_id) => request('/security/scan', { method: 'POST', body: { language, code, file_name, project_id } }),
  scans: () => request('/security/scans'),
  scan_detail: (id) => request(`/security/scans/${id}`),
  clearScans: () => request('/security/scans', { method: 'DELETE' }),
  projects: () => request('/projects'),
  project: (id) => request(`/projects/${id}`),
  createProject: (payload) => request('/projects', { method: 'POST', body: payload }),
  saveProject: (id, payload) => request(`/projects/${id}`, { method: 'PUT', body: payload }),
  deleteProject: (id) => request(`/projects/${id}`, { method: 'DELETE' }),
  history: (id) => request(`/projects/${id}/history`),
  restore: (id, vid) => request(`/projects/${id}/restore/${vid}`, { method: 'POST' }),
  settings: () => request('/settings'),
  saveSettings: (payload) => request('/settings', { method: 'PUT', body: payload }),
  aiStatus: (endpoint) => request('/ai/status', { params: { endpoint } }),
  ai: (payload) => request('/ai/assist', { method: 'POST', body: payload }),
  report: async (payload) => (await request('/reports/pdf', { method: 'POST', body: payload, raw: true })).blob(),
  exportProject: async (id) => (await request(`/projects/${id}/export`, { raw: true })).blob(),
};

export function download(blob, filename) {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
