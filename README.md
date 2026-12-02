# SecureAI Compiler

**Intelligent Code Compilation, Optimization & Security Analysis Platform**: a Compiler Construction university project.
A web IDE (React + Monaco) backed by a FastAPI service that **really compiles and runs** Python, C++ and Java in isolated worker
processes, contains a **from-scratch compiler front end and optimiser** (the *MiniC* language), a **static security scanner**,
project management in SQLite, PDF reports, and an **optional** local-LLM assistant (Ollama).

> Honest scope notes are in [Known limitations](#known-limitations). Please read them before relying on any feature.

## Features

| Area | What it does |
|---|---|
| IDE | Monaco editor (local, works offline): syntax highlighting, line numbers, folding, bracket matching, find/replace, themes, font size, word wrap, multi-file tabs, unsaved indicators, error markers from compiler output, keyboard shortcuts, resizable panels, responsive/mobile layout |
| Execution | Python, C++ (g++/clang++, C++17), Java (javac + java), MiniC. Compile and run, stdin, exit code, timing, timeout, output cap, memory limit, structured diagnostics (file/line/column) |
| Compiler pipeline | Hand-written lexer, recursive-descent parser, AST, semantic analysis, symbol table, three-address IR, visualised stage by stage. Full pipeline for **MiniC**; lexical analysis for Python/C++/Java |
| Optimiser | Constant folding, constant propagation, algebraic simplification, dead-code and unreachable-code elimination, common-subexpression elimination (IR). Preview and *separate* confirmed Apply; before/after diff; no performance claims |
| Security | Python AST analysis with taint tracking plus heuristics for C/C++/Java/web patterns. Findings carry severity, line, snippet, explanation, fix, CWE and an **evidence label** (AST / AST+taint / heuristic) |
| Projects | SQLite persistence, multiple files, version history with restore, rename/delete, ZIP export |
| Reports | PDF export of source, pipeline results, security findings and optimisation |
| AI (optional) | Explain code/errors/findings, suggest fixes/optimisations, generate docs, Q&A via local Ollama. Everything else works without it |
| Dashboard | All numbers come from the database (nothing hard-coded) |
| Browser-only demo | `npm run build:static` builds a version that needs no server: the compiler pipeline, optimiser, scanner and MiniC programs run in the visitor's browser via Pyodide (see docs/DEPLOY.md) |
| Themes | Dark, Light, or follow the operating system (sidebar toggle or Settings → Appearance). The code editor switches with it (Settings → Editor → Theme → Auto) |

## Requirements

| Component | Needed for | Notes |
|---|---|---|
| **Python 3.10 - 3.13** | the backend, Python execution | tick "Add python.exe to PATH" when installing |
| **Node.js 18+** (LTS) | building the frontend | tested with Node 22 |
| **g++ / clang++** | C++ execution | optional. Windows: MinGW-w64 (MSYS2 `ucrt64` or winlibs), add its `bin` to PATH |
| **JDK 17+** (`javac` + `java`) | Java execution | optional. Set `JAVA_HOME` or PATH |
| Ollama | AI assistant | optional, <https://ollama.com>, e.g. `ollama pull qwen2.5-coder:7b` |

## Quick start (Windows 10/11)

1. Extract the ZIP.
2. Double-click **`setup.bat`** once (creates a virtual environment, installs dependencies, builds the UI; needs internet).
3. Double-click **`start.bat`**; the browser opens <http://127.0.0.1:8000>.

`start-dev.bat` runs backend (auto-reload) + Vite dev server (hot reload) on <http://127.0.0.1:5173>.
Linux/macOS/WSL: `scripts/setup.sh` then `scripts/start.sh`.

## Using it

* **Workspace**: write code, press **Ctrl+Enter** to run. *Compile*, *Analyse* (compiler pipeline), *Scan* (security), *Optimise*, *AI* are in the toolbar; results open in the right panel, output in the terminal (Problems tab is clickable and jumps to the line).
* **MiniC** is the language the whole pipeline understands. Choose *MiniC* in the language list (or "New MiniC file" on the dashboard) to see tokens, AST, symbol table, IR and optimisations. See [docs/COMPILER.md](docs/COMPILER.md).
* **Optimiser**: *Preview optimised output* never touches your code; *Apply to editor* asks for confirmation and can be undone.
* **Save** stores a project in SQLite (`backend/data/secureai.db`); data survives restarts.

## Project structure

```
SecureAI-Compiler/
├── backend/
│   ├── app/
│   │   ├── api/          REST routers (system, execution, analysis, projects, ai, reports)
│   │   ├── compiler/     lexer, parser, AST, semantic analysis, IR, interpreter, pipeline
│   │   ├── optimizer/    source-level (AST) and IR optimisers
│   │   ├── security/     rule registry + scanner (Python AST + text heuristics)
│   │   ├── services/     executor, sandbox (+Windows Job Object), toolchain, AI, reports, templates
│   │   ├── models/ schemas/ database/ core/   SQLAlchemy models, Pydantic schemas, engine, settings
│   │   └── main.py       FastAPI app (also serves the built frontend)
│   ├── tests/            pytest suites (168 tests)
│   └── requirements.txt
├── frontend/             React + Vite + Monaco (src/{components,pages,editor,services,hooks,layouts,styles}, 11 UI tests)
├── docs/                 COMPILER.md, SECURITY.md, API.md, TESTING.md
├── scripts/              setup.sh, start.sh, verify.sh / verify.bat
├── setup.bat  start.bat  start-dev.bat  .env.example  LICENSE
```

## Configuration

Copy `.env.example` to `.env` (setup does this). All variables use the `SECUREAI_` prefix: timeouts, memory limit, output cap, toolchain paths, Ollama endpoint/model, sandbox mode.
Timeouts, memory, toolchain paths and AI settings can also be changed in **Settings** (stored in the database).

## Security model (summary: details in [docs/SECURITY.md](docs/SECURITY.md))

* User code **never runs inside the API process**; each compile/run is a separate worker process in a fresh temporary directory.
* Isolation depends on the OS, and the app tells you which level is active (Dashboard, Settings, every run):
  * **Linux with bubblewrap** (`bubblewrap` package): namespaces, no network, read-only system directories, private `/work` and `/tmp`, host files invisible, resource limits via `prlimit`.
  * **Windows**: Job Object (memory cap, process-count cap, kill-on-close). **No file-system or network isolation.** Run only code you trust. For real isolation run the backend in WSL2 or Docker with bubblewrap.
* A timeout alone is not described or treated as a sandbox.
* The API has **no authentication** and binds to `127.0.0.1`. Do not expose it to a network.

## Deploying a public demo
See [docs/DEPLOY.md](docs/DEPLOY.md). The recommended free option is the **browser-only demo** on Netlify or GitHub Pages (no server). A Docker/server-hosted copy must run in **public demo mode** because the full app executes arbitrary code and has no login.

## Testing

`scripts/verify.sh` (or `scripts\verify.bat`) runs the backend suite and builds the frontend. The UI integration tests (`cd frontend && npm test`) need a running backend on port 8000. See [docs/TESTING.md](docs/TESTING.md).

## Known limitations

* **Windows was not executed during development.** The code was developed and tested on Linux (Python 3.12, Node 22, g++ 13, OpenJDK 21). `setup.bat`, `start.bat`, the Windows Job Object sandbox (`sandbox_win.py`) and Windows path handling are written against documented APIs but **untested**; the POSIX scripts mirror them and were tested.
* The UI was verified with automated jsdom tests against the real backend (Monaco replaced by a textarea there) and a production build, but **not visually in a real browser**; layout/responsiveness has not been eyeballed.
* The full compiler pipeline and the optimiser cover **MiniC only** (a documented C-like subset). Python/C++/Java get lexical analysis; other stages report "unsupported".
* Security findings are static-analysis **indications**. Python gets AST + simple intra-file taint tracking; C/C++/Java use regular-expression heuristics (false positives and negatives are expected). No cross-function/cross-file data flow; no claim of complete coverage.
* The "terminal" is a program console (output, problems, stdin box), not an interactive shell.
* Optimiser metrics are structural counts (lines, AST nodes, IR instructions). No run-time speed-up is claimed because none is measured.
* C/C++ `#include` and Java imports inside the sandbox can read the read-only system directories; on non-bubblewrap levels compilers can read host files.
* Fork-bomb resilience: with bubblewrap the PID namespace is killed with the worker; on other levels descendants are killed at timeout (process group / Job Object) but there is no hard process-count limit on Linux without bubblewrap.
* Python 3.14 is not supported by the pinned dependency versions.
