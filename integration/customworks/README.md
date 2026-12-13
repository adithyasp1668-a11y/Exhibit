# Isolated CustomWorks catalogue

Run from Exhibit on Apple Silicon with Colima, Docker, standalone Compose, Git, Python 3 and npm. Use a local CustomWorks repository containing commit a38bf7aae3591c281b5a23caf97e2c5c1e02d7a9. The preparation script reads that commit with git archive. It writes only under Exhibit's ignored .local directory. Keep lab.env private.

```sh
colima start --profile exhibit --activate=false --cpu 3 --memory 4 --disk 20
python3 integration/customworks/prepare.py /path/to/CustomWorks
npm --prefix integration/customworks/.local/a38bf7aae3591c281b5a23caf97e2c5c1e02d7a9 ci --omit=dev --ignore-scripts --no-audit --no-fund --os=linux --cpu=arm64
lab() {
  env DOCKER_CONTEXT=colima-exhibit docker-compose --env-file integration/customworks/.local/lab.env -f integration/customworks/compose.yaml "$@"
}
lab up -d --wait --wait-timeout 70
lab ps
lab exec -T api node -e 'require("./jobs/reconcilePayments").reconcilePendingPayments().then(ok=>{console.log("reconciliation",ok);process.exit(ok?0:1)})'
lab exec -T api node -e 'fetch("http://127.0.0.1:4000/api/products/public").then(async r=>{const {products:p}=await r.json(); if(r.status!==200||p.length!==1||p[0].id!=="cw-demo"||p[0].name!=="Exhibit test mug"||Number(p[0].price)!==250||p[0].stock!==12)throw Error("catalog mismatch"); console.log(r.status,"catalogue verified")})'
```

The Express backend runs in test mode with a read-only mount. PostgreSQL stores one synthetic product in memory. Both containers use an internal network with no published ports. Only the public catalogue route is covered. No production data, payments, real customer traffic or Exhibit telemetry collection are involved.

The reconciliation check runs the same job that fires every five minutes. The lab schema prevents order inserts, so this checks the database query without processing payments.

To stop the lab and discard the temporary database, run these in the same shell.

```sh
lab down
colima stop --profile exhibit
```

## Owner review

After genuine Exhibit case JSON files exist, export the full set to a fresh filename. Keep the original files to check each cited exhibit. The summary is a pointer. Read the underlying evidence before judging support. Preserve all rows and record a verdict of supported, contradicted or insufficient plus a reason for each. Cases without claims need separate reporting.

```sh
python3 -m eval.claim_review eval/review-local/batch.csv /path/to/runs/*-exhibit.json
python3 -m eval.claim_review eval/review-local/batch.csv --score
```

The percentage covers all claims in the supplied sheet. It measures owner assessment. Independent validation would require a separate reviewer.

## Kubernetes telemetry on Apple Silicon

After prepare.py and npm ci above, run `bash integration/customworks/cluster.sh` from Exhibit with the dedicated Colima VM running. Run `bash integration/customworks/connect.sh` for the read-only view at http://127.0.0.1:18000 and Grafana at http://127.0.0.1:13000. Reconnect after a pod replacement or when the 24-hour reader expires. The admin configuration stays in .local. Do not publish these local ports. The collector uses a local self-signed kubelet endpoint. Kubernetes networking is separate from the Compose internal network and does not enforce an outbound traffic ban.

A probe calls the test catalogue every five seconds. An external Node preload measures the HTTP request. It emits only route, status, timing and trace metadata. There are no database spans or production requests. CPU and memory cover the API container. Prometheus, Jaeger and Loki storage is ephemeral. The viewer calls Exhibit's health and evidence tools. It does not run automatic incident creation, Gemini or remediation.

Stop the probe with `KUBECONFIG="$PWD/integration/customworks/.local/kubeconfig" kubectl scale deployment/catalog-probe --replicas=0`. Restore it with replicas=1. Stopping Colima also stops the Compose lab.
