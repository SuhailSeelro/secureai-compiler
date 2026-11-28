import io
import zipfile
import pytest
from conftest import needs


def test_health_and_compiler_status(client):
    h = client.get("/api/health").json()
    assert h["status"] == "ok" and h["database"] is True and h["version"]
    s = client.get("/api/compiler/status").json()
    assert {t["id"] for t in s["tools"]} == {"python", "gxx", "javac", "java"}
    assert {l["id"] for l in s["languages"]} == {"python", "cpp", "java", "minic"}
    assert s["sandbox"]["level"] and "trusted_local_only" in s["sandbox"] and s["limits"]["timeout_seconds"] == 3


def test_templates_cover_all_languages(client):
    t = client.get("/api/templates").json()
    assert set(t) == {"python", "cpp", "java", "minic"} and all(v["content"] for v in t.values())


def test_execute_python_and_history(client):
    r = client.post("/api/execute", json={"language": "python", "code": "print('api works')"})
    assert r.status_code == 200 and r.json()["stdout"] == "api works\n" and r.json()["id"]
    eid = r.json()["id"]
    detail = client.get(f"/api/executions/{eid}").json()
    assert detail["code"] == "print('api works')" and detail["status"] == "success"
    lst = client.get("/api/executions", params={"language": "python"}).json()
    assert lst["total"] >= 1 and lst["items"][0]["id"] == eid


def test_execute_compile_error_returns_200_with_status(client):
    r = client.post("/api/execute", json={"language": "python", "code": "def f(:"})
    assert r.status_code == 200 and r.json()["status"] == "compile_error" and r.json()["diagnostics"]


@needs("cpp")
def test_compile_endpoint_does_not_run(client):
    r = client.post("/api/compile", json={"language": "cpp", "code": '#include <iostream>\nint main(){ std::cout << "hi"; }'}).json()
    assert r["status"] == "success" and r["stdout"] == "" and r["run"] is None


def test_execute_validation_errors(client):
    assert client.post("/api/execute", json={"language": "ruby", "code": "x"}).status_code == 422
    assert client.post("/api/execute", json={"language": "python"}).status_code == 422
    r = client.post("/api/execute", json={"language": "python", "files": [{"name": "../x.py", "content": "1"}]})
    assert r.status_code == 400 and "Invalid file name" in r.json()["detail"]
    assert client.post("/api/execute", json={"language": "python", "code": "x" * 300_000}).status_code == 422
    assert client.post("/api/execute", data="not json", headers={"content-type": "application/json"}).status_code == 422


def test_unknown_routes_and_methods(client):
    assert client.get("/api/does-not-exist").status_code == 404
    assert client.delete("/api/health").status_code in (404, 405)
    assert client.get("/api/executions/999999").status_code == 404


MINIC = "int a = 2 * 3;\nint unused = 5;\nbool d = false;\nif (d) { print(\"never\"); }\nprint(a);\n"


def test_analysis_stage_endpoints(client):
    body = {"language": "minic", "code": MINIC}
    lex = client.post("/api/analysis/lex", json=body).json()
    assert lex["tokens"][0]["value"] == "int" and not lex["errors"] and lex["token_counts"]["KEYWORD"] >= 4
    assert client.post("/api/analysis/syntax", json=body).json()["ok"] is True
    ast = client.post("/api/analysis/ast", json=body).json()["ast"]
    assert ast["kind"] == "Program" and ast["children"]
    sem = client.post("/api/analysis/semantic", json=body).json()
    assert sem["ok"] and any("never read" in d["message"] for d in sem["diagnostics"])
    syms = client.post("/api/analysis/symbols", json=body).json()["symbols"]
    assert {s["name"] for s in syms} == {"a", "unused", "d"}
    ir = client.post("/api/analysis/ir", json=body).json()["ir"]
    assert ir["count"] == len(ir["lines"]) and ir["lines"][0] == "a = 2 * 3" and ir["lines"][-1] == "print a"
    opt = client.post("/api/analysis/optimize", json=body).json()
    assert opt["optimized_source"].strip() == "print(6);" and opt["source_changed"] and opt["techniques"]
    assert opt["ir_before"] and opt["ir_after"] and "note" in opt and "metrics" in opt


def test_full_pipeline_endpoint(client):
    r = client.post("/api/analysis/pipeline", json={"language": "minic", "code": MINIC}).json()
    assert [s["status"] for s in r["stages"]] == ["ok"] * 5
    r = client.post("/api/analysis/pipeline", json={"language": "minic", "code": "int x = ;"}).json()
    assert r["stages"][1]["status"] == "error" and r["syntax_errors"][0]["line"] == 1


def test_error_status_codes_for_blocked_stages(client):
    assert client.post("/api/analysis/ir", json={"language": "minic", "code": "print(zz);"}).status_code == 422
    assert client.post("/api/analysis/ast", json={"language": "minic", "code": "int ;"}).status_code == 422
    assert client.post("/api/analysis/ast", json={"language": "python", "code": "x = 1"}).status_code == 501
    assert client.post("/api/analysis/optimize", json={"language": "cpp", "code": "int x;"}).status_code == 501
    assert client.post("/api/analysis/lex", json={"language": "cpp", "code": "int x;"}).status_code == 200


def test_security_scan_and_history(client):
    r = client.post("/api/security/scan", json={"language": "python", "code": "import os\nos.system(input())", "file_name": "main.py"}).json()
    assert r["total"] == 1 and r["findings"][0]["severity"] == "critical" and r["id"]
    hist = client.get("/api/security/scans").json()
    assert hist["total"] >= 1 and hist["items"][0]["file_name"] == "main.py"
    detail = client.get(f"/api/security/scans/{r['id']}").json()
    assert detail["findings"][0]["rule_id"] == "PY-CMD"
    assert client.get("/api/security/scans/999999").status_code == 404


def test_project_crud_and_history(client):
    r = client.post("/api/projects", json={"name": "  Demo  ", "language": "python"})
    assert r.status_code == 201
    p = r.json()
    pid = p["id"]
    assert p["name"] == "Demo" and p["files"][0]["name"] == "main.py" and "fibonacci" in p["files"][0]["content"]
    assert any(x["id"] == pid for x in client.get("/api/projects").json())

    r = client.put(f"/api/projects/{pid}", json={"files": [{"name": "main.py", "content": "print('v2')"}], "label": "v2"})
    assert r.status_code == 200 and r.json()["files"][0]["content"] == "print('v2')"
    # saving identical content does not create a new version
    client.put(f"/api/projects/{pid}", json={"files": [{"name": "main.py", "content": "print('v2')"}]})
    hist = client.get(f"/api/projects/{pid}/history").json()
    assert [h["label"] for h in hist] == ["v2", "Created"]

    assert client.put(f"/api/projects/{pid}", json={"name": "Renamed"}).json()["name"] == "Renamed"
    old = hist[-1]["id"]
    restored = client.post(f"/api/projects/{pid}/restore/{old}").json()
    assert "fibonacci" in restored["files"][0]["content"]
    assert client.get(f"/api/projects/{pid}/history").json()[0]["label"].startswith("Restored")
    assert client.get(f"/api/projects/{pid}/history/{old}").json()["files"][0]["name"] == "main.py"

    z = client.get(f"/api/projects/{pid}/export")
    assert z.headers["content-type"] == "application/zip"
    assert zipfile.ZipFile(io.BytesIO(z.content)).namelist() == ["main.py"]

    assert client.delete(f"/api/projects/{pid}").status_code == 204
    assert client.get(f"/api/projects/{pid}").status_code == 404
    assert client.delete(f"/api/projects/{pid}").status_code == 404


def test_project_multi_file_and_validation(client):
    files = [{"name": "Main.java", "content": "public class Main { public static void main(String[] a){ System.out.println(Util.x()); } }"},
             {"name": "Util.java", "content": "class Util { static int x(){ return 7; } }"}]
    p = client.post("/api/projects", json={"name": "Multi", "language": "java", "files": files}).json()
    assert p["file_count"] == 2
    assert client.post("/api/projects", json={"name": "", "language": "python"}).status_code == 422
    assert client.post("/api/projects", json={"name": "x", "language": "python", "files": [{"name": "a.java", "content": ""}]}).status_code == 422
    assert client.put(f"/api/projects/{p['id']}", json={"language": "python"}).status_code == 422
    client.delete(f"/api/projects/{p['id']}")


def test_clear_execution_history(client):
    client.post("/api/execute", json={"language": "python", "code": "print(1)"})
    assert client.delete("/api/executions").json()["deleted"] >= 1
    assert client.get("/api/executions").json()["total"] == 0


def test_dashboard_reflects_real_data(client):
    before = client.get("/api/dashboard").json()["stats"]
    client.post("/api/execute", json={"language": "python", "code": "print(1)"})
    client.post("/api/security/scan", json={"language": "python", "code": "eval(input())"})
    p = client.post("/api/projects", json={"name": "Dash", "language": "minic"}).json()
    after = client.get("/api/dashboard").json()
    assert after["stats"]["executions"] == before["executions"] + 1
    assert after["stats"]["security_scans"] == before["security_scans"] + 1
    assert after["stats"]["security_findings"] >= before["security_findings"] + 1
    assert after["stats"]["projects"] == before["projects"] + 1
    assert after["recent_projects"][0]["name"] == "Dash" and after["recent_activity"]
    assert {l["id"] for l in after["languages"]} == {"python", "cpp", "java", "minic"} and after["toolchain"] and after["sandbox"]["level"]
    client.delete(f"/api/projects/{p['id']}")


def test_settings_roundtrip_and_validation(client):
    assert client.put("/api/settings", json={"ollama_endpoint": "ftp://x"}).status_code == 422
    assert client.put("/api/settings", json={"exec_timeout_seconds": 0}).status_code == 422
    assert client.put("/api/settings", json={"gxx_path": "/no/such/file"}).status_code == 422
    r = client.put("/api/settings", json={"exec_memory_mb": 300, "ollama_model": "demo:1b"}).json()
    assert r["exec_memory_mb"] == 300 and r["ollama_model"] == "demo:1b"
    assert client.get("/api/settings").json()["ollama_model"] == "demo:1b"
    client.put("/api/settings", json={"exec_memory_mb": 256, "ollama_model": ""})


def test_pdf_report(client):
    r = client.post("/api/reports/pdf", json={"language": "minic", "code": MINIC, "title": "My report", "file_name": "main.mc"})
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF-") and len(r.content) > 2000
    assert "My_report.pdf" in r.headers["content-disposition"]
    r = client.post("/api/reports/pdf", json={"language": "python", "code": "import os\nos.system(input())", "sections": ["security"]})
    assert r.status_code == 200 and r.content.startswith(b"%PDF-")
    assert client.post("/api/reports/pdf", json={"language": "python", "code": "x", "sections": ["bogus"]}).status_code == 422
