#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH=backend
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log &
api_pid=$!
npm run dev --prefix frontend -- --port 5173 --strictPort &
ui_pid=$!
trap 'kill "$api_pid" "$ui_pid" 2>/dev/null || true' EXIT INT TERM
wait -n "$api_pid" "$ui_pid"
