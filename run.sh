#!/usr/bin/env bash
# Finds Python and hands over to run.py, which checks the settings and starts the backend and the website.
# On Windows without Git Bash, run run.py directly. See docs/STARTUP.md.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

for python in "${VIRTUAL_ENV:-/none}"/{bin/python,Scripts/python.exe} \
              "$ROOT_DIR"/{backend/.venv,.venv}/{bin/python,Scripts/python.exe}; do
  if [[ -x "$python" ]]; then
    exec "$python" "$ROOT_DIR/run.py" "$@"
  fi
done

for name in python3 python; do
  if command -v "$name" >/dev/null 2>&1 && "$name" -c "import uvicorn" >/dev/null 2>&1; then
    exec "$name" "$ROOT_DIR/run.py" "$@"
  fi
done

echo "No Python environment in .venv or backend/.venv. See docs/STARTUP.md." >&2
exit 1
