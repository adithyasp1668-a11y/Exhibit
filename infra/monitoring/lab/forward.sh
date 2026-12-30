#!/usr/bin/env bash
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"
kubectl --context kind-exibit-lab -n observability port-forward --address=127.0.0.1 svc/lab-prometheus 9090:9090 &
prom=$!
kubectl --context kind-exibit-lab -n boutique port-forward --address=127.0.0.1 svc/frontend 8080:80 &
shop=$!
kubectl --context kind-exibit-lab -n observability port-forward --address=127.0.0.1 svc/loki 3100:3100 &
logs=$!
kubectl --context kind-exibit-lab -n observability port-forward --address=127.0.0.1 svc/jaeger 16686:16686 &
traces=$!
kubectl --context kind-exibit-lab -n observability port-forward --address=127.0.0.1 deployment/alertmanager 9093:9093 18000:8000 &
alerts=$!
trap 'kill "$prom" "$shop" "$logs" "$traces" "$alerts" 2>/dev/null || true' EXIT
wait -n "$prom" "$shop" "$logs" "$traces" "$alerts"
