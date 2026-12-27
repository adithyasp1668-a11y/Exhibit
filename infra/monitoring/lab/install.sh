#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PATH="$HOME/.local/bin:$PATH"
node=exibit-lab-control-plane
k=(kubectl --context kind-exibit-lab)
ip=$("${k[@]}" get node "$node" -o jsonpath='{.status.addresses[?(@.type=="InternalIP")].address}')
[[ "$ip" =~ ^[0-9.]+$ ]] || exit 1
"${k[@]}" get deployment -n boutique frontend checkoutservice paymentservice
"${k[@]}" create namespace observability --dry-run=client -o yaml | "${k[@]}" apply -f -
docker exec "$node" cat /var/lib/kubelet/pki/kubelet.crt |
  "${k[@]}" -n observability create configmap lab-node-cert --from-file=kubelet.crt=/dev/stdin --dry-run=client -o yaml |
  "${k[@]}" apply -f -
receiver=$(bash alerts/build.sh)
[[ "$receiver" =~ ^exibit-alert-receiver:[0-9a-f]{12}$ ]] || exit 1
if [[ -z $("${k[@]}" -n observability get secret lab-alert-token --ignore-not-found -o name) ]]; then
  openssl rand -hex 32 | tr -d '\n' | "${k[@]}" -n observability create secret generic lab-alert-token --from-file=token=/dev/stdin
fi
kubectl kustomize . | sed "s/NODE_IP/$ip/g; s/RECEIVER_IMAGE/$receiver/g" | "${k[@]}" apply -f -
for deployment in lab-state jaeger otel-collector alertmanager lab-prometheus loki lab-logs; do
  "${k[@]}" -n observability rollout status "deployment/$deployment" --timeout=300s
done
for service in frontend checkoutservice paymentservice productcatalogservice currencyservice emailservice recommendationservice; do
  address=otel-collector.observability:4317
  case "$service" in
    currencyservice|paymentservice) address="http://$address" ;;
  esac
  "${k[@]}" -n boutique set env deployment/"$service" ENABLE_TRACING=1 OTEL_SERVICE_NAME="$service" COLLECTOR_SERVICE_ADDR="$address"
done
"${k[@]}" -n boutique rollout status deployment --timeout=150s
