import io
import re
import zipfile
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from app.database.db import get_db
from app.models.models import Project, ProjectFile, ProjectVersion
from app.schemas.schemas import ProjectCreate, ProjectUpdate, ProjectOut, ProjectSummary, DEFAULT_NAMES
from app.services import executor
from app.services.activity import log_activity
from app.services.templates import TEMPLATES

router = APIRouter(prefix="/projects", tags=["projects"])
MAX_VERSIONS = 50


def _summary(p: Project):
    return ProjectSummary(id=p.id, name=p.name, language=p.language, created_at=p.created_at, updated_at=p.updated_at, file_count=len(p.files))


def _out(p: Project):
    return ProjectOut(id=p.id, name=p.name, language=p.language, created_at=p.created_at, updated_at=p.updated_at, file_count=len(p.files),
                      files=[{"name": f.name, "content": f.content} for f in p.files])


def _get(db, pid) -> Project:
    p = db.get(Project, pid)
    if not p:
        raise HTTPException(404, "Project not found")
    return p


def _check_files(language, files):
    try:
        executor.validate_files(language, files, None)
    except executor.ExecutionError as e:
        raise HTTPException(422, e.message)


def _snapshot(db, p, label):
    db.add(ProjectVersion(project_id=p.id, label=label or "Saved", snapshot=[{"name": f.name, "content": f.content} for f in p.files]))
    db.flush()
    old = db.query(ProjectVersion).filter_by(project_id=p.id).order_by(ProjectVersion.id.desc()).offset(MAX_VERSIONS).all()
    for v in old:
        db.delete(v)


@router.get("", response_model=list[ProjectSummary])
def list_projects(db: Session = Depends(get_db)):
    return [_summary(p) for p in db.query(Project).order_by(Project.updated_at.desc()).all()]


@router.post("", response_model=ProjectOut, status_code=201)
def create_project(body: ProjectCreate, db: Session = Depends(get_db)):
    files = [f.model_dump() for f in body.files] if body.files else [{"name": TEMPLATES[body.language][0], "content": TEMPLATES[body.language][1]}]
    _check_files(body.language, files)
    p = Project(name=body.name, language=body.language, files=[ProjectFile(**f) for f in files])
    db.add(p)
    db.flush()
    _snapshot(db, p, "Created")
    db.commit()
    log_activity(db, "project", f"Created project '{p.name}' ({p.language})")
    return _out(p)


@router.get("/{pid}", response_model=ProjectOut)
def get_project(pid: int, db: Session = Depends(get_db)):
    return _out(_get(db, pid))


@router.put("/{pid}", response_model=ProjectOut)
def update_project(pid: int, body: ProjectUpdate, db: Session = Depends(get_db)):
    p = _get(db, pid)
    renamed = body.name and body.name.strip() != p.name
    if body.name:
        p.name = body.name.strip()
    if body.language and body.language != p.language and not body.files:
        raise HTTPException(422, "Changing the language requires supplying matching files")
    if body.files is not None:
        lang = body.language or p.language
        files = [f.model_dump() for f in body.files]
        _check_files(lang, files)
        current = {f.name: f.content for f in p.files}
        if current != {f["name"]: f["content"] for f in files} or lang != p.language:
            p.language = lang
            p.files.clear()
            db.flush()
            p.files.extend(ProjectFile(**f) for f in files)
            db.flush()
            _snapshot(db, p, body.label)
    p.updated_at = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
    db.commit()
    log_activity(db, "project", f"{'Renamed' if renamed and body.files is None else 'Saved'} project '{p.name}'")
    return _out(p)


@router.delete("/{pid}", status_code=204)
def delete_project(pid: int, db: Session = Depends(get_db)):
    p = _get(db, pid)
    name = p.name
    db.delete(p)
    db.commit()
    log_activity(db, "project", f"Deleted project '{name}'")


@router.get("/{pid}/history")
def history(pid: int, db: Session = Depends(get_db)):
    p = _get(db, pid)
    return [{"id": v.id, "label": v.label, "created_at": v.created_at.isoformat(), "files": [f["name"] for f in v.snapshot],
             "size": sum(len(f["content"]) for f in v.snapshot)} for v in p.versions]


@router.get("/{pid}/history/{vid}")
def version_detail(pid: int, vid: int, db: Session = Depends(get_db)):
    v = db.get(ProjectVersion, vid)
    if not v or v.project_id != pid:
        raise HTTPException(404, "Version not found")
    return {"id": v.id, "label": v.label, "created_at": v.created_at.isoformat(), "files": v.snapshot}


@router.post("/{pid}/restore/{vid}", response_model=ProjectOut)
def restore(pid: int, vid: int, db: Session = Depends(get_db)):
    p = _get(db, pid)
    v = db.get(ProjectVersion, vid)
    if not v or v.project_id != pid:
        raise HTTPException(404, "Version not found")
    p.files.clear()
    db.flush()
    p.files.extend(ProjectFile(**f) for f in v.snapshot)
    db.flush()
    _snapshot(db, p, f"Restored version {vid}")
    db.commit()
    log_activity(db, "project", f"Restored '{p.name}' to version {vid}")
    return _out(p)


@router.get("/{pid}/export")
def export(pid: int, db: Session = Depends(get_db)):
    p = _get(db, pid)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in p.files:
            z.writestr(f.name, f.content)
    buf.seek(0)
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", p.name) or "project"
    return StreamingResponse(buf, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{safe}.zip"'})
