#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p demo/.local
run=$(mktemp -d "$PWD/demo/.local/session.XXXXXX")
sed 's/127.0.0.1:9900/127.0.0.1:19900/' simulator/kubeconfig.yaml > "$run/kubeconfig"
export PYTHON_DOTENV_DISABLED=1 GEMINI_API_KEY="" GOOGLE_API_KEY="" KUBECONFIG="$run/kubeconfig"
export EXHIBIT_DB_PATH="$run/dummy.db" EXHIBIT_REVIEWERS="Asha Demo:demo-reviewer-0001"
export EXHIBIT_SIMULATOR_URL=http://127.0.0.1:19900 FRONTEND_ORIGIN=http://127.0.0.1:3101
export PROMETHEUS_URL="$EXHIBIT_SIMULATOR_URL" LOKI_URL="$EXHIBIT_SIMULATOR_URL" JAEGER_URL="$EXHIBIT_SIMULATOR_URL"
export ALERT_WEBHOOK_URL=http://127.0.0.1:18001/api/alerts/alertmanager K8S_NAMESPACE=default
export PYTHONPATH="$PWD/backend:$PWD/demo"
python=backend/.venv/bin/python
"$python" -m uvicorn simulator.app:app --host 127.0.0.1 --port 19900 --no-access-log &
sim=$!
trap 'kill "$sim" ${api:-} 2>/dev/null || true' EXIT
"$python" -m uvicorn offline:app --host 127.0.0.1 --port 18001 --no-access-log &
api=$!
sleep 2
kill -0 "$sim"
kill -0 "$api"
"$python" demo/seed.py
wait "$api"
