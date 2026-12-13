#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export DOCKER_CONTEXT=colima-exhibit KUBECONFIG="$PWD/.local/kubeconfig"
if [[ ! -s "$KUBECONFIG" ]]; then
  kind create cluster --name exhibit --config ../../infra/kind-config.yaml --kubeconfig "$KUBECONFIG" --wait 150s
fi
[[ "$(kubectl config current-context)" == kind-exhibit ]]
kubectl wait --for=condition=Ready node/exhibit-control-plane --timeout=120s
source .local/lab.env
docker build -f Dockerfile -t exhibit/customworks:a38bf7a "$CW_SOURCE"
set -eo pipefail
for img in exhibit/customworks:a38bf7a postgres:17-alpine prom/prometheus:v3.5.0 jaegertracing/all-in-one:1.62.0 grafana/loki:3.5.5 registry.k8s.io/kube-state-metrics/kube-state-metrics:v2.16.0 grafana/grafana:12.1.1 otel/opentelemetry-collector-contrib:0.128.0; do
  docker image inspect "$img" >/dev/null 2>&1 || docker pull -q "$img"
  docker save --platform linux/arm64 "$img" | docker exec -i exhibit-control-plane ctr -n k8s.io images import --platform linux/arm64 - >/dev/null
  echo "Loaded $img"
done
kubectl create namespace monitoring --dry-run=client -o yaml | kubectl apply -f -
ip=$(kubectl get node exhibit-control-plane -o jsonpath='{.status.addresses[?(@.type=="InternalIP")].address}')
sed "s/NODE_IP/$ip/" prometheus.yaml > .local/prometheus.yaml
kubectl -n monitoring create configmap monitoring --from-file=.local/prometheus.yaml --from-file=otel.yaml --from-file=sources.yaml --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f monitor.yaml
kubectl -n monitoring rollout status deployment/telemetry --timeout=130s
kubectl create configmap catalog --from-file=catalog.sql --from-file=observe.cjs --dry-run=client -o yaml | kubectl apply -f -
if ! kubectl get secret catalog >/dev/null 2>&1; then
  printf 'password=%s\nurl=postgres://exhibit:%s@127.0.0.1:5432/catalog\njwt=%s\n' "$CW_DB" "$CW_DB" "$CW_JWT" | kubectl create secret generic catalog --from-env-file=/dev/stdin
fi
kubectl apply -f app.yaml
kubectl rollout status deploy/customworks --timeout=90s
kubectl exec deploy/customworks -c api -- node -e 'require("./jobs/reconcilePayments").reconcilePendingPayments().then(ok=>{console.log("reconciliation",ok);process.exit(ok?0:1)})'
kubectl exec deploy/customworks -c api -- node -e 'fetch("http://127.0.0.1:4000/api/products/public").then(async r=>{const {products:p}=await r.json();if(r.status!==200||p.length!==1||p[0].id!=="cw-demo"||Number(p[0].price)!==250||p[0].stock!==12||p[0].name!=="Exhibit test mug")throw Error("mismatch");console.log(r.status,"catalogue verified")})'
bash reader.sh
