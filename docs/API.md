# REST API (prefix `/api`; interactive docs at `/docs`)

| Method & path | Purpose |
|---|---|
| `GET /health` | liveness + database check |
| `GET /compiler/status[?refresh=true]` | detected toolchain, languages, sandbox level, limits |
| `GET /templates` | starter templates |
| `GET /dashboard` | real statistics, recent projects/activity |
| `POST /execute` | compile (if needed) and run. Body: `{language, files:[{name,content}] \| code, entry?, stdin?, project_id?}` |
| `POST /compile` | compile / syntax-check only |
| `GET /executions` `GET /executions/{id}` `DELETE /executions` | execution history |
| `POST /analysis/lex` `/syntax` `/ast` `/semantic` `/symbols` `/ir` `/optimize` `/pipeline` | compiler stages. Body `{language, code}`. 501 for stages not implemented for the language; 422 when an earlier stage failed |
| `POST /security/scan` · `GET /security/scans[/{id}]` · `DELETE /security/scans` | security scanning and history |
| `GET/POST /projects` · `GET/PUT/DELETE /projects/{id}` | project CRUD |
| `GET /projects/{id}/history[/{vid}]` · `POST /projects/{id}/restore/{vid}` · `GET /projects/{id}/export` | versions, restore, ZIP |
| `GET/PUT /settings` | limits, toolchain paths, Ollama settings |
| `GET /ai/status[?endpoint=]` · `POST /ai/assist` | Ollama connection test and assistance (503 if unavailable) |
| `POST /reports/pdf` | PDF report |

Status codes: 200/201/204 success; 400 invalid execution request; 404 not found; 413 source too large; 422 validation / blocked stage; 429 busy; 501 unsupported for the language; 503 toolchain or Ollama unavailable.
Execution results always return HTTP 200 with a `status` of `success | compile_error | runtime_error | timeout | output_limit`.
