.PHONY: help setup test eval ui up down faults

PY := backend/.venv/bin/python
CHAOS := $(wildcard faults/chaos/*.yaml)

help:            ## Show this list
	@grep -E '^[a-z-]+: .*##' $(MAKEFILE_LIST) | sed -E 's/:[^#]*## /\t/' | expand -t 16

setup:           ## Install backend and frontend dependencies
	test -d backend/.venv || python3 -m venv backend/.venv
	$(PY) -m pip install -r backend/requirements.txt
	npm --prefix frontend install

test:            ## Backend tests and frontend lint
	cd backend && .venv/bin/pytest -q
	npm --prefix frontend run lint

RUNS ?= 3
eval:            ## Every scenario, Exhibit vs baseline, on the simulator (RUNS=3)
	$(PY) eval/evaluate.py --runs $(RUNS)

ui:              ## Frontend only, against a running backend
	npm --prefix frontend run dev

up:              ## Create the kind cluster with Online Boutique, telemetry and Chaos Mesh
	@grep -qsE '^ALERTMANAGER_TOKEN=.{32}' .env || { echo "Set ALERTMANAGER_TOKEN in .env first: at least 32 random characters. The backend refuses alerts without it." >&2; exit 1; }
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

down:            ## Delete the kind cluster
	kind delete cluster --name exhibit

faults:          ## List the fault scenarios and how to inject each one on a cluster
	@grep -hE '^(id|name|inject):' faults/scenarios/*.yaml | sed -E 's/^[a-z]+: //' | paste -d '\t' - - - | expand -t 6,52
