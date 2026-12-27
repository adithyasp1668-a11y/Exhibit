#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PATH="$HOME/.local/bin:$PATH"
k=(kubectl --context kind-exibit-lab -n boutique)
"${k[@]}" get node exibit-lab-control-plane -o name
image="exibit-recovery:$(docker image inspect exibit-recovery:lab -f '{{.Id}}' | cut -c8-19)"
render() { sed "s|RECOVERY_IMAGE|$image|g" observer.yaml; }
case "${1:-}" in
  --check) render | "${k[@]}" apply --dry-run=client -f -; exit ;;
  --install) ;;
  *) echo "Use --check or --install after approval." >&2; exit 2 ;;
esac
"${k[@]}" get secret exibit-observer-access -o name
docker tag exibit-recovery:lab "$image"
kind load docker-image "$image" --name exibit-lab
render | "${k[@]}" apply -f -
"${k[@]}" rollout status deploy/exibit-observer --timeout=120s
