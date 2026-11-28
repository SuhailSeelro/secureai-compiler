"""Optional local Ollama integration. Everything else works when Ollama is absent."""
import httpx
from sqlalchemy.orm import Session
from app.core.config import get_settings

SYSTEM = ("You are a careful programming and compiler-construction tutor inside the SecureAI Compiler IDE. "
          "Be concise and concrete, reference line numbers, and state uncertainty. Your output may be wrong: "
          "never claim a vulnerability is confirmed or that an optimisation is faster unless it was measured.")

PROMPTS = {
    "explain_code": "Explain what the following {lang} code does, step by step, for a university student.\n\n```{lang}\n{code}\n```",
    "explain_error": "Explain this compiler/runtime error from {lang} code in plain language, say what causes it and how to fix it.\n\nError output:\n{context}\n\nCode:\n```{lang}\n{code}\n```",
    "suggest_fix": "Suggest a minimal fix for the problems below in this {lang} code. Show the corrected code.\n\nProblems:\n{context}\n\nCode:\n```{lang}\n{code}\n```",
    "explain_security": "Explain these static-analysis security findings for {lang} code: why each matters, how it could be abused, and the safest fix. Note which findings may be false positives.\n\nFindings:\n{context}\n\nCode:\n```{lang}\n{code}\n```",
    "suggest_optimization": "Suggest optimisations for this {lang} code (algorithmic and compiler-level). Do not claim speed-ups that were not measured.\n\n```{lang}\n{code}\n```",
    "generate_docs": "Write clear documentation (overview, parameters, return values, examples) for this {lang} code in Markdown.\n\n```{lang}\n{code}\n```",
    "ask": "{question}\n\nRelevant {lang} code (may be empty):\n```{lang}\n{code}\n```",
}


class AIUnavailable(Exception):
    pass


def config(db: Session | None = None):
    s = get_settings()
    return s.ollama_endpoint.rstrip("/"), s.ollama_model


def status(endpoint: str | None = None) -> dict:
    s = get_settings()
    ep = (endpoint or s.ollama_endpoint).rstrip("/")
    try:
        r = httpx.get(f"{ep}/api/tags", timeout=4)
        r.raise_for_status()
        models = [m.get("name") or m.get("model") for m in r.json().get("models", [])]
        return {"reachable": True, "endpoint": ep, "models": models, "configured_model": s.ollama_model, "error": None}
    except Exception as e:
        return {"reachable": False, "endpoint": ep, "models": [], "configured_model": s.ollama_model, "error": f"{type(e).__name__}: {e}"[:200]}


def ask(action: str, language: str, code: str, context: str, question: str, model: str | None) -> dict:
    s = get_settings()
    ep = s.ollama_endpoint.rstrip("/")
    model = model or s.ollama_model
    if not model:
        raise AIUnavailable("No Ollama model selected. Choose one in Settings > AI Assistant.")
    if action == "ask" and not question.strip():
        raise ValueError("Please enter a question")
    prompt = PROMPTS[action].format(lang=language, code=code, context=context or "(none)", question=question)
    try:
        r = httpx.post(f"{ep}/api/chat", json={"model": model, "stream": False, "messages": [
            {"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]}, timeout=s.ollama_timeout_seconds)
    except httpx.HTTPError as e:
        raise AIUnavailable(f"Ollama is not reachable at {ep} ({type(e).__name__}). The rest of the application is unaffected.")
    if r.status_code != 200:
        raise AIUnavailable(f"Ollama returned HTTP {r.status_code}: {r.text[:200]}")
    try:
        text = r.json()["message"]["content"]
    except (KeyError, ValueError):
        raise AIUnavailable("Unexpected response format from Ollama")
    return {"action": action, "model": model, "response": text}
