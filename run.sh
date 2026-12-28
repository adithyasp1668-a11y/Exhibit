#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
UVICORN="$ROOT_DIR/backend/.venv/bin/uvicorn"

if [[ ! -x "$UVICORN" ]]; then
  if command -v uvicorn >/dev/null 2>&1; then
    UVICORN="uvicorn"
  else
    echo "Missing backend/.venv/bin/uvicorn. See Quick Start in README.md." >&2
    exit 1
  fi
fi

cleanup() {
  local code=$?
  trap - INT TERM EXIT
  [[ -n "${BACKEND_PID:-}" ]] && kill "$BACKEND_PID" 2>/dev/null || true
  [[ -n "${FRONTEND_PID:-}" ]] && kill "$FRONTEND_PID" 2>/dev/null || true
  wait 2>/dev/null || true
  exit "$code"
}
trap cleanup INT TERM EXIT

echo "Starting Exhibit backend on http://127.0.0.1:8000 ..."
"$UVICORN" app.main:app --app-dir "$ROOT_DIR/backend" --reload --port 8000 &
BACKEND_PID=$!

echo "Starting Exhibit frontend on http://localhost:3000 ..."
npm --prefix "$ROOT_DIR/frontend" run dev &
FRONTEND_PID=$!

wait "$BACKEND_PID" "$FRONTEND_PID"
