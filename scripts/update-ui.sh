#!/usr/bin/env bash
# Rebuild the UI after copying in new frontend files. Installed packages and saved projects are untouched.
set -euo pipefail
cd "$(dirname "$0")/../frontend"
[ -d node_modules ] || { echo "Run scripts/setup.sh first"; exit 1; }
npm run build
echo "UPDATE COMPLETE. Restart the app."
