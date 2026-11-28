"""Public-demo mode: the hosted version must not execute code, store anything, or touch the server's settings."""
import pytest
from app.core.config import get_settings
from conftest import files  # noqa: F401


@pytest.fixture()
def demo(client):
    s = get_settings()
    s.public_demo = True
    yield client
    s.public_demo = False


def test_health_reports_demo_flag(demo, client):
    assert client.get("/api/health").json()["demo"] is True


@pytest.mark.parametrize("method,path,body", [
    ("post", "/api/execute", {"language": "python", "code": "print(1)"}),
    ("post", "/api/compile", {"language": "python", "code": "print(1)"}),
    ("post", "/api/projects", {"name": "x", "language": "python"}),
    ("put", "/api/projects/1", {"name": "y"}),
    ("delete", "/api/projects/1", None),
    ("delete", "/api/executions", None),
    ("delete", "/api/security/scans", None),
    ("put", "/api/settings", {"exec_timeout_seconds": 5}),
    ("post", "/api/ai/assist", {"action": "explain_code", "code": "x"}),
    ("get", "/api/ai/status", None),
    ("get", "/api/ai/status?endpoint=http://169.254.169.254", None),
])
def test_dangerous_endpoints_are_blocked(demo, client, method, path, body):
    r = getattr(client, method)(path, **({"json": body} if body is not None else {}))
    assert r.status_code == 403 and "public demo" in r.json()["detail"]


def test_code_is_not_executed_in_demo(demo, client):
    r = client.post("/api/execute", json={"language": "python", "code": "open('/tmp/demo_should_not_exist','w').write('x')"})
    assert r.status_code == 403
    import os
    assert not os.path.exists("/tmp/demo_should_not_exist")


def test_analysis_security_and_reports_still_work(demo, client):
    code = "int a = 2 * 3;\nprint(a);"
    assert client.post("/api/analysis/pipeline", json={"language": "minic", "code": code}).status_code == 200
    assert client.post("/api/analysis/optimize", json={"language": "minic", "code": code}).json()["optimized_source"].strip() == "print(6);"
    assert client.post("/api/analysis/lex", json={"language": "python", "code": "x = 1"}).status_code == 200
    r = client.post("/api/reports/pdf", json={"language": "minic", "code": code})
    assert r.status_code == 200 and r.content.startswith(b"%PDF-")


def test_scans_are_not_stored_in_demo(demo, client):
    before = client.get("/api/security/scans").json()["total"]
    r = client.post("/api/security/scan", json={"language": "python", "code": "import os\nos.system(input())"})
    assert r.status_code == 200 and r.json()["total"] == 1 and r.json()["id"] is None
    assert client.get("/api/security/scans").json()["total"] == before


def test_read_endpoints_work_and_hide_server_paths(demo, client):
    assert client.get("/api/projects").status_code == 200 and client.get("/api/executions").status_code == 200
    st = client.get("/api/compiler/status").json()
    assert all(t["path"] is None for t in st["tools"])
    assert all(t["path"] is None for t in client.get("/api/dashboard").json()["toolchain"])


def test_normal_mode_is_unaffected(client):
    assert get_settings().public_demo is False
    assert client.post("/api/execute", json={"language": "python", "code": "print(1)"}).status_code == 200
    assert client.get("/api/health").json()["demo"] is False


@pytest.mark.parametrize("path", ["/api/security/scan/", "/api/Execute", "/api/execute/", "/api/analysis", "/api/security/scans"])
def test_path_variations_do_not_bypass_the_guard(demo, client, path):
    r = client.post(path, json={"language": "python", "code": "print(1)"})
    assert r.status_code in (403, 404, 405) and r.status_code != 200


def test_double_slash_does_not_reach_execution(demo, client):
    r = client.post("//api/execute", json={"language": "python", "code": "print(1)"})
    assert r.status_code in (403, 404, 405) and "stdout" not in r.text
