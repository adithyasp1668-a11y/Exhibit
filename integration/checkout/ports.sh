#!/usr/bin/env bash
# Keep all forwards tied to the supervisor's input pipe. Never kill by port.
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"
jobs_owned=()
cleanup() {
  for pid in "${jobs_owned[@]}"; do kill "$pid" 2>/dev/null || true; done
  wait || true
}
trap cleanup EXIT
forward() {
  local ns=$1
  shift
  kubectl --context kind-exibit-lab -n "$ns" port-forward --address=127.0.0.1 "$@" &
  jobs_owned+=("$!")
}
forward observability svc/lab-prometheus 9090:9090
forward boutique svc/frontend 8080:80
forward observability svc/loki 3100:3100
forward observability svc/jaeger 16686:16686
forward observability deployment/alertmanager 9093:9093 18000:8000
forward boutique deployment/exibit-observer 8766:8766
forward boutique deployment/exibit-recovery 8765:8765
while true; do
  if read -rt 2; then exit 0; else rc=$?; fi
  if ((rc <= 128)); then exit 0; fi
  for pid in "${jobs_owned[@]}"; do kill -0 "$pid" || exit 1; done
done
