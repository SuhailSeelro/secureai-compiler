# SecureAI Compiler: browser demo

A compiler-construction project (lexer, parser, AST, semantic analysis, symbol table, three-address code, optimiser, static security scanner)
that runs **entirely in your browser**: the Python modules are compiled to WebAssembly (Pyodide) and run in a Web Worker. No server, no data leaves the page.

**Works here:** tokens, AST, symbol table, IR, optimiser preview/apply, security scanner, MiniC programs (run), themes, code editor.
**Needs the full app (runs on your own computer):** running Python/C++/Java, saving projects, PDF reports, AI assistant.

The first visit downloads about 13 MB (the Python runtime); browsers cache it afterwards. A recent Chrome, Edge or Firefox is required.

## Deploy on Netlify (free)
1. Put this folder's contents in a GitHub repository (the files must be at the top level: `index.html`, `package.json`, `netlify.toml`, ...).
2. Netlify → *Add new site* → *Import an existing project* → GitHub → choose the repository → *Deploy*. All settings come from `netlify.toml`.

## Build locally
```
npm install
npm run build:static          # creates dist-static/
npm run preview:static        # serves it on http://localhost:4173
npm run test:pyodide dist-static   # runs the shipped Python inside real Pyodide and compares with CPython
npm test
```

## Layout
- `src/`: React + Monaco user interface; `src/services/` contains the in-browser backend (`staticBackend.js`, `pyWorker.js`).
- `python/app/`: the compiler, optimiser and security-scanner modules (pure Python, identical to the full project's server code).
- `static-demo/`: `bridge.py` (routing inside Pyodide) and the build/test scripts.
