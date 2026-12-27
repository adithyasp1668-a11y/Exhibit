#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PATH="$HOME/.local/bin:$PATH"
k=(kubectl --context kind-exibit-lab -n boutique)
"${k[@]}" get node exibit-lab-control-plane -o name
python3 -B -m unittest -v test_journal.py test_delivery.py
kubectl kustomize . | "${k[@]}" apply -f -
"${k[@]}" rollout status deploy/exibit-journal --timeout=150s
