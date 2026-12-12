#!/usr/bin/env bash
# Bad setting: recommendationservice is given the wrong port for productcatalogservice
# Usage: faults/scripts/recommendation-bad-catalog-addr.sh inject | remove
set -euo pipefail
NS="${K8S_NAMESPACE:-default}"
case "${1:-}" in
  inject) kubectl -n "$NS" set env deployment/recommendationservice PRODUCT_CATALOG_SERVICE_ADDR=productcatalogservice:3551 ;;
  remove) kubectl -n "$NS" set env deployment/recommendationservice PRODUCT_CATALOG_SERVICE_ADDR=productcatalogservice:3550 ;;
  *) echo "usage: $0 inject|remove" >&2; exit 2 ;;
esac
kubectl -n "$NS" rollout status deployment/recommendationservice --timeout=120s
