from fastapi import APIRouter, HTTPException
from app.schemas.schemas import AIRequest
from app.services import ai

router = APIRouter(prefix="/ai", tags=["ai"])


@router.post("/assist")
def assist(body: AIRequest):
    """Optional local-LLM assistance. Returns 503 when Ollama is unavailable; nothing else depends on it."""
    try:
        return ai.ask(body.action, body.language, body.code, body.context, body.question, body.model)
    except ai.AIUnavailable as e:
        raise HTTPException(503, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))
