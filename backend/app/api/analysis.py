from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from app.compiler.pipeline import analyze_source
from app.core.config import get_settings
from app.database.db import get_db
from app.models.models import SecurityScan
from app.schemas.schemas import CodeRequest
from app.security.scanner import scan_code
from app.services.activity import log_activity

router = APIRouter(tags=["analysis"])


def _need_full(rep):
    if not rep["full_pipeline"]:
        raise HTTPException(501, rep["notes"][0] if rep["notes"] else "Not implemented for this language")


def _blocked(rep, stage):
    st = {s["id"]: s for s in rep["stages"]}
    if stage in st and st[stage]["status"] == "ok":
        return
    errs = ([("Lexical", e) for e in rep["lex_errors"]] + [("Syntax", e) for e in rep["syntax_errors"]]
            + [("Semantic", d) for d in rep["diagnostics"] if d["severity"] == "error"])
    if errs:
        kind, e = errs[0]
        more = f" (+{len(errs) - 1} more)" if len(errs) > 1 else ""
        raise HTTPException(422, f"Cannot run '{stage}': {kind.lower()} error at line {e['line']}: {e['message']}{more}")
    raise HTTPException(422, f"Cannot run '{stage}': an earlier stage did not complete")


@router.post("/analysis/lex")
def lex(body: CodeRequest):
    rep = analyze_source(body.code, body.language, optimize=False)
    return {"language": body.language, "tokens": rep["tokens"], "errors": rep["lex_errors"], "token_counts": rep["token_counts"]}


@router.post("/analysis/syntax")
def syntax(body: CodeRequest):
    rep = analyze_source(body.code, body.language, optimize=False)
    _need_full(rep)
    return {"language": body.language, "ok": not rep["lex_errors"] and not rep["syntax_errors"], "lex_errors": rep["lex_errors"],
            "syntax_errors": rep["syntax_errors"], "ast_nodes": rep["stages"][1]["summary"] if len(rep["stages"]) > 1 else ""}


@router.post("/analysis/ast")
def ast_(body: CodeRequest):
    rep = analyze_source(body.code, body.language, optimize=False)
    _need_full(rep)
    if rep["ast"] is None:
        raise HTTPException(422, "No AST: the source has lexical or syntax errors")
    return {"language": body.language, "ast": rep["ast"]}


@router.post("/analysis/semantic")
def semantic(body: CodeRequest):
    rep = analyze_source(body.code, body.language, optimize=False)
    _need_full(rep)
    if rep["ast"] is None:
        raise HTTPException(422, "Cannot run semantic analysis: the source has lexical or syntax errors")
    return {"language": body.language, "diagnostics": rep["diagnostics"], "symbols": rep["symbols"],
            "ok": not any(d["severity"] == "error" for d in rep["diagnostics"])}


@router.post("/analysis/symbols")
def symbols(body: CodeRequest):
    rep = analyze_source(body.code, body.language, optimize=False)
    _need_full(rep)
    _blocked(rep, "syntax")
    return {"language": body.language, "symbols": rep["symbols"]}


@router.post("/analysis/ir")
def ir(body: CodeRequest):
    rep = analyze_source(body.code, body.language, optimize=False)
    _need_full(rep)
    _blocked(rep, "ir")
    return {"language": body.language, "ir": rep["ir"]}


@router.post("/analysis/optimize")
def optimize(body: CodeRequest):
    """Preview only: returns the optimised source/IR. Nothing is modified; the client applies it after user confirmation."""
    rep = analyze_source(body.code, body.language, optimize=True)
    _need_full(rep)
    _blocked(rep, "optimize")
    return {"language": body.language, **rep["optimization"]}


@router.post("/analysis/pipeline")
def pipeline(body: CodeRequest):
    return analyze_source(body.code, body.language, optimize=True)


# ------------------------------------------------------------------ security
@router.post("/security/scan")
def security_scan(body: CodeRequest, db: Session = Depends(get_db)):
    res = scan_code(body.code, body.language)
    if get_settings().public_demo:  # shared public server: do not store visitors' code
        return {"id": None, **res}
    row = SecurityScan(project_id=body.project_id, language=body.language, file_name=body.file_name, total=res["total"], counts=res["counts"], findings=res["findings"])
    db.add(row)
    db.commit()
    log_activity(db, "security", f"Security scan of {body.file_name or body.language}: {res['total']} finding(s)")
    return {"id": row.id, **res}


def _scan_summary(s):
    return {"id": s.id, "language": s.language, "file_name": s.file_name, "total": s.total, "counts": s.counts, "project_id": s.project_id, "created_at": s.created_at.isoformat()}


@router.get("/security/scans")
def scans(limit: int = 50, db: Session = Depends(get_db)):
    rows = db.query(SecurityScan).order_by(SecurityScan.id.desc()).limit(max(1, min(limit, 200))).all()
    return {"total": db.query(SecurityScan).count(), "items": [_scan_summary(r) for r in rows]}


@router.get("/security/scans/{sid}")
def scan_detail(sid: int, db: Session = Depends(get_db)):
    s = db.get(SecurityScan, sid)
    if not s:
        raise HTTPException(404, "Scan not found")
    return {**_scan_summary(s), "findings": s.findings}


@router.delete("/security/scans")
def clear_scans(db: Session = Depends(get_db)):
    n = db.query(SecurityScan).delete()
    db.commit()
    return {"deleted": n}
