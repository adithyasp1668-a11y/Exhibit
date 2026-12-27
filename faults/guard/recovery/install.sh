#!/usr/bin/env bash
# Operator-only installation. No purchase, injection, approval or shipment is executed.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$HOME/.local/bin:$PATH"
k=(kubectl --context kind-exibit-lab -n boutique)
"${k[@]}" get node exibit-lab-control-plane -o name
shipping=$(cat ../../infra/monitoring/lab/instrumentation/{Dockerfile,deploy.sh,tracing.go} client.go instrument.py | sha256sum | cut -c1-12)
image="exibit-recovery:$(docker image inspect exibit-recovery:lab -f '{{.Id}}' | cut -c8-19)"
render() {
  sed "s|RECOVERY_IMAGE|$image|g; s|SHIPPING_BUILD|exibit-shipping:$shipping|g" recovery/sandbox.yaml
}
case "${1:-}" in
  --check) render | "${k[@]}" apply --dry-run=client -f -; exit ;;
  --install) ;;
  *) echo "Use --check for a dry run or --install after approval." >&2; exit 2 ;;
esac
"${k[@]}" get secret exibit-recovery-access -o name
"${k[@]}" rollout status deploy/exibit-journal --timeout=60s
"${k[@]}" rollout status deploy/shippingservice --timeout=60s
current=$("${k[@]}" get deploy shippingservice -o jsonpath='{.spec.template.spec.containers[?(@.name=="server")].image}')
[[ "$current" == "exibit-shipping:$shipping" ]] || { echo "Deploy matching instrumentation first" >&2; exit 1; }
"${k[@]}" exec deploy/exibit-journal -c journal -- python -B -c 'from pathlib import Path; assert Path("/app/retry.py").is_file()'
docker tag exibit-recovery:lab "$image"
kind load docker-image "$image" --name exibit-lab
render | "${k[@]}" apply -f -
"${k[@]}" rollout status deploy/exibit-recovery --timeout=120s
