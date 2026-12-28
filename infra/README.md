# Local Kubernetes cluster

Creates a `kind` cluster with Online Boutique, Prometheus, Jaeger, OpenTelemetry, Loki and Chaos Mesh. Requires `kind`, `kubectl` and `helm`. Run everything from the repository root.

## Create it

Set `ALERTMANAGER_TOKEN` in `.env` first, at least 32 random characters. The backend refuses alerts without it. This check prints nothing if the token is missing or too short:

```bash
grep -sE '^ALERTMANAGER_TOKEN=.{32}' .env >/dev/null && echo "Token is set"
```

```bash
set -e
kind create cluster --name exhibit --config infra/kind-config.yaml
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo add open-telemetry https://open-telemetry.github.io/opentelemetry-helm-charts
helm repo add grafana https://grafana.github.io/helm-charts
helm repo add chaos-mesh https://charts.chaos-mesh.org
helm repo update
kubectl create namespace monitoring
sed -n 's/^ALERTMANAGER_TOKEN=//p' .env | tr -d '\r\n' | kubectl -n monitoring create secret generic exhibit-alerts --from-file=token=/dev/stdin
helm install kps prometheus-community/kube-prometheus-stack -n monitoring --create-namespace -f infra/monitoring/prometheus-values.yaml
kubectl apply -f infra/monitoring/jaeger.yaml
helm install otel open-telemetry/opentelemetry-collector -n monitoring -f infra/monitoring/otel-values.yaml
helm install loki grafana/loki-stack -n monitoring -f infra/monitoring/loki-values.yaml
helm install chaos-mesh chaos-mesh/chaos-mesh -n chaos-mesh --create-namespace \
  --set chaosDaemon.runtime=containerd --set chaosDaemon.socketPath=/run/containerd/containerd.sock
kubectl apply -k infra/online-boutique/
kubectl apply -f infra/alerts/
kubectl wait --for=condition=available deploy --all --timeout=300s
infra/rbac/make-kubeconfigs.sh
```

`set -e` stops at the first error. Run the block as a script or in a separate shell, because it also closes the shell it runs in.

## List the faults

```bash
grep -hE '^(id|name|inject):' faults/scenarios/*.yaml
```

## Delete it

```bash
kind delete cluster --name exhibit
```
