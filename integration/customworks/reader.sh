#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export KUBECONFIG="$PWD/.local/kubeconfig"
[[ "$(kubectl config current-context)" == kind-exhibit ]]
umask 077
../../backend/.venv/bin/python - <<'PY'
import subprocess, yaml
from pathlib import Path
docs = yaml.safe_load_all(Path("../../infra/rbac/rbac.yaml").read_text())
reader = [d for d in docs if d["metadata"]["name"] == "exhibit-readonly"]
assert len(reader) == 3
subprocess.run(["kubectl","apply","-f","-"], input=yaml.safe_dump_all(reader), text=True, check=True)
def get(*args):
    return subprocess.check_output(["kubectl", *args], text=True).strip()
cluster = yaml.safe_load(get("config","view","--minify","--raw"))["clusters"][0]
token = get("create","token","exhibit-readonly","--duration=24h")
config = {"apiVersion":"v1","kind":"Config","clusters":[cluster],
          "users":[{"name":"reader","user":{"token":token}}],
          "contexts":[{"name":"lab","context":{"cluster":cluster["name"],"user":"reader","namespace":"default"}}],
          "current-context":"lab"}
Path(".local/reader").write_text(yaml.safe_dump(config))
PY
export KUBECONFIG="$PWD/.local/reader"
kubectl auth can-i list pods
[[ "$(kubectl auth can-i patch deployments)" == no ]]
[[ "$(kubectl auth can-i get secrets)" == no ]]
echo "Reader verified"
