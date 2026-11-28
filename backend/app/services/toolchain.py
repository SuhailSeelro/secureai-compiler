"""Detects the interpreters/compilers available on this machine."""
import os
import re
import shutil
import subprocess
import sys
import time
from app.core.config import get_settings

_CACHE: dict = {"at": 0, "data": None}

WIN_GXX = [r"C:\msys64\ucrt64\bin\g++.exe", r"C:\msys64\mingw64\bin\g++.exe", r"C:\MinGW\bin\g++.exe",
           r"C:\mingw64\bin\g++.exe", r"C:\Program Files\LLVM\bin\clang++.exe"]


def base_python() -> str:
    """Interpreter used to run *user* programs: the base interpreter, not the backend's venv (keeps backend packages out of reach)."""
    s = get_settings()
    return s.python_path or getattr(sys, "_base_executable", None) or sys.executable


def _first(*cands):
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return None


def find_gxx() -> str | None:
    s = get_settings()
    return _first(s.gxx_path) or shutil.which("g++") or shutil.which("clang++") or _first(*WIN_GXX)


def find_java_tool(name: str, override: str) -> str | None:
    if override and os.path.isfile(override):
        return override
    jh = os.environ.get("JAVA_HOME")
    if jh:
        exe = os.path.join(jh, "bin", name + (".exe" if os.name == "nt" else ""))
        if os.path.isfile(exe):
            return exe
    return shutil.which(name)


def find_javac():
    return find_java_tool("javac", get_settings().javac_path)


def find_java():
    return find_java_tool("java", get_settings().java_path)


def _version(cmd: list[str]) -> str:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=8, env={"PATH": os.environ.get("PATH", ""), "SYSTEMROOT": os.environ.get("SYSTEMROOT", "")})
        text = (p.stdout + "\n" + p.stderr).strip()
        lines = [l for l in text.splitlines() if l.strip() and not l.startswith("Picked up")]
        return lines[0].strip() if lines else ""
    except Exception:
        return ""


def detect(force: bool = False) -> dict:
    if not force and _CACHE["data"] and time.time() - _CACHE["at"] < 30:
        return _CACHE["data"]
    py, gxx, javac, java = base_python(), find_gxx(), find_javac(), find_java()
    tools = [
        {"id": "python", "name": "Python interpreter", "language": "python", "path": py, "required_for": "Python execution",
         "version": _version([py, "--version"]) if py else ""},
        {"id": "gxx", "name": "C++ compiler (g++/clang++)", "language": "cpp", "path": gxx, "required_for": "C++ compile & run",
         "version": _version([gxx, "--version"]) if gxx else ""},
        {"id": "javac", "name": "Java compiler (javac)", "language": "java", "path": javac, "required_for": "Java compile",
         "version": _version([javac, "-version"]) if javac else ""},
        {"id": "java", "name": "Java runtime (java)", "language": "java", "path": java, "required_for": "Java run",
         "version": _version([java, "-version"]) if java else ""},
    ]
    for t in tools:
        t["available"] = bool(t["path"]) and bool(t["version"] or t["id"] == "python")
    avail = {t["id"]: t["available"] for t in tools}
    languages = [
        {"id": "python", "name": "Python", "extension": ".py", "executable": avail["python"], "pipeline": "lexical analysis"},
        {"id": "cpp", "name": "C++", "extension": ".cpp", "executable": avail["gxx"], "pipeline": "lexical analysis"},
        {"id": "java", "name": "Java", "extension": ".java", "executable": avail["javac"] and avail["java"], "pipeline": "lexical analysis"},
        {"id": "minic", "name": "MiniC (educational)", "extension": ".mc", "executable": avail["python"], "pipeline": "full compiler pipeline"},
    ]
    data = {"tools": tools, "languages": languages}
    _CACHE.update(at=time.time(), data=data)
    return data


def language_ready(lang: str) -> bool:
    return any(l["id"] == lang and l["executable"] for l in detect()["languages"])


def parse_version_number(text: str):
    m = re.search(r"(\d+)\.(\d+)", text or "")
    return (int(m.group(1)), int(m.group(2))) if m else None
