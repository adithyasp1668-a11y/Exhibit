#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export KUBECONFIG="$PWD/.local/kubeconfig"
bash reader.sh
kubectl -n monitoring port-forward --address 127.0.0.1 deploy/telemetry 19090:9090 13100:3100 26686:16686 13000:3000 > .local/forward.log 2>&1 &
forward=$!
trap 'kill "$forward" 2>/dev/null || true' EXIT
sleep 2
kill -0 "$forward"
PYTHONPATH="$PWD/../../backend" ../../backend/.venv/bin/python -m uvicorn live:app --host 127.0.0.1 --port 18000 --no-access-log
