"""Optional Ollama integration, tested against a real local fake Ollama HTTP server."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
import pytest


class FakeOllama(BaseHTTPRequestHandler):
    last_request = None

    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == "/api/tags":
            self._send(200, {"models": [{"name": "qwen2.5-coder:7b"}, {"name": "llama3.2:3b"}]})
        else:
            self._send(404, {})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        FakeOllama.last_request = body
        if body["model"] == "broken":
            self._send(500, {"error": "model failed"})
        else:
            self._send(200, {"message": {"role": "assistant", "content": "FAKE-ANSWER for " + body["messages"][-1]["content"][:30]}})

    def _send(self, code, obj):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@pytest.fixture(scope="module")
def fake():
    srv = HTTPServer(("127.0.0.1", 0), FakeOllama)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def test_app_works_without_ollama(client):
    client.put("/api/settings", json={"ollama_endpoint": "http://127.0.0.1:9", "ollama_model": "x"})
    st = client.get("/api/ai/status").json()
    assert st["reachable"] is False and st["error"]
    r = client.post("/api/ai/assist", json={"action": "explain_code", "code": "x = 1", "language": "python"})
    assert r.status_code == 503 and "not reachable" in r.json()["detail"]
    assert client.post("/api/execute", json={"language": "python", "code": "print(1)"}).status_code == 200  # everything else unaffected
    assert client.get("/api/health").json()["status"] == "ok"


def test_status_models_and_connection_test(client, fake):
    st = client.get("/api/ai/status", params={"endpoint": fake}).json()
    assert st["reachable"] is True and st["models"] == ["qwen2.5-coder:7b", "llama3.2:3b"]
    assert client.get("/api/ai/status", params={"endpoint": "ftp://x"}).status_code == 422


def test_assist_actions(client, fake):
    client.put("/api/settings", json={"ollama_endpoint": fake, "ollama_model": "qwen2.5-coder:7b"})
    for action in ["explain_code", "explain_error", "suggest_fix", "explain_security", "suggest_optimization", "generate_docs"]:
        r = client.post("/api/ai/assist", json={"action": action, "code": "print(1)", "context": "ctx-123", "language": "python"})
        assert r.status_code == 200, (action, r.text)
        assert r.json()["response"].startswith("FAKE-ANSWER") and r.json()["model"] == "qwen2.5-coder:7b"
    sent = FakeOllama.last_request
    assert sent["stream"] is False and sent["messages"][0]["role"] == "system" and "print(1)" in sent["messages"][1]["content"]
    r = client.post("/api/ai/assist", json={"action": "ask", "question": "What is a lexer?"})
    assert r.status_code == 200 and "What is a lexer" in FakeOllama.last_request["messages"][1]["content"]
    assert client.post("/api/ai/assist", json={"action": "ask", "question": "  "}).status_code == 422
    assert client.post("/api/ai/assist", json={"action": "nonsense"}).status_code == 422


def test_model_override_and_upstream_error(client, fake):
    client.put("/api/settings", json={"ollama_endpoint": fake, "ollama_model": "qwen2.5-coder:7b"})
    assert client.post("/api/ai/assist", json={"action": "explain_code", "code": "x", "model": "llama3.2:3b"}).json()["model"] == "llama3.2:3b"
    r = client.post("/api/ai/assist", json={"action": "explain_code", "code": "x", "model": "broken"})
    assert r.status_code == 503 and "HTTP 500" in r.json()["detail"]


def test_no_model_selected(client, fake):
    client.put("/api/settings", json={"ollama_endpoint": fake})
    from app.core.config import get_settings
    get_settings().ollama_model = ""
    r = client.post("/api/ai/assist", json={"action": "explain_code", "code": "x"})
    assert r.status_code == 503 and "No Ollama model" in r.json()["detail"]
