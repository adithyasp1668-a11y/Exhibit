# Exhibit lab metrics, logs, traces and alerts

Use Ubuntu with Docker Desktop, kind cluster `exibit-lab`, kubectl and Online Boutique v0.10.8 in `boutique`. This local profile operates independently of the older Helm values in the parent folder. Run from the repository root.

## Member 4 operator quick start

On the Windows host run `wsl.exe -d Ubuntu-24.04`, then `cd /mnt/d/CoderedFinal/Exhibit`. The tested host was x86-64 with Docker 29.10.2, kind 0.33.0 and kubectl 1.35.8. The running single node used about 2.9 GiB of the 7.6 GiB available to WSL during one measurement. Do not assume identical usage on another laptop. Apple Silicon has not been tested. Use the existing host for the final rehearsal.

```bash
lab=infra/monitoring/lab/lab.sh
bash "$lab" status
bash "$lab" inventory
# Run this in a dedicated terminal only if the local forwards are absent.
bash "$lab" forward
# Run in a second terminal from the repo root with the forwards active.
bash infra/monitoring/lab/lab.sh verify
```

The status and inventory commands read the two namespaces and image IDs. Verify checks the operator preflight, live Prometheus, Loki, Jaeger, alert rules, receipt history and queue status. It does not place an order. A waiting queue means delivery has yet to be acknowledged. If a service is starting, wait for load generation and recent scrapes. If a port is busy, inspect the existing forward before starting another.

For an approved pause after all orders and operations are idle, exit the port forwards with Ctrl+C, then run `bash "$lab" stop --approved-idle`. Resume with `bash "$lab" start`, run the forwards and verify again. The named container and its persistent claims are retained. A changed node IP or kubelet certificate may require the approved monitoring install below. Avoid cluster deletion because it destroys the journal.

### New host only

Install Docker with Linux containers, Compose, kind, kubectl, Python 3.12, Git, OpenSSL and Bash. Obtain the pinned source outside the repository. The bootstrap command creates a new one-node kind cluster and starts synthetic traffic, so run it only with operator approval. It refuses an existing lab. The wrapper replaces the external LoadBalancer with ClusterIP for local forwarding.

```bash
git clone --branch v0.10.8 --depth 1 https://github.com/GoogleCloudPlatform/microservices-demo.git ../boutique
bash infra/monitoring/lab/lab.sh bootstrap ../boutique --approved-new-lab
```

The wrapper runs the installers below. The released source is read from commit `bcd27649343f6282bdf18deb3c4ede339ace7e4e`. On an existing host, use `bash infra/monitoring/lab/lab.sh check-bootstrap ../boutique` for a Kubernetes client dry run of the release manifests. If an installation stops midway, inspect the completed steps and resume the appropriate installer. Do not recreate a populated cluster.

### Team handoff and demo order

1. Run verify, then check an approved healthy purchase and [one guarded F08 experiment](../../../faults/guard/README.md). Keep the operator console and answer key separate from the investigation.
2. Show the first incident and the failed ShipOrder trace. Wait for expiry and the resolved alert. Show that the payment receipt still has no confirmed shipment in the journal.
3. Give Member 3 only the [blind archive](../../../faults/rehearsal/README.md) and authenticated read tools. Keep each diagnosis independent. Use [the transaction handoff](../../../faults/guard/HANDOFF.md) to reconcile Member 2's committed events.
4. Use the [recovery sandbox](../../../faults/guard/recovery/README.md) with a **fresh eligible order** after team integration. The old rejected order predates the retained shipping inputs. It must remain blocked. Demonstrate a signed human approval, one shipping result, one original payment and idempotent replay. Until that succeeds, report isolated recovery tests separately from live recovery.

## Individual installers

1. Run `bash infra/monitoring/lab/install.sh`. It creates observability resources and enables built-in tracing on seven services. Reapply after replacing the kind node to refresh its address and public certificate. Prometheus keeps six hours or 512 MB of blocks on a 1 Gi volume.
2. Build and deploy the two instrumented lab images as shown below. This step supplies shipping server spans, checkout log correlation and connected currency conversions. It also installs the single-node [operator-only checkout journal](../../../faults/guard/README.md). No fault activates during installation.
3. Run `bash infra/monitoring/lab/forward.sh` in a dedicated terminal. Restart it after replacing a forwarded pod. Open http://127.0.0.1:9090/targets, http://127.0.0.1:8080, http://127.0.0.1:3100/ready and http://127.0.0.1:16686.
4. Allow at least two scrapes and a checkout during the last two minutes. Run `python3 infra/monitoring/lab/verify.py` from a second terminal. Repeat after load generation warms up if a percentile is unavailable.

## Alertmanager handoff for Member 2

The installer uses Docker, kind, OpenSSL and the repository's `backend/app` Python source. It builds a local receiver, generates a bearer token once in the `lab-alert-token` Kubernetes Secret and rolls out the rules. The receiver shares a pod with Alertmanager and listens on loopback only. The build omits developer databases and .env files. Rerun the installer when the backend changes. Restart the forwards after a rollout.

| Local URL | Use |
| --- | --- |
| http://127.0.0.1:9090/alerts | Inspect pending and firing rules |
| http://127.0.0.1:9093 | View Alertmanager groups |
| http://127.0.0.1:9093/api/v2/alerts | Read active alerts with `ALERTMANAGER_URL=http://127.0.0.1:9093` |
| http://127.0.0.1:18000/deliveries | Inspect the newest 100 distinct webhook receipts |
| http://127.0.0.1:18000/api/incidents | Read the isolated lab incidents |

Keep all forwards private. Anyone who can reach the Alertmanager API can submit alerts. Only the local webhook requires a bearer token. This single-node profile assumes trusted lab workloads.

The lab adapter accepts `POST /api/v1/alerts/webhook` and returns 202 after saving the allowlisted receipt and calling the existing backend handler for `/api/alerts/alertmanager`. It stores firing and resolved events separately using environment, fingerprint, start time and status. A firing notification can open an incident. A resolved notification never closes an incident or runs recovery. An all-zero year-one end timestamp on a firing alert is Alertmanager's unset value. Use the resolved event for the actual end time.

Lab incidents and receipts use separate SQLite files on the lab-alerts claim. They survive pod restarts and are lost on cluster deletion. The receiver imports the current handler into a separate process. It does not write to another developer's database, start an AI investigation or expose the backend's action routes. When Member 2 deploys the shared authenticated receiver, switch the webhook URL and credentials to that protected service and verify its 202 response and case ID before retiring the adapter.

### Verification

Run from Ubuntu with the forwards active and allow two rule evaluations after startup.

```bash
python3 infra/monitoring/lab/verify_alerts.py
kubectl --context kind-exibit-lab -n observability exec -i deploy/lab-prometheus -- promtool test rules /dev/stdin < infra/monitoring/lab/alerts/rules.test.yml
python3 infra/monitoring/lab/verify_alerts.py --probe
```

The first command is read-only. The second checks the first observed ShipOrder error, expiration, namespace isolation and a short restart using offline rule inputs. The last command creates one unique zero-replica deployment in boutique. It checks the active fingerprint, the authenticated webhook and a 401 response without credentials. It removes that deployment, waits for resolution and checks that only one lab incident remains open. This takes about a minute and leaves a clearly named probe in history.

### Initial lab thresholds

| Signal | Trigger |
| --- | --- |
| Deployment unavailable | Zero available replicas for 20s, including intentional scale-to-zero |
| Pod restarts | At least one restart detected in 5m |
| Checkout latency | PlaceOrder server p95 above 2s over 2m, sustained for 30s |
| Service errors | Server error rate above 5% over 2m, sustained for 20s |
| Shipping call failure | Checkout observed a ShipOrder client error within 1m |
| Monitoring gap | A configured scrape target is down for 30s |

These thresholds are for a single laptop. Confirm them against the demo traffic before judging. An RPC failure alone cannot establish whether a payment succeeded or an order needs recovery. Separate alerts can represent the same outage. The lab handler deduplicates repeated firings for one fingerprint and start time. Cross-service incident correlation remains with the investigation backend.

## Jaeger handoff for Members 2 and 3

Use an existing Git clone of Online Boutique v0.10.8 or run the first command once. Adjust the path for your machine.

```bash
git clone --depth 1 --branch v0.10.8 https://github.com/GoogleCloudPlatform/microservices-demo.git ../boutique
bash infra/monitoring/lab/instrumentation/deploy.sh ../boutique
```

The script extracts a pinned Git revision to a temporary directory. It leaves the source clone untouched, tests Go packages in Docker, loads images directly into kind and updates only the lab checkout and shipping deployments. It stops on unfamiliar images. Re-run after recreating the cluster or reapplying upstream manifests. No registry push or host Go installation is required.

With the forwards running, select a check from the following commands.

```bash
# Read only, find a complete recent checkout
python3 infra/monitoring/lab/verify_traces.py
# Submit one synthetic local order and check Jaeger plus Loki
python3 infra/monitoring/lab/verify_traces.py --checkout
# Inspect an existing successful checkout by its 32-character trace ID
python3 infra/monitoring/lab/verify_traces.py --trace-id "$TRACE_ID"
```

Open the printed link or search for service `checkoutservice` and operation `hipstershop.CheckoutService/PlaceOrder`. Expand the client and server spans for Charge and ShipOrder. The check follows explicit CHILD_OF references for PlaceOrder, Charge, GetQuote, ShipOrder, Convert and SendOrderConfirmation. The synthetic client sends a W3C traceparent and does not export its own span, so its parent ID can be absent from Jaeger. The cart calls currently have client spans only. The ad and Redis services have no native server spans in this profile. Missing spans can indicate incomplete instrumentation.

Set `JAEGER_URL=http://127.0.0.1:16686` on the forwarding host. The in-cluster endpoint is `http://jaeger.observability:16686`. Keep the unauthenticated API private. Jaeger 2.20.0 supports the team's HTTP JSON queries. Before upgrading past 2.20, migrate the backend and checks to the newer query API.

- Search with `GET /api/traces?service=checkoutservice&start=START&end=END&limit=20`. Both times are Unix microseconds.
- Retrieve one trace with `GET /api/traces/TRACE_ID`. Resolve each span's processID in processes to find the service name. Durations are microseconds.
- In Loki use `{namespace="boutique",environment_id="exibit-lab"} |= "trace_id=TRACE_ID"` after substituting the ID. Expect PlaceOrder, PaymentReceipt, GetQuote and ShipOrder for a successful instrumented checkout. No order or payment state should be inferred from timing alone.

Jaeger keeps up to 5,000 traces in memory. Older links expire with traffic and all links expire on pod replacement. OpenTelemetry removes health checks, span events, status messages and attributes outside the configured allowlist before sending spans to Jaeger and the metrics connectors. This profile is for synthetic orders only.

## Queries for the investigation package

Use HTTP GET /api/v1/query or /api/v1/query_range on port 9090. Forward privately on the consuming host. Scope to the current lab. For requests use server spans to avoid counting both sides of one RPC.

- Requests per second: `sum by(service) (rate(exibit_requests_total{span_kind="SPAN_KIND_SERVER"}[2m]))`
- Error rate in requests per second: `sum by(service) (rate(exibit_requests_total{span_kind="SPAN_KIND_SERVER",outcome="ERROR"}[2m]))`
- Shipping p95 observed by checkout, in seconds: `histogram_quantile(0.95,sum by(le)(rate(exibit_request_duration_seconds_bucket{service="checkoutservice",span_kind="SPAN_KIND_CLIENT",operation="hipstershop.ShippingService/ShipOrder"}[2m])))`
- Unavailable replicas: `kube_deployment_spec_replicas{namespace="boutique"} - kube_deployment_status_replicas_available{namespace="boutique"}`

Outcome is the OpenTelemetry status (ERROR, OK or UNSET). UNSET is not proof of payment. No error series means no matching observations. Inspect target freshness and request volume before interpreting absence. Client spans measure the caller's view. Use a durable order ledger for recovery decisions. Operational counters reset on collector restart.

The lab scrapes the single node’s cAdvisor endpoint with its public TLS certificate and get access to nodes/metrics only. kube-state-metrics can list and watch pods and deployments only in boutique. Avoid unrestricted ingestion of stock payment logs, which contain synthetic card details. Redact before log export.

## Loki handoff for Members 2 and 3

Use `LOKI_URL=http://127.0.0.1:3100` from the machine with the active forward. This single-tenant lab has no built-in Loki login. Keep the port on loopback and use a protected tunnel from another host. The Loki pod keeps data on a 1 Gi local claim with a 24-hour retention policy. Deleting the kind cluster destroys its local storage.

Alloy follows the Kubernetes log API for frontend, checkoutservice, paymentservice and shippingservice in boutique. The namespace Role permits reading pods and logs. Discovery selects these four applications. Only recognized operations, normalized results, severity, bounded HTTP numbers and validated identifiers reach Loki. Unknown info lines and malformed JSON are dropped. Unrecognized warnings and errors retain severity as an Application event. Original application logs remain sensitive. A direct pod-log fallback would bypass Alloy. Keep that path out of model input unless independently sanitized.

Query `GET /loki/api/v1/query_range` with URL-encoded query, start and end in Unix nanoseconds, limit and direction. Each stream has labels and timestamped logfmt lines. Use the Loki timestamp for observed_at. The labels app and service refer to the same Kubernetes app. Identifiers stay in the line. Examples for a five-minute window follow.

- Checkout HTTP results — `{namespace="boutique",app="frontend"} | logfmt | operation="CheckoutHTTP"`
- Payment acknowledgements — `{app="checkoutservice"} | logfmt | operation="PaymentReceipt"`
- Shipment calls — `{app="shippingservice"} | logfmt | operation="ShipOrder"`
- Error events — `{namespace="boutique",severity="error"}`

Run `python3 infra/monitoring/lab/verify_logs.py` after checkout traffic. Add `--request-id UUID` with the frontend request ID shown on a successful confirmation page within five minutes. The check reads up to 1,000 recent events per app, checks field formats and requires the requested frontend record when supplied.

The upstream request ID identifies one HTTP request. Native payment references are distinct from Exhibit transaction IDs. The collector preserves trace_id and transaction_id only when the application emits those structured fields. Never join requests by timestamp alone. A completed ShipOrder log is emitted on function exit and cannot prove that a shipment exists. Use the transaction journal for recovery decisions.
