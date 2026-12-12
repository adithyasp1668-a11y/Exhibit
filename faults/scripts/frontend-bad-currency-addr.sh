#!/usr/bin/env bash
# Bad setting: frontend is given the wrong port for currencyservice
# Usage: faults/scripts/frontend-bad-currency-addr.sh inject | remove
set -euo pipefail
NS="${K8S_NAMESPACE:-default}"
case "${1:-}" in
  inject) kubectl -n "$NS" set env deployment/frontend CURRENCY_SERVICE_ADDR=currencyservice:7001 ;;
  remove) kubectl -n "$NS" set env deployment/frontend CURRENCY_SERVICE_ADDR=currencyservice:7000 ;;
  *) echo "usage: $0 inject|remove" >&2; exit 2 ;;
esac
kubectl -n "$NS" rollout status deployment/frontend --timeout=120s
