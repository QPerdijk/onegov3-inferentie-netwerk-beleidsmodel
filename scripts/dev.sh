#!/usr/bin/env bash
# Start the API (:8000) and the interface (:5173) together. Ctrl+C stops both.
# First time: see README.md, "Installeren".
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
(cd "$ROOT/backend" && .venv/bin/uvicorn app.main:app --reload --reload-dir app --reload-dir ../engine --port 8000) &
API=$!
trap 'kill $API 2>/dev/null || true' EXIT
cd "$ROOT/frontend" && npm run dev
