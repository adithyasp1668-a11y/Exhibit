#!/usr/bin/env bash
# Writes infra/rbac/{readonly,remediator}.kubeconfig for the two Exhibit accounts (git-ignored, valid 24 hours).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
NS="${K8S_NAMESPACE:-default}"

kubectl apply -f rbac.yaml
server="$(kubectl config view --raw --minify -o jsonpath='{.clusters[0].cluster.server}')"
ca="$(kubectl config view --raw --minify -o jsonpath='{.clusters[0].cluster.certificate-authority-data}')"

umask 077
for role in readonly remediator; do
  token="$(kubectl -n "$NS" create token "exhibit-$role" --duration=24h)"
  cat > "$role.kubeconfig" <<EOF
apiVersion: v1
kind: Config
current-context: exhibit
clusters: [{name: exhibit, cluster: {server: "$server", certificate-authority-data: "$ca"}}]
users: [{name: exhibit-$role, user: {token: "$token"}}]
contexts: [{name: exhibit, context: {cluster: exhibit, user: exhibit-$role, namespace: $NS}}]
EOF
done

echo "Add to .env:"
echo "KUBECONFIG=$PWD/readonly.kubeconfig"
echo "REMEDIATION_KUBECONFIG=$PWD/remediator.kubeconfig"
