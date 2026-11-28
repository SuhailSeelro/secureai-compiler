import logging
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from app.core.config import get_settings
from app.database.db import init_db, SessionLocal
from app.api import system, execution, analysis, projects, ai, reports

log = logging.getLogger("secureai")
settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    with SessionLocal() as db:
        system.apply_saved_settings(db)
    yield


app = FastAPI(title=settings.app_name, version=settings.version, lifespan=lifespan,
              description="Compilation, execution, compiler-construction analysis, security scanning and optimisation API.")
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
                   allow_methods=["*"], allow_headers=["*"])
for r in (system.router, execution.router, analysis.router, projects.router, ai.router, reports.router):
    app.include_router(r, prefix="/api")


# In public-demo mode only read requests and the stateless analysis endpoints are allowed.
DEMO_POST_PREFIXES = ("/api/analysis/",)                      # stateless compiler stages
DEMO_POST_EXACT = ("/api/security/scan", "/api/reports/pdf")  # exact paths: "/api/security/scans" must NOT match
DEMO_BLOCKED_MESSAGE = ("This action is disabled in the public demo (code execution, saving projects, settings and AI are only "
                        "available when you run SecureAI Compiler on your own computer).")


@app.middleware("http")
async def public_demo_guard(request: Request, call_next):
    if settings.public_demo and request.url.path.startswith("/api/"):
        path = request.url.path
        safe_read = request.method in ("GET", "HEAD", "OPTIONS") and not path.startswith("/api/ai/")
        safe_post = request.method == "POST" and (path.startswith(DEMO_POST_PREFIXES) or path in DEMO_POST_EXACT)
        blocked = not (safe_read or safe_post)
        if blocked:
            return JSONResponse(status_code=403, content={"detail": DEMO_BLOCKED_MESSAGE})
    return await call_next(request)


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError):
    errors = [{"loc": [str(x) for x in e["loc"] if x != "body"], "msg": str(e["msg"]).removeprefix("Value error, "), "type": e["type"]} for e in exc.errors()]
    detail = "; ".join(f"{'.'.join(e['loc'])}: {e['msg']}" if e["loc"] else e["msg"] for e in errors) or "Invalid request"
    return JSONResponse(status_code=422, content={"detail": detail, "errors": errors})


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception):
    log.exception("Unhandled error")
    return JSONResponse(status_code=500, content={"detail": f"Internal error: {type(exc).__name__}"})


@app.get("/api/{rest:path}", include_in_schema=False)
def api_not_found(rest: str):
    return JSONResponse(status_code=404, content={"detail": f"Unknown API route /api/{rest}"})


dist = Path(settings.frontend_dist)
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
