#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
[ -x backend/.venv/bin/python ] || { echo "Run scripts/setup.sh first"; exit 1; }
[ -f frontend/dist/index.html ] || (cd frontend && npm run build)
echo "SecureAI Compiler: http://127.0.0.1:8000"
cd backend && exec .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
