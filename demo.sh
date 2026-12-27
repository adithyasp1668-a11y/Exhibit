#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
url=http://127.0.0.1:3101/incidents
ready() {
  curl -fsS --max-time 2 http://127.0.0.1:18001/api/config 2>/dev/null | grep -q '"offline_demo":true' &&
    curl -fsS --max-time 2 http://127.0.0.1:18001/api/incidents 2>/dev/null | grep -q '"data_source":"simulated"' &&
    curl -fsS --max-time 4 "$url" >/dev/null 2>&1
}
if ready; then
  echo "Demo already running at $url"
  echo "Reviewer tokens: demo-reviewer-0001 (opened the incidents), demo-reviewer-0002 (can approve fixes)"
  exit 0
fi
for port in 19900 18001 3101; do
  if nc -z 127.0.0.1 "$port"; then
    echo "Port $port is busy. Stop the previous demo before restarting." >&2
    exit 1
  fi
done
mkdir -p demo/.local
if [[ ! -x backend/.venv/bin/python ]]; then
  venv=demo/.local/venv
  if [[ ! -x "$venv/bin/python" ]]; then
    python3 -m venv "$venv"
  fi
  if ! cmp -s backend/requirements.txt "$venv/installed.txt"; then
    "$venv/bin/python" -m pip install --disable-pip-version-check -r backend/requirements.txt
    cp backend/requirements.txt "$venv/installed.txt"
  fi
fi
if [[ ! -x frontend/node_modules/.bin/next ]]; then
  npm ci --prefix frontend --ignore-scripts --no-audit --no-fund
fi
cleanup() {
  trap - EXIT INT TERM
  for pid in "${web:-}" "${api:-}"; do
    if [[ -n "$pid" ]]; then kill -TERM "$pid" 2>/dev/null || true; fi
  done
  wait || true
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
bash demo/api.sh &
api=$!
bash demo/web.sh &
web=$!
for attempt in {1..60}; do
  kill -0 "$api"
  kill -0 "$web"
  if ready; then
    printf '\nExhibit demo: %s\nReviewer tokens: demo-reviewer-0001 (opened the incidents), demo-reviewer-0002 (can approve fixes)\nPress Ctrl+C to stop.\n' "$url"
    while kill -0 "$api" 2>/dev/null && kill -0 "$web" 2>/dev/null; do sleep 1; done
    break
  fi
  sleep 1
done
echo "Demo failed to start or a service stopped. See the logs above." >&2
exit 1
