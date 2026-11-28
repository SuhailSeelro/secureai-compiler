# Security notes

## 1. Code execution isolation
Every run is a separate OS process started by `services/executor.py` in a new temporary directory, never inside the API process.
`services/sandbox.py` selects the strongest mechanism available and reports it (`GET /api/compiler/status`, shown in the UI):

| Level | Mechanism | Network | File system | Memory | Process cleanup |
|---|---|---|---|---|---|
| `bubblewrap` (Linux) | user/pid/net/ipc/uts namespaces, read-only `/usr /lib /bin /etc`, private writable `/work` and tmpfs `/tmp`, `--die-with-parent`, `prlimit` | blocked | host hidden / read-only | `RLIMIT_AS` (Python/C++), `-Xmx` (Java) | PID namespace killed with the worker |
| `namespaces` (Linux) | `unshare -n` + `prlimit` | blocked | **not restricted** | yes | process group kill |
| `job-object` (Windows) | Job Object | **not restricted** | **not restricted** | per-process cap | kill-on-close, active-process cap |
| `resource-limits` | timeout / limits only | no | no | limited | process group kill |

Only the `bubblewrap` level is treated as isolated; every other level is reported with `trusted_local_only: true` and the UI warns that only trusted code should be run. A timeout is never presented as a sandbox.
Verified by tests on the bubblewrap level: outbound network blocked, `/home` and the project directory invisible, system directories read-only, a 900 MB allocation refused, infinite loops and output floods killed, each run starts with an empty directory, backend packages (`fastapi`, `sqlalchemy`) are not importable by user code.
Python user code runs under the *base* interpreter with `-E -s` (not the backend's virtual environment).

Further limits: run/compile timeouts, 200 kB output cap, source size cap, max 20 files, strict file-name validation (no paths), at most 2 concurrent runs (others get HTTP 429).

## 2. API
No authentication, bound to `127.0.0.1`, CORS limited to the local dev origins. The Settings API can change toolchain paths, which is equivalent to choosing what gets executed; this is acceptable for a single-user local tool and **unsafe on a shared server**.

## 3. Static analysis
See `backend/app/security/scanner.py`. Every finding states its evidence: `ast` (structural match in the parsed Python tree), `ast+taint` (argument derived from `input()`, `sys.argv`, `request.*`, via flow-insensitive intra-file tracking) or `heuristic` (regular expression). Findings are *indications*, not proofs of exploitability; absence of findings is not proof of safety.
