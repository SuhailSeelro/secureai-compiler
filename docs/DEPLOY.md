# Publishing the project online

Two ways, depending on what you want visitors to be able to do.

## A. Browser-only demo (recommended, free, no server, no credit card)
The compiler pipeline, optimiser, security scanner and **MiniC programs** run inside the visitor's browser: the same Python modules as the
server, compiled to WebAssembly (Pyodide) and run in a Web Worker. Nothing is sent to a server and no visitor code is executed on your machine,
so there is nothing to abuse. It works on any static host.

| Works in the browser demo | Not available (needs the full app on your computer) |
|---|---|
| tokens, AST, symbol table, IR, optimiser preview/apply, security scan, MiniC run, themes, editor | running Python/C++/Java, saving projects, PDF reports, AI assistant |

The first visit downloads about 13 MB (the Python runtime); browsers cache it afterwards. A recent browser is needed (module Web Workers).

**Netlify** (Free plan, no credit card): sign up with GitHub → *Add new site → Import an existing project* → pick the repository →
Deploy. `netlify.toml` already contains the build settings (`base=frontend`, `npm run build:static`, publish `dist-static`).

**GitHub Pages** (repository must be public): Settings → Pages → Source: *GitHub Actions*. `.github/workflows/pages.yml` builds and publishes on every push
to `main`; the site is at `https://<user>.github.io/<repo>/`.

Local build: `cd frontend && npm install && npm run build:static` → `frontend/dist-static/`. Checks: `npm run test:pyodide dist-static`
(runs the shipped Python inside real Pyodide and compares every answer with normal CPython) and `npm test`.

## B. Server-hosted demo (Docker: Render / Hugging Face Spaces)
Only if you need the server. **Never host the full app publicly without demo mode** (`SECUREAI_PUBLIC_DEMO=true`, set by the Dockerfile): the full app
runs arbitrary code and has no login. Demo mode disables execution, saving, settings and AI. Free tiers change: Render asked for a card and
Hugging Face returned "403 cpu-basic quota" for new accounts when this was tried, so check current terms first.
