from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.database.db import get_db
from app.models.models import Execution
from app.schemas.schemas import ExecuteRequest
from app.services import executor
from app.services.activity import log_activity

router = APIRouter(tags=["execution"])


def _run(body: ExecuteRequest, mode: str, db: Session):
    files = [f.model_dump() for f in body.files]
    try:
        res = executor.execute(body.language, files, body.entry, body.stdin, mode)
    except executor.ExecutionError as e:
        raise HTTPException(e.status_code, e.message)
    code = "\n".join((f"// ===== {f['name']} =====\n" if len(files) > 1 else "") + f["content"] for f in files)[:100_000]
    row = Execution(project_id=body.project_id, language=body.language, entry=res["entry"], mode=mode, status=res["status"],
                    exit_code=res["exit_code"], duration_ms=res["duration_ms"], stdout=res["stdout"][:50_000], stderr=res["stderr"][:50_000], code=code)
    db.add(row)
    db.commit()
    log_activity(db, "execution", f"{'Ran' if mode == 'run' else 'Compiled'} {res['entry']} ({body.language}): {res['status']}")
    return {"id": row.id, **res}


@router.post("/execute")
def execute(body: ExecuteRequest, db: Session = Depends(get_db)):
    """Compile (where applicable) and run in an isolated worker process."""
    return _run(body, "run", db)


@router.post("/compile")
def compile_only(body: ExecuteRequest, db: Session = Depends(get_db)):
    """Compile / syntax-check without running the program."""
    return _run(body, "compile", db)


def _summary(e: Execution):
    return {"id": e.id, "language": e.language, "entry": e.entry, "mode": e.mode, "status": e.status, "exit_code": e.exit_code,
            "duration_ms": e.duration_ms, "project_id": e.project_id, "created_at": e.created_at.isoformat()}


@router.get("/executions")
def list_executions(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), language: str | None = None,
                    status: str | None = None, db: Session = Depends(get_db)):
    q = db.query(Execution)
    if language:
        q = q.filter(Execution.language == language)
    if status:
        q = q.filter(Execution.status == status)
    total = q.count()
    rows = q.order_by(Execution.id.desc()).offset(offset).limit(limit).all()
    return {"total": total, "items": [_summary(r) for r in rows]}


@router.get("/executions/{eid}")
def get_execution(eid: int, db: Session = Depends(get_db)):
    e = db.get(Execution, eid)
    if not e:
        raise HTTPException(404, "Execution not found")
    return {**_summary(e), "stdout": e.stdout, "stderr": e.stderr, "code": e.code}


@router.delete("/executions")
def clear_executions(db: Session = Depends(get_db)):
    n = db.query(Execution).delete()
    db.commit()
    return {"deleted": n}
