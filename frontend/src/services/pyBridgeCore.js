// Loads Pyodide, mounts the bundled Python sources (compiler, optimiser, scanner + bridge.py) and exposes call().
// Shared by the Web Worker (browser) and static-demo/test-pyodide.mjs (Node), so the tested code is the shipped code.
export async function createBridge({ loadPyodide, indexURL, pyapp }) {
  const py = await loadPyodide(indexURL ? { indexURL } : {});
  for (const [path, source] of Object.entries(pyapp)) {
    const full = `/pyapp/${path}`;
    py.FS.mkdirTree(full.slice(0, full.lastIndexOf('/')));
    py.FS.writeFile(full, source);
  }
  py.runPython("import sys\nif '/pyapp' not in sys.path:\n    sys.path.insert(0, '/pyapp')");
  const bridge = py.pyimport('bridge');
  return {
    version: py.version,
    /** Same as call() but takes the raw JSON text of the body (used to test malformed input). */
    callRaw(method, path, bodyJson) { return JSON.parse(bridge.handle(method, path, bodyJson)); },
    /** Returns {status, body}. Never throws for application-level errors. */
    call(method, path, body) {
      return JSON.parse(bridge.handle(method, path, body === undefined || body === null ? '' : JSON.stringify(body)));
    },
  };
}
