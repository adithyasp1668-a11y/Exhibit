#!/usr/bin/env bash
# Single-node Member 4 lab. No delete or reset command.
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"
caller=$PWD
cd "$(dirname "$0")"
k=(kubectl --context kind-exibit-lab)
node=exibit-lab-control-plane
guard=../../../faults/guard
rev=bcd27649343f6282bdf18deb3c4ede339ace7e4e
node_image=kindest/node:v1.35.8@sha256:07b2536e30b803ed61d1677a79df6115f798ce64c80f9e22f6ed45afd09323c0
check_node() {
  [[ "$(docker inspect -f '{{index .Config.Labels "io.x-k8s.kind.cluster"}}' "$node")" == exibit-lab ]]
}
manifest() {
  git -C "$src" show "$rev:release/kubernetes-manifests.yaml" |
    sed 's/^  type: LoadBalancer$/  type: ClusterIP/'
}
case "${1:-status}" in
  status)
    uname -sm
    free -h
    df -h /
    docker version --format '{{.Server.Version}}'
    kind version
    kubectl version --client
    check_node
    docker stats "$node" --no-stream --format '{{.Name}} {{.CPUPerc}} {{.MemUsage}}'
    for ns in boutique observability; do
      "${k[@]}" -n "$ns" get deploy
    done ;;
  inventory)
    check_node
    for ns in boutique observability; do
      "${k[@]}" -n "$ns" get pods -o 'custom-columns=NAME:.metadata.name,IMAGES:.status.containerStatuses[*].image,IDS:.status.containerStatuses[*].imageID'
    done ;;
  verify)
    check_node
    python3 -B "$guard/operator_cli.py" preflight
    for script in verify.py verify_logs.py verify_traces.py verify_alerts.py; do
      python3 -B "$script"
    done
    "${k[@]}" -n boutique exec deploy/exibit-journal -c sender -- python -B /app/delivery.py status ;;
  forward) check_node; exec bash forward.sh ;;
  start)
    check_node
    docker start "$node"
    for attempt in {1..30}; do
      if "${k[@]}" get node "$node" --request-timeout=4s >/dev/null 2>&1; then break; fi
      sleep 2
    done
    "${k[@]}" wait --for=condition=Ready "node/$node" --timeout=180s
    for ns in boutique observability; do
      "${k[@]}" -n "$ns" rollout status deployment --timeout=180s
    done ;;
  stop)
    check_node
    # Use only after the operator confirms no experiment or recovery is in progress.
    [[ "${2:-}" == --approved-idle ]] || { echo 'Confirm idle lab with --approved-idle' >&2; exit 2; }
    docker stop --time 60 "$node" ;;
  bootstrap|check-bootstrap)
    src=${2:?Pass a path to the Boutique clone}
    [[ "$src" == /* ]] || src="$caller/$src"
    src=$(realpath "$src")
    git -C "$src" cat-file -e "$rev:release/kubernetes-manifests.yaml"
    if [[ "$1" == check-bootstrap ]]; then
      manifest | "${k[@]}" -n boutique apply --dry-run=client -f -
      exit
    fi
    [[ "${3:-}" == --approved-new-lab ]] || { echo 'Requires --approved-new-lab' >&2; exit 2; }
    clusters=$(kind get clusters)
    if grep -qx exibit-lab <<<"$clusters" || docker inspect "$node" >/dev/null 2>&1; then
      echo "Existing lab detected. Use status, start or forward." >&2
      exit 1
    fi
    # Keep the user's current kubectl context when kind creates the new cluster.
    prior=$(kubectl config current-context 2>/dev/null || true)
    kind create cluster --name exibit-lab --image "$node_image" --wait 180s
    if [[ -n "$prior" ]]; then kubectl config use-context "$prior"; fi
    check_node
    "${k[@]}" create namespace boutique
    manifest | "${k[@]}" -n boutique apply -f -
    "${k[@]}" -n boutique rollout status deployment --timeout=600s
    bash install.sh
    bash instrumentation/deploy.sh "$src"
    echo 'Lab installed. Run forward in one terminal, then verify in another.' ;;
  *) echo 'Use status, inventory, verify, forward, start, stop, check-bootstrap or bootstrap' >&2; exit 2 ;;
esac
