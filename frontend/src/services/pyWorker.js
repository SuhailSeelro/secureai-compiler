// Web Worker: runs the in-browser Python runtime so the UI never blocks. Protocol:
//   main -> worker  {type:'init', baseUrl}            worker -> main {type:'ready', version} | {type:'error', message}
//   main -> worker  {id, method, path, body}          worker -> main {id, result:{status, body}} | {id, error}
import { createBridge } from './pyBridgeCore.js';

let ready = null;

self.onmessage = (event) => {
  const m = event.data;
  if (m.type === 'init') {
    ready = (async () => {
      const { loadPyodide } = await import(/* @vite-ignore */ `${m.baseUrl}pyodide/pyodide.mjs`);
      const response = await fetch(`${m.baseUrl}pyapp.json`);
      if (!response.ok) throw new Error(`pyapp.json: HTTP ${response.status}`);
      return createBridge({ loadPyodide, indexURL: `${m.baseUrl}pyodide/`, pyapp: await response.json() });
    })();
    ready.then((b) => self.postMessage({ type: 'ready', version: b.version }),
               (e) => self.postMessage({ type: 'error', message: String((e && e.message) || e) }));
    return;
  }
  Promise.resolve(ready).then((b) => b.call(m.method, m.path, m.body))
    .then((result) => self.postMessage({ id: m.id, result }), (e) => self.postMessage({ id: m.id, error: String((e && e.message) || e) }));
};
