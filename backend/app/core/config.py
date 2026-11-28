"""Environment-based configuration (see .env.example)."""
from pathlib import Path
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(ROOT_DIR / ".env"), env_prefix="SECUREAI_", extra="ignore")

    app_name: str = "SecureAI Compiler"
    version: str = "1.0.0"
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'secureai.db').as_posix()}"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000,http://127.0.0.1:8000"

    # execution limits
    exec_timeout_seconds: int = 10
    compile_timeout_seconds: int = 30
    exec_memory_mb: int = 256
    max_output_bytes: int = 200_000
    max_code_bytes: int = 200_000
    max_files: int = 20
    max_concurrent_runs: int = 2
    # "auto" uses the strongest sandbox available on this OS; "off" disables OS sandbox helpers (not recommended)
    sandbox_mode: str = "auto"

    # optional toolchain overrides (full paths)
    python_path: str = ""
    gxx_path: str = ""
    javac_path: str = ""
    java_path: str = ""

    # optional local AI
    ollama_endpoint: str = "http://127.0.0.1:11434"
    ollama_model: str = ""
    ollama_timeout_seconds: int = 120

    # Public demo mode (for hosting on the internet): disables code execution, saving, settings changes and AI;
    # compiler pipeline, optimiser, security scanner and PDF reports still work. Nothing is stored.
    public_demo: bool = False

    frontend_dist: str = str(ROOT_DIR / "frontend" / "dist")


@lru_cache
def get_settings() -> Settings:
    return Settings()
