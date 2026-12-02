"""The browser demo's Python bridge must give the same answers as the real REST API."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "frontend" / "static-demo"))
import bridge  # noqa: E402

MINIC = "int a = 2 * 3;\nint unused = 5;\nbool d = false;\nif (d) { print(\"never\"); }\nprint(a);\n"
CASES = [
    ("/analysis/pipeline", {"language": "minic", "code": MINIC}),
    ("/analysis/pipeline", {"language": "minic", "code": "int x = ;"}),
    ("/analysis/pipeline", {"language": "cpp", "code": "int main() { return 0; }"}),
    ("/analysis/lex", {"language": "python", "code": "def f(x):\n    return x ** 2  # sq"}),
    ("/analysis/lex", {"language": "minic", "code": "int 9a = @;"}),
    ("/analysis/syntax", {"language": "minic", "code": MINIC}),
    ("/analysis/ast", {"language": "minic", "code": MINIC}),
    ("/analysis/ast", {"language": "minic", "code": "int ;"}),
    ("/analysis/semantic", {"language": "minic", "code": "int x = y;"}),
    ("/analysis/symbols", {"language": "minic", "code": MINIC}),
    ("/analysis/ir", {"language": "minic", "code": MINIC}),
    ("/analysis/ir", {"language": "minic", "code": "print(zz);"}),
    ("/analysis/optimize", {"language": "minic", "code": MINIC}),
    ("/analysis/optimize", {"language": "python", "code": "x = 1"}),
    ("/security/scan", {"language": "python", "code": "import os\nos.system(input())\npassword = 'hunter2'"}),
    ("/security/scan", {"language": "cpp", "code": "int main(){ char b[8]; gets(b); strcpy(b, argv[1]); }"}),
    ("/security/scan", {"language": "java", "code": "MessageDigest.getInstance(\"MD5\");"}),
    ("/analysis/lex", {"language": "ruby", "code": "x"}),
]


@pytest.fixture()
def demo_client(client):
    from app.core.config import get_settings
    s = get_settings()
    s.public_demo = True          # the server variant that does not store scans, like the browser demo
    yield client
    s.public_demo = False


def call(path, body, method="POST"):
    r = json.loads(bridge.handle(method, path, json.dumps(body) if body is not None else ""))
    return r["status"], r["body"]


@pytest.mark.parametrize("path,body", CASES)
def test_bridge_matches_the_rest_api(demo_client, path, body):
    server = demo_client.post("/api" + path, json=body)
    status, payload = call(path, body)
    assert status == server.status_code
    assert payload == server.json()


def test_templates_match(client):
    assert call("/templates", None, "GET") == (200, client.get("/api/templates").json())


def test_minic_execution_results():
    s, r = call("/execute", {"language": "minic", "code": 'int s = 0;\nfor (int i = 1; i <= 5; i++) { s += i; }\nprint("sum", s);'})
    assert s == 200 and r["status"] == "success" and r["stdout"] == "sum 15\n" and r["exit_code"] == 0 and r["sandbox"] == "browser"
    assert r["compile"]["status"] == "success" and r["run"]["exit_code"] == 0
    s, r = call("/execute", {"language": "minic", "code": 'int x = "a";\nprint(y);'})
    assert r["status"] == "compile_error" and len(r["diagnostics"]) == 2 and r["diagnostics"][1]["line"] == 2 and r["run"] is None
    s, r = call("/execute", {"language": "minic", "code": "int d = 0;\nprint(1 / d);"})
    assert r["status"] == "runtime_error" and "Division by zero" in r["stderr"] and r["exit_code"] == 1
    s, r = call("/execute", {"language": "minic", "code": "int i = 0; while (true) { i++; }"})
    assert r["status"] == "runtime_error" and "Step limit" in r["stderr"]
    s, r = call("/execute", {"language": "minic", "code": 'while (true) { print("xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"); }'})
    assert r["status"] == "output_limit" and r["truncated"] is True
    s, r = call("/compile", {"language": "minic", "code": "print(1);"})
    assert r["status"] == "success" and r["stdout"] == "" and r["run"] is None


def test_execution_of_other_languages_is_refused_clearly():
    for lang, name in [("python", "main.py"), ("cpp", "main.cpp"), ("java", "Main.java")]:
        s, r = call("/execute", {"language": lang, "code": "x"})
        assert s == 400 and "not available in the browser demo" in r["detail"]


def test_bad_requests_and_unknown_routes():
    assert call("/execute", {"language": "minic", "files": [{"name": "../x.mc", "content": ""}]})[0] == 400
    assert call("/execute", {"language": "minic"})[0] == 422
    assert call("/nope", {})[0] == 404
    assert call("/analysis/nope", {"language": "minic", "code": "x"})[0] == 404
    assert bridge.handle("POST", "/analysis/pipeline", "not json").startswith('{"status": 500')   # never raises
