#!/usr/bin/env bash
# Bad setting: checkoutservice is given the wrong port for paymentservice
# Usage: faults/scripts/checkout-bad-payment-addr.sh inject | remove
set -euo pipefail
NS="${K8S_NAMESPACE:-default}"
case "${1:-}" in
  inject) kubectl -n "$NS" set env deployment/checkoutservice PAYMENT_SERVICE_ADDR=paymentservice:50052 ;;
  remove) kubectl -n "$NS" set env deployment/checkoutservice PAYMENT_SERVICE_ADDR=paymentservice:50051 ;;
  *) echo "usage: $0 inject|remove" >&2; exit 2 ;;
esac
kubectl -n "$NS" rollout status deployment/checkoutservice --timeout=120s
