.PHONY: help setup demo demo-offline demo-reset test eval ui up down faults

PY := backend/.venv/bin/python
CHAOS := $(wildcard faults/chaos/*.yaml)

help:            ## Show this list
	@grep -E '^[a-z-]+: .*##' $(MAKEFILE_LIST) | sed -E 's/:[^#]*## /\t/' | expand -t 16

setup:           ## Install backend and frontend dependencies
	test -d backend/.venv || python3 -m venv backend/.venv
	$(PY) -m pip install -r backend/requirements.txt
	npm --prefix frontend install

demo:            ## Full demo on this machine: real Gemini, simulated cluster, no Docker
	./demo.sh

demo-offline:    ## UI only, on built-in sample data (no backend, no Gemini, no network)
	NEXT_PUBLIC_MOCK=1 npm --prefix frontend run dev

demo-reset:      ## Delete the demo's incidents (stop the demo first)
	rm -f backend/demo.db backend/demo.db-shm backend/demo.db-wal

test:            ## Backend tests and frontend lint
	cd backend && .venv/bin/pytest -q
	npm --prefix frontend run lint

RUNS ?= 3
eval:            ## Every scenario, Exhibit vs baseline, on the simulator (RUNS=3)
	$(PY) eval/evaluate.py --runs $(RUNS)

ui:              ## Frontend only, against a running backend
	npm --prefix frontend run dev

up:              ## Create the kind cluster with Online Boutique, telemetry and Chaos Mesh
	kind create cluster --name exhibit --config infra/kind-config.yaml
	helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
	helm repo add open-telemetry https://open-telemetry.github.io/opentelemetry-helm-charts
	helm repo add grafana https://grafana.github.io/helm-charts
	helm repo add chaos-mesh https://charts.chaos-mesh.org
	helm repo update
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
