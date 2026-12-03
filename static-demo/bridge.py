"""Python side of the browser-only demo. Runs inside Pyodide (WebAssembly) in a Web Worker.

`handle(method, path, body_json)` mimics the subset of the FastAPI REST API that the demo supports and returns
a JSON string {"status": int, "body": {...}}. It reuses the *same* compiler, optimiser and scanner modules as the server
(backend/app/compiler, optimizer, security); only the thin routing below is duplicated, and backend/tests/test_static_bridge.py
checks that both produce identical results. Nothing here touches the file system, network or any server.
"""
import json
import re
import time

from app.compiler.interpreter import Interpreter, MiniRuntimeError
from app.compiler.pipeline import analyze_source
from app.security.scanner import scan_code
from app.services.templates import get_templates

LANGS = ("python", "cpp", "java", "minic")
MAX_CODE = 200_000
MAX_OUTPUT = 200_000
MAX_STEPS = 1_000_000
MINIC_NOT_SUPPORTED = ("Running or compiling Python, C++ and Java is not available in the browser demo (it needs a compiler or interpreter "
                       "on a server). MiniC programs can be run here; use the full app on your own computer for the other languages.")


class Http(Exception):
    def __init__(self, status, detail, errors=None):
        super().__init__(detail)
        self.status, self.detail, self.errors = status, detail, errors


def _bad_language():
    msg = "Input should be 'python', 'cpp', 'java' or 'minic'"
    return Http(422, f"language: {msg}", [{"loc": ["language"], "msg": msg, "type": "literal_error"}])


def _language_and_code(body):
    lang = body.get("language")
    if lang not in LANGS:
        raise _bad_language()
    code = body.get("code")
    if not isinstance(code, str):
        raise Http(422, "code: Input should be a valid string", [{"loc": ["code"], "msg": "Input should be a valid string", "type": "string_type"}])
    if len(code) > MAX_CODE:
        msg = f"String should have at most {MAX_CODE} characters"
        raise Http(422, f"code: {msg}", [{"loc": ["code"], "msg": msg, "type": "string_too_long"}])
    return lang, code


def _need_full(rep):
    if not rep["full_pipeline"]:
        raise Http(501, rep["notes"][0] if rep["notes"] else "Not implemented for this language")


def _blocked(rep, stage):
    st = {s["id"]: s for s in rep["stages"]}
    if stage in st and st[stage]["status"] == "ok":
        return
    errs = ([("Lexical", e) for e in rep["lex_errors"]] + [("Syntax", e) for e in rep["syntax_errors"]]
            + [("Semantic", d) for d in rep["diagnostics"] if d["severity"] == "error"])
    if errs:
        kind, e = errs[0]
        more = f" (+{len(errs) - 1} more)" if len(errs) > 1 else ""
        raise Http(422, f"Cannot run '{stage}': {kind.lower()} error at line {e['line']}: {e['message']}{more}")
    raise Http(422, f"Cannot run '{stage}': an earlier stage did not complete")


def _analysis(stage, body):
    lang, code = _language_and_code(body)
    rep = analyze_source(code, lang, optimize=(stage in ("optimize", "pipeline")))
    if stage == "pipeline":
        return rep
    if stage == "lex":
        return {"language": lang, "tokens": rep["tokens"], "errors": rep["lex_errors"], "token_counts": rep["token_counts"]}
    _need_full(rep)
    if stage == "syntax":
        return {"language": lang, "ok": not rep["lex_errors"] and not rep["syntax_errors"], "lex_errors": rep["lex_errors"],
                "syntax_errors": rep["syntax_errors"], "ast_nodes": rep["stages"][1]["summary"] if len(rep["stages"]) > 1 else ""}
    if stage == "ast":
        if rep["ast"] is None:
            raise Http(422, "No AST: the source has lexical or syntax errors")
        return {"language": lang, "ast": rep["ast"]}
    if stage == "semantic":
        if rep["ast"] is None:
            raise Http(422, "Cannot run semantic analysis: the source has lexical or syntax errors")
        return {"language": lang, "diagnostics": rep["diagnostics"], "symbols": rep["symbols"], "ok": not any(d["severity"] == "error" for d in rep["diagnostics"])}
    if stage == "symbols":
        _blocked(rep, "syntax")
        return {"language": lang, "symbols": rep["symbols"]}
    if stage == "ir":
        _blocked(rep, "ir")
        return {"language": lang, "ir": rep["ir"]}
    if stage == "optimize":
        _blocked(rep, "optimize")
        return {"language": lang, **rep["optimization"]}
    raise Http(404, f"Unknown API route /api/analysis/{stage}")


def _execute(mode, body):
    lang = body.get("language")
    if lang not in LANGS:
        raise _bad_language()
    files = body.get("files")
    if not files:
        if body.get("code") is None:
            raise Http(422, "Provide either 'files' or 'code'")
        files = [{"name": body.get("entry") or "main.mc", "content": body["code"]}]
    if lang != "minic":
        raise Http(400, MINIC_NOT_SUPPORTED)
    if len(files) != 1:
        raise Http(400, "MiniC supports a single source file")
    f = files[0]
    name, code = f["name"], f["content"]
    if not re.match(r"^[A-Za-z0-9_][A-Za-z0-9_\-.]{0,62}$", name) or not name.lower().endswith(".mc"):
        raise Http(400, f"Invalid file name '{name}' for minic (allowed extensions: .mc)")
    if len(code) > MAX_CODE:
        raise Http(413, f"Source too large ({len(code)} bytes, max {MAX_CODE})")

    t0 = time.perf_counter()
    rep = analyze_source(code, "minic", optimize=False)
    errs = [("Lexical", e) for e in rep["lex_errors"]] + [("Syntax", e) for e in rep["syntax_errors"]]
    errs += [("Semantic", d) for d in rep["diagnostics"] if d["severity"] == "error"]
    compile_ms = round((time.perf_counter() - t0) * 1000, 1)
    stderr = "".join(f"{k} error at {e['line']}:{e['column']}: {e['message']}\n" for k, e in errs)
    diagnostics = [{"file": name, "line": e["line"], "column": e["column"], "severity": "error", "message": f"{k}: {e['message']}"} for k, e in errs][:100]
    result = {"language": "minic", "entry": name, "mode": mode, "sandbox": "browser", "diagnostics": diagnostics, "timed_out": False, "truncated": False,
              "compile": {"status": "failed" if errs else "success", "exit_code": 1 if errs else 0, "duration_ms": compile_ms, "output": stderr}}
    if errs:
        return {**result, "status": "compile_error", "run": None, "stdout": "", "stderr": stderr, "exit_code": 1, "duration_ms": compile_ms}
    if mode == "compile":
        return {**result, "status": "success", "run": None, "stdout": "", "stderr": "", "exit_code": 0, "duration_ms": compile_ms}

    # the AST was annotated by analyze_source's own analysis; analyse again here to get the tree + symbols for the interpreter
    from app.compiler.parser import parse
    from app.compiler.semantic import analyze
    tree, _, _, _ = parse(code)
    symbols, _ = analyze(tree)
    out, size, state = [], [0], {"over": False}

    def write(text):
        size[0] += len(text)
        if size[0] > MAX_OUTPUT:
            state["over"] = True
            raise MiniRuntimeError(f"Output exceeded {MAX_OUTPUT} bytes", 0)
        out.append(text)

    t1 = time.perf_counter()
    exit_code, run_err = 0, ""
    try:
        Interpreter(tree, symbols, write, MAX_STEPS).run()
    except MiniRuntimeError as e:
        exit_code = 1
        run_err = f"Runtime error at line {e.line}: {e.msg}\n" if not state["over"] else f"\n[output exceeded {MAX_OUTPUT} bytes; program stopped]\n"
    run_ms = round((time.perf_counter() - t1) * 1000, 1)
    status = "output_limit" if state["over"] else ("runtime_error" if exit_code else "success")
    return {**result, "status": status, "truncated": state["over"], "stdout": "".join(out), "stderr": run_err, "exit_code": exit_code,
            "run": {"exit_code": exit_code, "duration_ms": run_ms, "timed_out": False, "signal": None}, "duration_ms": round(compile_ms + run_ms, 1)}


def _route(method, path, body):
    if path.startswith("/analysis/") and method == "POST":
        return 200, _analysis(path[len("/analysis/"):], body)
    if path == "/security/scan" and method == "POST":
        lang, code = _language_and_code(body)
        return 200, {"id": None, **scan_code(code, lang)}   # nothing is stored
    if path == "/templates" and method == "GET":
        return 200, get_templates()
    if path in ("/execute", "/compile") and method == "POST":
        return 200, _execute("run" if path == "/execute" else "compile", body)
    raise Http(404, f"Unknown API route /api{path}")


def handle(method, path, body_json=""):
    """Entry point called from JavaScript. Never raises."""
    try:
        status, payload = _route(method.upper(), path, json.loads(body_json) if body_json else {})
    except Http as e:
        status, payload = e.status, ({"detail": e.detail, "errors": e.errors} if e.errors else {"detail": e.detail})
    except Exception as e:  # keep the worker alive whatever the input
        status, payload = 500, {"detail": f"Internal error: {type(e).__name__}"}
    return json.dumps({"status": status, "body": payload})
