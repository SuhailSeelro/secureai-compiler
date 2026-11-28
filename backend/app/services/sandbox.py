"""Process sandboxing. Chooses the strongest mechanism available and reports it honestly.

Levels (strongest first):
  bubblewrap        Linux: namespaces (pid/net/ipc/uts/user), read-only system dirs, private writable /work and /tmp,
                    no network, no access to the home directory or application data. + prlimit resource limits.
  namespaces        Linux: network namespace (no network) + resource limits. File system NOT restricted.
  job-object        Windows: Job Object (memory cap, process-count cap, kill-on-close). File system / network NOT restricted.
  resource-limits   Fallback: rlimits / timeout only. NOT a security sandbox.
`trusted_local_only` is True for every level except bubblewrap. A timeout alone is never described as a sandbox.
"""
import os
import shutil
import subprocess
import sys
from functools import lru_cache
from app.core.config import get_settings

SYS_DIRS = ["/usr", "/bin", "/sbin", "/lib", "/lib32", "/lib64", "/etc"]
SAFE_PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"


def _bwrap_base(workdir: str, extra_ro: list[str]) -> list[str]:
    cmd = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv"]
    for d in SYS_DIRS:
        if os.path.islink(d):
            cmd += ["--symlink", os.readlink(d), d]
        elif os.path.isdir(d):
            cmd += ["--ro-bind", d, d]
    for d in dict.fromkeys(extra_ro):
        if os.path.exists(d) and not any(d == s or d.startswith(s + "/") for s in SYS_DIRS):
            cmd += ["--ro-bind", d, d]
    cmd += ["--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--bind", workdir, "/work", "--chdir", "/work"]
    cmd += ["--setenv", "PATH", SAFE_PATH, "--setenv", "HOME", "/work", "--setenv", "TMPDIR", "/tmp",
            "--setenv", "LANG", "C.UTF-8", "--setenv", "PYTHONIOENCODING", "utf-8", "--setenv", "PYTHONDONTWRITEBYTECODE", "1"]
    return cmd


def tool_prefixes(*paths) -> list[str]:
    """Install roots of tools living outside the system dirs (e.g. pyenv, /opt/jdk) so they can be bound read-only."""
    out = []
    for p in paths:
        if p:
            real = os.path.realpath(p)
            out.append(os.path.dirname(os.path.dirname(real)))
    return out


@lru_cache(maxsize=1)
def detect_sandbox() -> dict:
    s = get_settings()
    info = {"level": "resource-limits", "mechanism": "timeout and resource limits only", "trusted_local_only": True,
            "network_isolated": False, "filesystem_restricted": False, "memory_limit": False, "process_cleanup": True, "notes": []}
    if sys.platform == "win32":
        info.update(level="job-object", mechanism="Windows Job Object (memory cap, process-count cap, kill-on-close)", memory_limit=True)
        info["notes"].append("File-system and network access are NOT restricted on Windows: run only code you trust. "
                             "For stronger isolation run the backend inside WSL2/Docker (bubblewrap level).")
        return info
    has_prlimit = shutil.which("prlimit") is not None
    info["memory_limit"] = True
    if s.sandbox_mode == "off":
        info["notes"].append("OS sandbox helpers disabled via SECUREAI_SANDBOX_MODE=off")
        return info
    if shutil.which("bwrap"):
        from app.services.toolchain import base_python
        py = base_python()
        test = _bwrap_base("/tmp", tool_prefixes(py)) + ["--", py, "-c", "print(1)"]
        try:
            r = subprocess.run(test, capture_output=True, timeout=10)
            if r.returncode == 0 and r.stdout.strip() == b"1":
                info.update(level="bubblewrap", mechanism="bubblewrap namespaces + read-only system + private /work + prlimit", trusted_local_only=False,
                            network_isolated=True, filesystem_restricted=True)
                return info
            info["notes"].append("bubblewrap is installed but failed its self-test (" + r.stderr.decode(errors="replace").strip()[:120] + ")")
        except Exception as e:  # pragma: no cover
            info["notes"].append(f"bubblewrap self-test error: {e}")
    if shutil.which("unshare"):
        try:
            r = subprocess.run(["unshare", "-r", "-n", "true"], capture_output=True, timeout=5)
            if r.returncode == 0:
                info.update(level="namespaces", mechanism="unshare network namespace + resource limits", network_isolated=True)
                info["notes"].append("File-system access is NOT restricted at this level. Install bubblewrap (apt install bubblewrap) for full isolation.")
                return info
        except Exception:
            pass
    info["notes"].append("No OS-level sandbox available: execution is limited to trusted local code. Install bubblewrap for isolation.")
    if not has_prlimit:
        info["memory_limit"] = False
        info["notes"].append("prlimit not found; falling back to in-process rlimits.")
    return info


def wrap_command(cmd: list[str], workdir: str, *, memory_mb: int | None, cpu_seconds: int, extra_ro: list[str]) -> tuple[list[str], str, bool]:
    """Return (command, cwd, uses_workdir_alias). Linux only. Paths in `cmd` that start with workdir must already be relative."""
    info = detect_sandbox()
    limits = []
    if shutil.which("prlimit"):
        limits = ["prlimit", f"--cpu={cpu_seconds}", "--fsize=50000000", "--core=0", "--nofile=512"]
        if memory_mb:
            limits.append(f"--as={memory_mb * 1024 * 1024}")
        limits.append("--")
    if info["level"] == "bubblewrap":
        return _bwrap_base(workdir, extra_ro) + ["--"] + limits + cmd, workdir, True
    if info["level"] == "namespaces":
        return ["unshare", "-r", "-n", "--"] + limits + cmd, workdir, False
    return limits + cmd, workdir, False
