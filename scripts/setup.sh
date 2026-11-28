#!/usr/bin/env bash
# One-time setup for Linux / macOS / WSL (the Windows equivalent is setup.bat).
set -euo pipefail
cd "$(dirname "$0")/.."
command -v python3 >/dev/null || { echo "Python 3.10-3.13 is required"; exit 1; }
python3 -c 'import sys; sys.exit(0 if (3,10) <= sys.version_info[:2] <= (3,13) else 1)' || { echo "Python 3.10-3.13 is required"; python3 --version; exit 1; }
command -v node >/dev/null && command -v npm >/dev/null || { echo "Node.js 18+ and npm are required"; exit 1; }
echo "[1/4] virtual environment"; [ -x backend/.venv/bin/python ] || python3 -m venv backend/.venv
echo "[2/4] backend dependencies"; backend/.venv/bin/python -m pip install -q --upgrade pip; backend/.venv/bin/python -m pip install -q -r backend/requirements.txt
echo "[3/4] frontend dependencies"; (cd frontend && npm install --no-audit --no-fund --loglevel=error)
echo "[4/4] frontend build"; (cd frontend && npm run build)
[ -f .env ] || cp .env.example .env
for t in g++ javac; do command -v "$t" >/dev/null && echo "  [found]   $t" || echo "  [missing] $t (that language will be unavailable)"; done
command -v bwrap >/dev/null && echo "  [found]   bwrap (strong sandbox available)" || echo "  [missing] bwrap: install 'bubblewrap' for stronger isolation"
echo "Setup complete. Start with scripts/start.sh"
