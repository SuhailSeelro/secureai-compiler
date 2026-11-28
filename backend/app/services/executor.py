"""Real code execution in isolated worker processes (never inside the FastAPI process).

Python  -> base interpreter, `-E -s` (no env vars / user site)         [run]  + py_compile [compile]
C++     -> g++/clang++ -std=c++17, then the produced executable        [compile + run]
Java    -> javac, then java -cp                                         [compile + run]
MiniC   -> own front end (compile) + tree-walking interpreter worker   [compile + run]
Every external process goes through services.sandbox (see its docstring for what is and is not isolated).
"""
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from app.core.config import get_settings, BACKEND_DIR
from app.services import sandbox, toolchain

NAME_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_\-.]{0,62}$")
EXT = {"python": (".py",), "cpp": (".cpp", ".cc", ".cxx", ".h", ".hpp", ".hh"), "java": (".java",), "minic": (".mc",)}
SIGNALS = {signal.SIGSEGV: "SIGSEGV (segmentation fault)", signal.SIGABRT: "SIGABRT (aborted)", signal.SIGFPE: "SIGFPE (arithmetic exception)",
           signal.SIGKILL: "SIGKILL (killed - memory/CPU limit or timeout)", signal.SIGXCPU: "SIGXCPU (CPU time limit exceeded)",
           signal.SIGXFSZ: "SIGXFSZ (file size limit exceeded)", signal.SIGBUS: "SIGBUS (bus error)"} if hasattr(signal, "SIGXCPU") else {}
WIN_CODES = {0xC0000005: "access violation (segmentation fault)", 0xC00000FD: "stack overflow", 0xC0000094: "integer division by zero", 0xC0000409: "stack buffer overrun"}
MINIC_FILES = ["__init__.py", "compiler/__init__.py", "compiler/lexer.py", "compiler/parser.py", "compiler/ast_nodes.py",
               "compiler/consts.py", "compiler/semantic.py", "compiler/interpreter.py", "compiler/runner.py"]


class ExecutionError(Exception):
    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.message, self.status_code = message, status_code


_sem = None
_sem_lock = threading.Lock()


def _semaphore():
    global _sem
    with _sem_lock:
        if _sem is None:
            _sem = threading.BoundedSemaphore(get_settings().max_concurrent_runs)
        return _sem


# ------------------------------------------------------------------------------------------ validation
def validate_files(language, files, entry):
    s = get_settings()
    if language not in EXT:
        raise ExecutionError(f"Unsupported language '{language}'")
    if not files:
        raise ExecutionError("No source files supplied")
    if len(files) > s.max_files:
        raise ExecutionError(f"Too many files (max {s.max_files})")
    names, total = set(), 0
    for f in files:
        n = f["name"]
        if not NAME_RE.match(n) or ".." in n or not n.lower().endswith(EXT[language]):
            raise ExecutionError(f"Invalid file name '{n}' for {language} (allowed extensions: {', '.join(EXT[language])})")
        if n.lower() in names:
            raise ExecutionError(f"Duplicate file name '{n}'")
        names.add(n.lower())
        total += len(f["content"].encode("utf-8", "replace"))
    if total > s.max_code_bytes:
        raise ExecutionError(f"Source too large ({total} bytes, max {s.max_code_bytes})", 413)
    if language == "minic" and len(files) != 1:
        raise ExecutionError("MiniC supports a single source file")
    entry = entry or files[0]["name"]
    if entry.lower() not in names:
        raise ExecutionError(f"Entry file '{entry}' is not among the supplied files")
    return next(f["name"] for f in files if f["name"].lower() == entry.lower())


# ------------------------------------------------------------------------------------------ process runner
def _child_env(workdir):
    if sys.platform == "win32":
        keep = {k: os.environ[k] for k in ("SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT", "PATH") if k in os.environ}
        keep.update(TEMP=workdir, TMP=workdir, USERPROFILE=workdir, HOME=workdir, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
        return keep
    return {"PATH": os.environ.get("PATH", sandbox.SAFE_PATH), "HOME": workdir, "TMPDIR": workdir, "LANG": "C.UTF-8",
            "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}


def _with_path(env: dict, prepend: str | None) -> dict:
    """Return a copy of env with `prepend` first in PATH. MinGW/MSYS2 tools (cc1plus, as, ld) and the programs they build
    need the compiler's own bin directory on PATH to find DLLs such as libmpc-3.dll or libstdc++-6.dll."""
    if not prepend:
        return env
    env = dict(env)
    env["PATH"] = prepend + os.pathsep + env.get("PATH", "")
    return env


def _pump(stream, buf, cap, state, kill):
    total = 0
    try:
        while True:
            chunk = stream.read1(8192)
            if not chunk:
                break
            room = cap - sum(len(b) for b in buf)
            if room > 0:
                buf.append(chunk[:room])
            total += len(chunk)
            if total > cap and not state["over"]:
                state["over"] = True
                kill()
    except (OSError, ValueError):
        pass


def run_process(cmd, workdir, *, stdin_bytes=None, timeout, memory_mb=None, max_procs=8, extra_ro=(), path_prepend=None):
    """Run one sandboxed process. `cmd` uses paths relative to the working directory (or absolute tool paths)."""
    s = get_settings()
    cap = s.max_output_bytes
    job = None
    kwargs = {}
    if sys.platform == "win32":
        final, cwd = cmd, workdir
        kwargs["creationflags"] = 0x08000000 | 0x00000200  # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
        env = _with_path(_child_env(workdir), path_prepend)
        try:
            from app.services.sandbox_win import Job
            job = Job(memory_mb, max_procs)
        except Exception:
            job = None
    else:
        final, cwd, aliased = sandbox.wrap_command(cmd, workdir, memory_mb=memory_mb, cpu_seconds=int(timeout) + 2, extra_ro=list(extra_ro))
        env = {"PATH": sandbox.SAFE_PATH, "LANG": "C.UTF-8"} if aliased else _with_path(_child_env(workdir), path_prepend)
        kwargs["start_new_session"] = True
    start = time.perf_counter()
    try:
        proc = subprocess.Popen(final, cwd=cwd, env=env, stdin=subprocess.PIPE if stdin_bytes is not None else subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kwargs)
    except OSError as e:
        if job:
            job.close()
        return {"exit_code": None, "stdout": "", "stderr": f"Failed to start process: {e}\n", "timed_out": False, "truncated": False, "duration_ms": 0.0, "signal": None}
    if job and not job.assign(proc):
        job.close()
        job = None

    def kill():
        try:
            if job:
                job.terminate()
            if sys.platform == "win32":
                proc.kill()
            else:
                os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError, OSError):
            pass

    out_b, err_b, state = [], [], {"over": False}
    threads = [threading.Thread(target=_pump, args=(proc.stdout, out_b, cap, state, kill), daemon=True),
               threading.Thread(target=_pump, args=(proc.stderr, err_b, cap, state, kill), daemon=True)]
    if stdin_bytes is not None:
        def feed():
            try:
                proc.stdin.write(stdin_bytes)
                proc.stdin.close()
            except (BrokenPipeError, OSError, ValueError):
                pass
        threads.append(threading.Thread(target=feed, daemon=True))
    for t in threads:
        t.start()
    timed_out = False
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        kill()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:  # pragma: no cover
            pass
    # the main process has exited; make sure no orphaned descendants survive, then drain the pipes
    kill()
    for t in threads:
        t.join(timeout=3)
    duration = (time.perf_counter() - start) * 1000
    if job:
        job.close()
    for p in (proc.stdout, proc.stderr):
        try:
            p.close()
        except Exception:
            pass
    rc = proc.returncode
    sig = None
    if rc is not None and rc < 0:
        sig = SIGNALS.get(-rc, f"signal {-rc}")
    elif rc is not None and sys.platform == "win32" and (rc & 0xFFFFFFFF) in WIN_CODES:
        sig = WIN_CODES[rc & 0xFFFFFFFF]
    elif rc is not None and rc > 128 and sys.platform != "win32" and (rc - 128) in SIGNALS:
        sig = f"{SIGNALS[rc - 128]}, inferred from exit code {rc}"
    return {"exit_code": rc, "stdout": b"".join(out_b).decode("utf-8", "replace"), "stderr": b"".join(err_b).decode("utf-8", "replace"),
            "timed_out": timed_out, "truncated": state["over"], "duration_ms": round(duration, 1), "signal": sig}


# ------------------------------------------------------------------------------------------ diagnostics
GCC_RE = re.compile(r"^(?P<file>[^\s:][^:\n]*):(?P<line>\d+):(?P<col>\d+): (?P<sev>fatal error|error|warning): (?P<msg>.*)$", re.M)
JAVAC_RE = re.compile(r"^(?P<file>[^\s:][^:\n]*\.java):(?P<line>\d+): (?P<sev>error|warning): (?P<msg>.*)$", re.M)
PY_FRAME = re.compile(r'File "(?P<file>[^"]+)", line (?P<line>\d+)')
MC_RE = re.compile(r"^(?P<kind>\w+) error at (?:line )?(?P<line>\d+)(?::(?P<col>\d+))?: (?P<msg>.*)$", re.M)


def parse_diagnostics(language, text, files):
    out, names = [], {f["name"] for f in files}
    def add(file, line, col, sev, msg):
        base = os.path.basename(file)
        out.append({"file": base if base in names else (sorted(names)[0] if len(names) == 1 else base), "line": int(line), "column": int(col or 1),
                    "severity": "error" if "error" in sev else "warning", "message": msg.strip()})
    if language == "cpp":
        for m in GCC_RE.finditer(text):
            add(m["file"], m["line"], m["col"], m["sev"], m["msg"])
    elif language == "java":
        lines = text.splitlines()
        for i, l in enumerate(lines):
            m = JAVAC_RE.match(l)
            if m:
                col = 1
                if i + 2 < len(lines) and lines[i + 2].strip() == "^":
                    col = lines[i + 2].index("^") + 1
                add(m["file"], m["line"], col, m["sev"], m["msg"])
    elif language == "python":
        frames = [m for m in PY_FRAME.finditer(text) if os.path.basename(m["file"]) in names]
        msgs = [l for l in text.strip().splitlines() if l.strip()]
        if frames and msgs:
            f = frames[-1]
            add(f["file"], f["line"], 1, "error", msgs[-1])
    elif language == "minic":
        for m in MC_RE.finditer(text):
            add(next(iter(names)), m["line"], m["col"], "error", f"{m['kind']}: {m['msg']}")
    return out[:100]


# ------------------------------------------------------------------------------------------ orchestration
def _clean_paths(text, workdir):
    for variant in {workdir, workdir.replace("\\", "/"), "/work"}:
        text = text.replace(variant + os.sep, "").replace(variant + "/", "").replace(variant, "")
    return text


def _status_of(compile_res, run_res):
    if compile_res and compile_res["exit_code"] != 0:
        return "compile_error"
    if run_res is None:
        return "success"
    if run_res["timed_out"]:
        return "timeout"
    if run_res["truncated"]:
        return "output_limit"
    return "success" if run_res["exit_code"] == 0 else "runtime_error"


def _java_main(files, entry):
    pk = lambda src: (re.search(r"^\s*package\s+([\w.]+)\s*;", src, re.M) or [None, None])[1]  # noqa: E731
    order = sorted(files, key=lambda f: f["name"] != entry)
    for f in order:
        if re.search(r"\bstatic\s+void\s+main\s*\(", f["content"]):
            m = re.search(r"\b(?:public\s+)?(?:final\s+|abstract\s+)*(?:class|interface|enum|record)\s+(\w+)", f["content"])
            cls = Path(f["name"]).stem if re.search(rf"public\s+(?:final\s+)?class\s+{re.escape(Path(f['name']).stem)}\b", f["content"]) else (m[1] if m else Path(f["name"]).stem)
            p = pk(f["content"])
            return f"{p}.{cls}" if p else cls
    return None


def execute(language, files, entry=None, stdin="", mode="run"):
    """Compile (when applicable) and run. Returns a result dict; raises ExecutionError for invalid requests."""
    s = get_settings()
    entry = validate_files(language, files, entry)
    if not toolchain.language_ready(language):
        raise ExecutionError(f"The toolchain for {language} was not found on this machine. See Settings > Toolchain.", 503)
    sem = _semaphore()
    if not sem.acquire(timeout=5):
        raise ExecutionError("The execution service is busy; try again in a moment", 429)
    workdir = tempfile.mkdtemp(prefix="secureai_")
    try:
        for f in files:
            Path(workdir, f["name"]).write_text(f["content"], encoding="utf-8", newline="")
        return _execute_in(language, files, entry, stdin, mode, workdir, s)
    finally:
        sem.release()
        for _ in range(5):
            shutil.rmtree(workdir, ignore_errors=True)
            if not os.path.exists(workdir):
                break
            time.sleep(0.2)


def _execute_in(language, files, entry, stdin, mode, workdir, s):
    py = toolchain.base_python()
    compile_res = run_res = None
    run_cmd = None
    run_path = None
    extra, mem = [], s.exec_memory_mb
    stdin_bytes = stdin.encode("utf-8", "replace") if stdin else None
    names = [f["name"] for f in files]
    t_compile, t_run = s.compile_timeout_seconds, s.exec_timeout_seconds
    exe_win = sys.platform == "win32"

    if language == "python":
        extra = sandbox.tool_prefixes(py)
        syntax_check = "import sys\nfor f in sys.argv[1:]:\n    compile(open(f, encoding='utf-8').read(), f, 'exec')"
        compile_res = run_process([py, "-E", "-s", "-B", "-c", syntax_check, *names], workdir, timeout=t_compile, memory_mb=None, extra_ro=extra)
        run_cmd = [py, "-E", "-s", "-B", "-X", "utf8", "-u", entry]
    elif language == "cpp":
        gxx = toolchain.find_gxx()
        extra = sandbox.tool_prefixes(gxx)
        out = "program.exe" if exe_win else "program"
        srcs = [n for n in names if n.lower().endswith((".cpp", ".cc", ".cxx"))]
        if not srcs:
            raise ExecutionError("No C++ source files (.cpp/.cc/.cxx) supplied")
        gxx_dir = os.path.dirname(os.path.abspath(gxx)) if exe_win else None
        static = ["-static-libgcc", "-static-libstdc++"] if exe_win else []
        compile_res = run_process([gxx, "-std=c++17", "-O1", "-Wall", "-Wextra", "-fno-diagnostics-color", *static, "-o", out, *srcs], workdir,
                                  timeout=t_compile, extra_ro=extra, max_procs=64, path_prepend=gxx_dir)
        run_cmd = [os.path.join(workdir, out) if exe_win else "./" + out]  # Windows resolves relative exe names against the parent's cwd
        run_path = gxx_dir
    elif language == "java":
        javac, java = toolchain.find_javac(), toolchain.find_java()
        extra = sandbox.tool_prefixes(javac, java)
        main = _java_main(files, entry)
        compile_res = run_process([javac, "-encoding", "UTF-8", "-Xlint:all", "-d", "classes", *names], workdir, timeout=t_compile, extra_ro=extra, max_procs=64)
        if compile_res["exit_code"] == 0 and main is None:
            compile_res["exit_code"] = 1
            compile_res["stderr"] += "No class with 'public static void main(String[] args)' was found.\n"
        run_cmd = [java, "-Xmx256m", "-XX:+UseSerialGC", "-XX:TieredStopAtLevel=1", "-cp", "classes", main or "Main"]
        mem = 1024 if exe_win else None  # the JVM reserves address space: bound the heap with -Xmx instead of RLIMIT_AS
    else:  # minic
        from app.compiler.pipeline import analyze_source
        rep = analyze_source(files[0]["content"], "minic", optimize=False)
        errs = [f"Lexical error at {e['line']}:{e['column']}: {e['message']}" for e in rep["lex_errors"]]
        errs += [f"Syntax error at {e['line']}:{e['column']}: {e['message']}" for e in rep["syntax_errors"]]
        errs += [f"Semantic error at {d['line']}:{d['column']}: {d['message']}" for d in rep["diagnostics"] if d["severity"] == "error"]
        compile_res = {"exit_code": 1 if errs else 0, "stdout": "", "stderr": "\n".join(errs) + ("\n" if errs else ""), "timed_out": False,
                       "truncated": False, "duration_ms": 0.0, "signal": None}
        if not errs and mode == "run":
            for rel in MINIC_FILES:  # copy only the interpreter front end; the backend directory stays invisible to the worker
                dst = Path(workdir, "app", rel)
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(BACKEND_DIR / "app" / rel, dst)
            extra = sandbox.tool_prefixes(py)
            run_cmd = [py, "-E", "-s", "-B", "-c", "import sys; sys.path.insert(0, '.'); from app.compiler.runner import main; main()"]
            stdin_bytes = files[0]["content"].encode("utf-8")

    if compile_res and compile_res["exit_code"] == 0 and mode == "run" and run_cmd:
        run_res = run_process(run_cmd, workdir, stdin_bytes=stdin_bytes, timeout=t_run, memory_mb=mem, extra_ro=extra, max_procs=8, path_prepend=run_path)

    for r in (compile_res, run_res):
        if r:
            r["stdout"], r["stderr"] = _clean_paths(r["stdout"], workdir), _clean_paths(r["stderr"], workdir)
    if language == "python" and compile_res:  # hide the internal syntax-check wrapper frame
        compile_res["stderr"] = re.sub(r'Traceback \(most recent call last\):\n  File "<string>", line \d+, in <module>\n', "", compile_res["stderr"])
    status = _status_of(compile_res, run_res)
    diag_text = (compile_res["stderr"] if status == "compile_error" or (compile_res and compile_res["stderr"]) else "") + (run_res["stderr"] if run_res else "")
    diagnostics = parse_diagnostics(language, compile_res["stderr"] if compile_res else "", files) if status == "compile_error" or language in ("cpp", "java") else []
    if run_res and run_res["exit_code"] not in (0, None) and not diagnostics:
        diagnostics = parse_diagnostics(language, run_res["stderr"], files)
    stderr = (compile_res["stderr"] if compile_res and (status == "compile_error" or language in ("cpp", "java")) else "") + (run_res["stderr"] if run_res else "")
    if run_res and run_res["signal"]:
        stderr += f"\n[process terminated by {run_res['signal']}]\n"
    if run_res and run_res["timed_out"]:
        stderr += f"\n[timed out after {s.exec_timeout_seconds} s and was killed]\n"
    if run_res and run_res["truncated"]:
        stderr += f"\n[output exceeded {s.max_output_bytes} bytes; process killed]\n"
    total_ms = (compile_res["duration_ms"] if compile_res else 0) + (run_res["duration_ms"] if run_res else 0)
    return {
        "language": language, "entry": entry, "mode": mode, "status": status,
        "compile": ({"status": "success" if compile_res["exit_code"] == 0 else "failed", "exit_code": compile_res["exit_code"],
                     "duration_ms": compile_res["duration_ms"], "output": compile_res["stderr"] or compile_res["stdout"]} if compile_res else None),
        "run": ({"exit_code": run_res["exit_code"], "duration_ms": run_res["duration_ms"], "timed_out": run_res["timed_out"],
                 "signal": run_res["signal"]} if run_res else None),
        "stdout": run_res["stdout"] if run_res else "", "stderr": stderr,
        "exit_code": (run_res["exit_code"] if run_res else (compile_res["exit_code"] if compile_res else None)),
        "duration_ms": round(total_ms, 1), "timed_out": bool(run_res and run_res["timed_out"]),
        "truncated": bool(run_res and run_res["truncated"]), "diagnostics": diagnostics,
        "sandbox": sandbox.detect_sandbox()["level"],
    }
