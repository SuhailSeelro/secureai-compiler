import os
import tempfile
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="secureai_tests_")
os.environ["SECUREAI_DATABASE_URL"] = f"sqlite:///{Path(_TMP, 'test.db').as_posix()}"
os.environ["SECUREAI_EXEC_TIMEOUT_SECONDS"] = "3"
os.environ["SECUREAI_MAX_OUTPUT_BYTES"] = "50000"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402
from app.services import toolchain  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


def files(name, content):
    return [{"name": name, "content": content}]


def needs(lang):
    ok = toolchain.language_ready(lang)
    return pytest.mark.skipif(not ok, reason=f"{lang} toolchain not installed")
