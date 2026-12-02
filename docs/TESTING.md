# Testing

```
scripts/verify.sh            # or scripts\verify.bat: backend tests + frontend build
cd backend && .venv/bin/python -m pytest tests -q
cd frontend && npm test      # UI integration tests; start the backend on :8000 first
```

Backend (`backend/tests`, 168 tests, ~20 s): lexer; parser/semantic/IR pipeline; optimiser (including original-vs-optimised equivalence through the interpreter); security scanner (true and false positives); **real execution** of valid/invalid/runtime-error/infinite-loop programs in Python, C++, Java and MiniC (C++/Java tests are skipped automatically if the toolchain is missing), sandbox isolation and limits; REST API; database persistence across an application restart, cascade deletes, version cap; Ollama integration against a real local fake Ollama HTTP server.
Frontend: `npm run build` (production build) and 22 jsdom UI tests driving the real React app against the real backend (Monaco is replaced by a textarea because it needs a real browser).

Browser demo: `cd frontend && npm run build:static && npm run test:pyodide dist-static` loads the *deployable* `dist-static/` into real Pyodide (Python 3.14 compiled to WebAssembly, under Node) and requires every response to be identical to CPython's; `backend/tests/test_static_bridge.py` requires the bridge to match the real REST API.
