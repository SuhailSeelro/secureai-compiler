"""Persistence: data must survive an application restart."""
from fastapi.testclient import TestClient
from app.database.db import engine, SessionLocal
from app.main import app
from app.models.models import Project, Execution


def test_data_survives_restart():
    with TestClient(app) as c1:
        pid = c1.post("/api/projects", json={"name": "Persistent", "language": "python",
                                             "files": [{"name": "main.py", "content": "print('kept')"}]}).json()["id"]
        c1.put("/api/settings", json={"exec_memory_mb": 321})
        c1.post("/api/execute", json={"language": "python", "code": "print('kept')", "project_id": pid})
    engine.dispose()  # drop every pooled connection: a cold start
    with TestClient(app) as c2:  # lifespan runs init_db again and re-applies saved settings
        p = c2.get(f"/api/projects/{pid}").json()
        assert p["name"] == "Persistent" and p["files"][0]["content"] == "print('kept')"
        assert c2.get("/api/settings").json()["exec_memory_mb"] == 321
        assert any(e["project_id"] == pid for e in c2.get("/api/executions").json()["items"])
        c2.put("/api/settings", json={"exec_memory_mb": 256})
        c2.delete(f"/api/projects/{pid}")


def test_cascade_delete_removes_files_and_versions():
    from app.models.models import ProjectFile, ProjectVersion
    with TestClient(app) as c:
        pid = c.post("/api/projects", json={"name": "Cascade", "language": "minic"}).json()["id"]
        c.put(f"/api/projects/{pid}", json={"files": [{"name": "main.mc", "content": "print(1);"}]})
        c.delete(f"/api/projects/{pid}")
    with SessionLocal() as db:
        assert db.query(ProjectFile).filter_by(project_id=pid).count() == 0
        assert db.query(ProjectVersion).filter_by(project_id=pid).count() == 0
        assert db.get(Project, pid) is None


def test_version_history_is_capped():
    with TestClient(app) as c:
        pid = c.post("/api/projects", json={"name": "Cap", "language": "python", "files": [{"name": "main.py", "content": "0"}]}).json()["id"]
        for i in range(1, 56):
            c.put(f"/api/projects/{pid}", json={"files": [{"name": "main.py", "content": str(i)}]})
        hist = c.get(f"/api/projects/{pid}/history").json()
        assert len(hist) == 50 and hist[0]["size"] == 2
        c.delete(f"/api/projects/{pid}")
