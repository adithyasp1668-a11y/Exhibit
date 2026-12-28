#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p demo/.local
run=$(mktemp -d "$PWD/demo/.local/session.XXXXXX")
cleanup() {
  trap '' INT TERM HUP # a second Ctrl+C must not interrupt this
  trap - EXIT
  kill "${sim:-}" "${api:-}" 2>/dev/null || true
  wait || true
  rm -rf "$run" # this run's incidents, evidence and history
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP
sed 's/127.0.0.1:9900/127.0.0.1:19900/' simulator/kubeconfig.yaml > "$run/kubeconfig"
export PYTHON_DOTENV_DISABLED=1 EXHIBIT_AI_PROVIDER=gemini OPENAI_API_KEY="" GEMINI_API_KEY="" GOOGLE_API_KEY="" KUBECONFIG="$run/kubeconfig"
export EXHIBIT_DB_PATH="$run/dummy.db" EXHIBIT_REVIEWERS="Asha Demo:demo-reviewer-0001,Ben Demo:demo-reviewer-0002"
roles=""
for name in "Asha Demo" "Ben Demo"; do
  for role in viewer reviewer operator lab_operator; do roles+="$name:$role,"; done
done
export EXHIBIT_ROLES="${roles%,}"
export EXHIBIT_SIMULATOR_URL=http://127.0.0.1:19900 FRONTEND_ORIGIN=http://127.0.0.1:3101
export PROMETHEUS_URL="$EXHIBIT_SIMULATOR_URL" LOKI_URL="$EXHIBIT_SIMULATOR_URL" JAEGER_URL="$EXHIBIT_SIMULATOR_URL"
export ALERT_WEBHOOK_URL=http://127.0.0.1:18001/api/alerts/alertmanager K8S_NAMESPACE=default
# The simulator signs its alerts with a token that only this run knows.
export ALERTMANAGER_TOKEN=$(od -An -N32 -tx1 /dev/urandom | tr -d ' \n')
mode=${EXHIBIT_DEMO_MODE:-review}
export EXHIBIT_AUTOPILOT=""
if [[ "$mode" == auto ]]; then EXHIBIT_AUTOPILOT=1; fi
export PYTHONPATH="$PWD/backend:$PWD/demo"
python=backend/.venv/bin/python
if [[ ! -x "$python" ]]; then python=demo/.local/venv/bin/python; fi
"$python" -m uvicorn simulator.app:app --host 127.0.0.1 --port 19900 --no-access-log &
sim=$!
"$python" -m uvicorn offline:app --host 127.0.0.1 --port 18001 --no-access-log &
api=$!
for attempt in {1..60}; do
  kill -0 "$sim"
  kill -0 "$api"
  if curl -fsS --max-time 1 "$EXHIBIT_SIMULATOR_URL/health" >/dev/null 2>&1 &&
     curl -fsS --max-time 1 http://127.0.0.1:18001/api/config >/dev/null 2>&1; then
    break
  fi
  sleep 1
done
kill -0 "$sim"
kill -0 "$api"
if [[ "$mode" != auto ]]; then "$python" demo/seed.py; fi
wait "$api"
