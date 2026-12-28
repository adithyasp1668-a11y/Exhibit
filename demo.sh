#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
# ./demo.sh       two incidents to work through as a reviewer
# ./demo.sh auto  Exhibit handles two new incidents by itself, told step by step in this terminal
mode=${1:-review}
if [[ $# -gt 1 || ( "$mode" != review && "$mode" != auto ) ]]; then
  echo "Usage: ./demo.sh [auto]" >&2
  exit 2
fi
export EXHIBIT_DEMO_MODE=$mode
url=http://127.0.0.1:3101/incidents
ready() {
  curl -fsS --max-time 2 http://127.0.0.1:18001/api/config 2>/dev/null | grep -q '"offline_demo":true' &&
    { [[ "$mode" == auto ]] ||
      curl -fsS --max-time 2 http://127.0.0.1:18001/api/incidents 2>/dev/null | grep -q '"data_source":"simulated"'; } &&
    curl -fsS --max-time 4 "$url" >/dev/null 2>&1
}
if [[ "$mode" == review ]] && ready; then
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
  status=$?
  trap '' INT TERM HUP # a second Ctrl+C must not interrupt this
  trap - EXIT
  for pid in "${story:-}" "${web:-}" "${api:-}"; do
    if [[ -n "$pid" ]]; then kill -TERM "$pid" 2>/dev/null || true; fi
  done
  wait || true
  # After a failure the server log stays, so the cause can be found.
  if [[ "$mode" == auto && $status -gt 128 ]]; then rm -f "$log"; fi
}
log=demo/.local/auto.log
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP
# The automatic demo tells its story in this terminal, so the servers write to a file.
if [[ "$mode" == auto ]]; then
  : > "$log"
  echo "Starting the practice shop, Exhibit and the website..."
fi
start() {
  if [[ "$mode" == auto ]]; then exec bash "$1" >> "$log" 2>&1; else exec bash "$1"; fi
}
start demo/api.sh &
api=$!
start demo/web.sh &
web=$!
for attempt in {1..60}; do
  kill -0 "$api"
  kill -0 "$web"
  if ready; then
    if [[ "$mode" == auto ]]; then
      python=backend/.venv/bin/python
      if [[ ! -x "$python" ]]; then python=demo/.local/venv/bin/python; fi
      # In the background with this terminal as input, so that stopping the demo does not wait for the story.
      "$python" demo/auto.py <&0 &
      story=$!
      wait "$story"
    else
      printf '\nExhibit demo: %s\nReviewer tokens: demo-reviewer-0001 (opened the incidents), demo-reviewer-0002 (can approve fixes)\nPress Ctrl+C to stop.\n' "$url"
    fi
    while kill -0 "$api" 2>/dev/null && kill -0 "$web" 2>/dev/null; do
      sleep 1 &
      wait $! # unlike a plain sleep, this lets Ctrl+C stop the demo at once
    done
    break
  fi
  sleep 1
done
if [[ "$mode" == auto ]]; then tail -20 "$log" >&2; fi
echo "Demo failed to start or a service stopped. See the logs above." >&2
exit 1
