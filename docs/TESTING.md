# Testing

```
scripts/verify.sh            # or scripts\verify.bat: backend tests + frontend build
cd backend && .venv/bin/python -m pytest tests -q
cd frontend && npm test      # UI integration tests; start the backend on :8000 first
```

Backend (`backend/tests`, 146 tests, ~20 s): lexer; parser/semantic/IR pipeline; optimiser (including original-vs-optimised equivalence through the interpreter); security scanner (true and false positives); **real execution** of valid/invalid/runtime-error/infinite-loop programs in Python, C++, Java and MiniC (C++/Java tests are skipped automatically if the toolchain is missing), sandbox isolation and limits; REST API; database persistence across an application restart, cascade deletes, version cap; Ollama integration against a real local fake Ollama HTTP server.
Frontend: `npm run build` (production build) and 18 jsdom UI tests driving the real React app against the real backend (Monaco is replaced by a textarea because it needs a real browser).
