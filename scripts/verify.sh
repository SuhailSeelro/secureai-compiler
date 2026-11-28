#!/usr/bin/env bash
# Backend test-suite + frontend build verification.
set -euo pipefail
cd "$(dirname "$0")/.."
backend/.venv/bin/python -m pip install -q -r backend/requirements-dev.txt
(cd backend && .venv/bin/python -m pytest tests -q)
(cd frontend && npm run build)
echo "All checks passed."
