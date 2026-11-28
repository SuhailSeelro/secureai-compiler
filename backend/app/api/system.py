import os
import sys
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, text
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.database.db import get_db
from app.models.models import Project, Execution, SecurityScan, Activity
from app.schemas.schemas import SettingsUpdate
from app.services import toolchain, sandbox, ai
from app.services.activity import get_setting, put_setting, log_activity
from app.services.templates import get_templates

router = APIRouter()


def _tools(tools):
    """Never reveal server file-system paths in the public demo."""
    if not get_settings().public_demo:
        return tools
    return [{**t, "path": None} for t in tools]


PERSISTED = ["ollama_endpoint", "ollama_model", "exec_timeout_seconds", "compile_timeout_seconds", "exec_memory_mb",
             "python_path", "gxx_path", "javac_path", "java_path"]
INT_KEYS = {"exec_timeout_seconds", "compile_timeout_seconds", "exec_memory_mb"}


def apply_saved_settings(db: Session):
    s = get_settings()
    for k in PERSISTED:
        v = get_setting(db, "cfg." + k, None)
        if v is not None:
            setattr(s, k, int(v) if k in INT_KEYS else v)


@router.get("/health", tags=["system"])
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False
    s = get_settings()
    return {"status": "ok" if db_ok else "degraded", "app": s.app_name, "version": s.version, "database": db_ok, "demo": s.public_demo,
            "python": sys.version.split()[0], "time": datetime.now(timezone.utc).isoformat()}


@router.get("/compiler/status", tags=["system"])
def compiler_status(refresh: bool = False):
    s = get_settings()
    data = toolchain.detect(force=refresh)
    return {**data, "tools": _tools(data["tools"]), "sandbox": sandbox.detect_sandbox(),
            "limits": {"timeout_seconds": s.exec_timeout_seconds, "compile_timeout_seconds": s.compile_timeout_seconds,
                       "memory_mb": s.exec_memory_mb, "max_output_bytes": s.max_output_bytes, "max_code_bytes": s.max_code_bytes}}


@router.get("/templates", tags=["system"])
def templates():
    return get_templates()


@router.get("/dashboard", tags=["system"])
def dashboard(db: Session = Depends(get_db)):
    q = db.query
    total_exec = q(func.count(Execution.id)).filter(Execution.mode == "run").scalar() or 0
    ok_exec = q(func.count(Execution.id)).filter(Execution.mode == "run", Execution.status == "success").scalar() or 0
    avg_ms = q(func.avg(Execution.duration_ms)).filter(Execution.mode == "run", Execution.status == "success").scalar()
    scans = q(SecurityScan).all()
    by_sev = {"critical": 0, "high": 0, "medium": 0, "low": 0, "info": 0}
    for sc in scans:
        for k, v in (sc.counts or {}).items():
            by_sev[k] = by_sev.get(k, 0) + v
    tc = toolchain.detect()
    recent = q(Project).order_by(Project.updated_at.desc()).limit(6).all()
    activity = q(Activity).order_by(Activity.id.desc()).limit(12).all()
    s = get_settings()
    return {
        "stats": {"projects": q(func.count(Project.id)).scalar() or 0, "executions": total_exec, "successful_executions": ok_exec,
                  "average_run_ms": round(avg_ms, 1) if avg_ms is not None else None, "security_scans": len(scans),
                  "security_findings": sum(by_sev.values()), "findings_by_severity": by_sev},
        "languages": tc["languages"], "toolchain": _tools(tc["tools"]), "sandbox": sandbox.detect_sandbox(),
        "recent_projects": [{"id": p.id, "name": p.name, "language": p.language, "updated_at": p.updated_at.isoformat(), "file_count": len(p.files)} for p in recent],
        "recent_activity": [{"id": a.id, "kind": a.kind, "message": a.message, "created_at": a.created_at.isoformat()} for a in activity],
        "ai": {"endpoint": s.ollama_endpoint, "model": s.ollama_model},
    }


@router.get("/settings", tags=["settings"])
def read_settings():
    s = get_settings()
    return {k: getattr(s, k) for k in PERSISTED} | {"max_output_bytes": s.max_output_bytes, "max_code_bytes": s.max_code_bytes,
                                                      "sandbox": sandbox.detect_sandbox()["level"]}


@router.put("/settings", tags=["settings"])
def update_settings(body: SettingsUpdate, db: Session = Depends(get_db)):
    s = get_settings()
    changes = body.model_dump(exclude_none=True)
    if "ollama_endpoint" in changes and not changes["ollama_endpoint"].startswith(("http://", "https://")):
        raise HTTPException(422, "Ollama endpoint must start with http:// or https://")
    for k in ("python_path", "gxx_path", "javac_path", "java_path"):
        if changes.get(k) and not os.path.isfile(changes[k]):
            raise HTTPException(422, f"{k}: file not found: {changes[k]}")
    for k, v in changes.items():
        setattr(s, k, v)
        put_setting(db, "cfg." + k, str(v))
    if any(k.endswith("_path") for k in changes):
        toolchain.detect(force=True)
    log_activity(db, "settings", "Updated settings: " + ", ".join(sorted(changes)))
    return read_settings()


@router.get("/ai/status", tags=["ai"])
def ai_status(endpoint: str | None = None):
    if endpoint and not endpoint.startswith(("http://", "https://")):
        raise HTTPException(422, "endpoint must start with http:// or https://")
    return ai.status(endpoint)
