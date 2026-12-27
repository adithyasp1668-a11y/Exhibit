# Exhibit
 
[Local demo setup and verification](docs/LOCAL_DEMO.md) · [Measured results and limitations](docs/LIVE_CHECK.md)

**Inspect the evidence behind each diagnosis and review the proposed response.**
 
Exhibit is a Gemini-powered incident investigation tool for cloud-native systems. You give it one alert. It returns a ranked list of likely root causes, with references to saved telemetry. Uncited claims remain hypotheses. Reviewers can inspect grouped logs, metric samples, spans, Kubernetes events and changes. A citation identifies a record without establishing causation. An engineer reviews the diagnosis and accepts, corrects or rejects it. Remediation requires explicit approval.
 
> Built by **Team Telepath** (BMS Institute of Technology and Management) for **CODERED'26, NTT DATA Track B, PS 02: AI Incident Investigation for Cloud-Native Systems** (Niveus Solutions / NTT DATA Google Cloud Business Unit).
 
---
 
## Table of contents
 
1. [The problem](#the-problem)
2. [What Exhibit does](#what-exhibit-does)
3. [How it maps to the problem statement](#how-it-maps-to-the-problem-statement)
4. [Key features](#key-features)
5. [System architecture](#system-architecture)
6. [Investigation workflow](#investigation-workflow)
7. [Where Gemini is used](#where-gemini-is-used)
8. [Tech stack](#tech-stack)
9. [Repository structure](#repository-structure)
10. [Prerequisites](#prerequisites)
11. [Setup and running locally](#setup-and-running-locally)
12. [Fault scenarios](#fault-scenarios)
13. [Evaluation and baseline](#evaluation-and-baseline)
14. [Results](#results)
15. [API reference](#api-reference)
16. [Frontend](#frontend)
17. [Safety, security and data handling](#safety-security-and-data-handling)
18. [Handling failures](#handling-failures)
19. [Data provenance](#data-provenance)
20. [Limitations and known failures](#limitations-and-known-failures)
21. [Roadmap](#roadmap)
22. [Team](#team)
23. [Acknowledgements and references](#acknowledgements-and-references)
24. [License](#license)
 
---
 
## The problem
 
During an incident, an on-call engineer switches between dashboards, logs, traces and runbooks while an alert storm hides the fault that started it. A slow backend makes every upstream service look broken. A crashed pod shows up first as errors in a different service. The hard part is rarely fixing the fault. It is **finding the cause** and being confident it is the right one.
 
Generic "chat with your logs" tools make this worse in one important way: they give confident answers with no proof, and they cannot tell a guess from a fact.
 
**Target user:** an on-call engineer or SRE responding to a latency or error-rate alert on a microservices application.
**Bottleneck we improve:** the step from *"an alert fired"* to *"we know which service broke and why"*.
**Measurable outcome:** root-cause accuracy (top-1 / top-3) and time to a correct diagnosis, compared with a baseline on the same faults.
 
## What Exhibit does
 
```
One alert in  ──►  Exhibit collects only the telemetry it needs
               ──►  Gemini ranks the top 3 likely causes, each with a confidence
               ──►  Claims show cited exhibits or remain hypotheses
               ──►  Unsupported claims are labelled as hypotheses, never as facts
               ──►  Engineer accepts, corrects or rejects
               ──►  Any proposed fix runs as a dry run first, then needs explicit approval
```
 
## How it maps to the problem statement
 
| PS requirement | How Exhibit meets it |
|---|---|
| A working, bounded investigation | Root-cause localization on Online Boutique (microservices) running on a local kind cluster, with faults injected reproducibly via Chaos Mesh and our own scripts |
| Gemini inside the product | Gemini drives the investigation through function calling, ranks causes and writes structured output. It is not used only as a coding assistant |
| Evidence that can be checked | The proof linker checks exhibit IDs. Claims without valid references are marked as hypotheses. Reviewers assess whether the cited records support the claim. |
| Human control over changes | Users submit alerts, inspect evidence, and confirm, correct or reject diagnoses. Proposed actions are dry-run first and need explicit approval. Users can block any action |
| Repeatable, comparable evaluation | `evaluate.py` runs every documented scenario against Exhibit and a named baseline using the same scenarios but different telemetry inputs. The raw-log baseline cannot inspect the other sources. |
| Chosen direction | **Root-cause localization** (direction 01), with change-awareness (recent rollouts and config changes) used as evidence |
 
## Key features
 
- **Ranked causes:** the top 3 likely root causes, each with a faulty service, a cause type and a confidence score.
- **Exhibits:** each piece of evidence gets an ID (`Exhibit A · LOG-17`, `Exhibit B · TRACE-4`). Clicking an exhibit opens the real log lines, metric graph, trace waterfall or event.
- **Guess vs proven:** a claim is shown as **supported** only if it cites at least one verified exhibit. Otherwise it is shown as a **hypothesis**. Remaining unknowns are listed explicitly.
- **Selective data collection:** Gemini requests telemetry through tools (metrics, traces, logs, events, recent changes) for a specific service and time window, instead of receiving raw dumps.
- **Retry when proof is missing:** if confidence is low or evidence is missing, Exhibit fetches more data, up to N attempts. Each attempt is logged.
- **Human review:** accept / correct / reject the diagnosis, with a reason. Every decision goes in an audit log.
- **Guarded actions:** a proposed remediation (e.g. `kubectl rollout undo`) is shown as a server-side dry run first, then **Approve** or **Block**. On the simulator, a trial run on a copy of the cluster predicts whether the command helps. Approving against a failed trial run needs a reason. The default access is read-only.
- **Verified recovery:** after a fix ran on the simulator, Exhibit keeps checking the service for five minutes. It then marks it as recovered, or warns as soon as the problem comes back. Where it cannot measure, a reviewer confirms by hand, with a note saying how they know.
- **Case file:** each incident produces a case file with the alert, ranked causes, exhibits, investigation history, timeline, reviewer decisions, and time / token / cost metrics.
- **Built-in evaluation:** one script reruns every fault scenario and compares Exhibit with the baseline.
 
## System architecture
 
```
┌──────────────────────┐     ┌─────────────────────────────┐     ┌──────────────────────────┐
│  ALERT + REVIEW UI   │     │        ORCHESTRATOR         │     │        GEMINI API        │
│  (Next.js + React)   │◄───►│        (FastAPI)            │◄───►│                          │
│                      │     │                             │     │  • read the alert        │
│  • submit an alert   │     │  • investigation loop       │     │  • choose tools to call  │
│  • follow the        │     │  • tool executors           │     │  • rank likely causes    │
│    investigation     │     │  • proof linker             │     │  • cite exhibits         │
│  • inspect exhibits  │     │  • retry / backoff          │     │  • write the timeline    │
│  • accept/fix/reject │     │  • metrics: time, tokens,   │     └──────────────────────────┘
│  • approve / block   │     │    cost                     │
└──────────────────────┘     │  • case store (SQLite)      │
                             └──────────────┬──────────────┘
                                            │ read-only queries
                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────────┐
│                     TEST CLUSTER (kind) - we break it on purpose                           │
│                                                                                            │
│   Online Boutique (≈11 microservices) + load generator                                     │
│   Prometheus (metrics) · Jaeger via OpenTelemetry Collector (traces) · Loki (logs)        │
│   Kubernetes API (events, rollout history)                                                 │
│   Chaos Mesh + fault scripts (fault injection)                                             │
│                                                                                            │
│   read-only by default · least privilege · keys kept server-side · our own test data only │
└────────────────────────────────────────────────────────────────────────────────────────────┘
```
 
### Components
 
| Component | Responsibility |
|---|---|
| **Review UI** | Alert submission, live investigation view, exhibit viewer, review and approval controls, evaluation dashboard |
| **Orchestrator** | Runs the Gemini tool-calling loop, executes tools, enforces limits (max tool calls, max retries, context budget), stores case files |
| **Tool executors** | Thin, read-only clients for Prometheus, Jaeger, Loki and the Kubernetes API. Each returns a **compact summary** plus exhibit IDs, never raw dumps |
| **Proof linker** | Validates every exhibit ID that Gemini cites. Downgrades unsupported claims to hypotheses and records the evidence chain |
| **Action gate** | Turns proposed actions into server-side dry runs. Executes only after explicit approval with a separate, scoped service account |
| **Fault runner** | Applies and removes Chaos Mesh experiments and scripted faults, and records the ground truth |
| **Evaluator** | Runs each scenario end to end for Exhibit and the baseline, then writes results to CSV/JSON |
 
## Investigation workflow
 
```
1 ALERT        2 COLLECT          3 INVESTIGATE        4 PROOF             5 REVIEW            6 ACT + SCORE
An alert   ─►  Pull only the  ─►  Gemini ranks the ─►  Proof linker    ─►  Engineer        ─►  Approve or block
comes in       data needed:       top 3 causes with    checks every        accepts, fixes      any change; compare
(service,      metrics, traces,   confidence           cited exhibit;      or rejects          with the baseline
 time)         logs, events,                           unknowns listed
               recent changes
                    ▲                                        │
                    └──── not enough proof: pull more data, retry (attempt n of N) ◄──┘
```
 
1. **Alert:** received from an Alertmanager webhook or submitted in the UI. It carries the service, the metric, the threshold and the firing time.
2. **Collect:** Gemini calls tools scoped to a time window around the alert (default: 15 minutes before to 5 minutes after).
3. **Investigate:** Gemini returns structured JSON with ranked causes, confidences, claims, cited exhibit IDs and unknowns.
4. **Proof:** the proof linker checks the citations. If the top cause is unsupported or the confidence is below the threshold, the loop requests more data (bounded).
5. **Review:** the engineer inspects the exhibits and records a decision.
6. **Act + score:** any proposed action is dry-run first, then approved or blocked. In evaluation mode, the result is scored against the known injected fault.
 
## Where Gemini is used
 
| Feature | Gemini capability | Model |
|---|---|---|
| Investigation planning (what to fetch next) | Function calling | `GEMINI_MODEL` (a current Gemini Flash model) |
| Root-cause ranking and claims | Structured output (JSON response schema) | `GEMINI_MODEL` |
| Incident timeline and case-file summary | Text generation, grounded in exhibits | `GEMINI_MODEL` |
| Proposed remediation (execution requires a passing dry run and approval) | Structured output | `GEMINI_MODEL` |
| Baseline | One plain prompt with raw logs, no tools | Same requested model, narrower inputs |
 
> The model is configurable through `GEMINI_MODEL` in `.env`. Before development and before the final sprint, check the current model names, availability and free-tier rate limits in the [Gemini API docs](https://ai.google.dev/gemini-api/docs), as the PS requires. Record the exact model used for each reported result.
 
### Tools exposed to Gemini
 
| Tool | Source | Returns |
|---|---|---|
| `get_metrics(service, metric, start, end)` | Prometheus | Summary (baseline vs anomaly window, peak, change point) + `MET-n` exhibit |
| `get_traces(service, start, end, limit)` | Jaeger | Slowest and failing spans, critical path + `TRACE-n` exhibits |
| `get_logs(service, start, end, level)` | Loki (fallback: Kubernetes pod logs) | Deduplicated error lines with counts + `LOG-n` exhibits |
| `get_k8s_events(namespace, start, end)` | Kubernetes API | Restarts, OOMKills, probe failures, scheduling events + `EVT-n` exhibits |
| `get_recent_changes(namespace, start, end)` | Kubernetes rollout history | Deployments and changed env / config + `CHG-n` exhibits |
| `get_service_graph()` | Jaeger dependencies | Caller → callee edges, used to trace how a fault spreads |
 
### Output schema (simplified)
 
```json
{
  "causes": [
    {
      "rank": 1,
      "service": "productcatalogservice",
      "cause_type": "latency",
      "summary": "Injected network delay on productcatalogservice slows frontend requests",
      "confidence": 0.86,
      "claims": [
        { "text": "p95 latency of productcatalogservice rose from 40ms to 840ms at 14:02", "exhibits": ["MET-3"] },
        { "text": "Frontend spans spend most of their time waiting on ListProducts", "exhibits": ["TRACE-2"] }
      ]
    }
  ],
  "unknowns": ["No logs explain why the delay started"],
  "proposed_action": { "description": "No safe automatic action; remove the network fault", "command": null }
}
```
 
## Tech stack
 
| Layer | Technology |
|---|---|
| AI | Gemini API with the `google-genai` Python SDK (function calling, JSON response schema). Google ADK is optional |
| Target application | [Online Boutique](https://github.com/GoogleCloudPlatform/microservices-demo) on [kind](https://kind.sigs.k8s.io/) |
| Telemetry | Prometheus (kube-prometheus-stack), OpenTelemetry Collector, Jaeger, Loki + Promtail |
| Fault injection | [Chaos Mesh](https://chaos-mesh.org/) plus our own scripts for configuration faults |
| Backend | Python 3.11+, FastAPI, Kubernetes Python client, httpx, SQLite |
| Frontend | Next.js (React) |
| Evaluation | Python scenario runner, results in CSV/JSON |
| Infra | Docker, kubectl, Helm |
 
## Repository structure
 
```
exhibit/
├── README.md
├── .env.example                  # GEMINI_API_KEY, GEMINI_MODEL, endpoints, limits
├── Makefile                      # make up / down / faults / eval / ui
├── infra/
│   ├── kind-config.yaml          # local cluster definition
│   ├── online-boutique/          # manifests + tracing patch
│   ├── monitoring/               # Helm values: Prometheus, Loki, Jaeger, OTel Collector
│   ├── alerts/                   # Prometheus alert rules (latency, error rate)
│   └── rbac/                     # read-only and approval-gated service accounts
├── faults/
│   ├── chaos/                    # Chaos Mesh experiments (NetworkChaos, PodChaos, StressChaos)
│   ├── scripts/                  # scripted faults (e.g. bad config via kubectl set env)
│   └── scenarios/                # scenario definitions with the known cause (answer key)
├── backend/
│   ├── app/
│   │   ├── main.py               # entry point for uvicorn
│   │   ├── factory.py            # builds the app and the services it owns
│   │   ├── api/                  # routes: system, alerts, incidents, fixes, actions, transactions, evaluation
│   │   ├── services/             # copilot, service health, evaluation results
│   │   ├── cases.py              # incident lifecycle, review and approval rules
│   │   ├── orchestrator.py       # Gemini tool-calling investigation loop
│   │   ├── gemini_client.py      # SDK wrapper, retries, backoff, token accounting
│   │   ├── tools/                # prometheus.py, jaeger.py, logs.py, k8s.py, changes.py
│   │   ├── proof_linker.py       # validates citations, labels hypotheses
│   │   ├── action_gate.py        # dry run, approval, block, audit
│   │   ├── simulation.py         # tries commands on copies of the simulated cluster
│   │   ├── comparison.py         # picks the fixes worth trying and ranks them
│   │   ├── recovery.py           # fresh readings after an approved action
│   │   ├── watch.py              # keeps checking for a few minutes after a fix
│   │   ├── impact.py             # failed requests during an incident
│   │   ├── incomplete.py         # steps that were started but never finished
│   │   ├── schemas.py            # Pydantic models + Gemini response schema
│   │   ├── store.py              # reads and writes case files, evidence, audit and transactions
│   │   └── db.py                 # SQLite tables and connections (SQLAlchemy)
│   └── requirements.txt
├── baseline/
│   └── raw_log_prompt.py         # single raw-log Gemini prompt baseline
├── eval/
│   ├── evaluate.py               # runs every scenario for Exhibit + baseline
│   └── results/                  # CSV/JSON outputs, one folder per run
└── frontend/
    ├── src/
    │   ├── api.js                # one place for backend calls
    │   ├── app/                  # Next.js App Router: Inbox, Investigation, Evaluation
    │   ├── components/           # ExhibitViewer, CauseCard, InvestigationLog, Timeline, ReviewBar, ActionGate, charts
    │   └── lib/                  # formatting, exhibit letters, shared constants
    └── package.json
```
 
## Choose a setup

For the hackathon, follow the [Windows simulator guide](docs/LOCAL_DEMO.md). Each laptop runs its own simulator, backend, database and frontend. You can inspect the archived evaluation without a Gemini request. New AI investigations need a private backend key and available quota.

The instructions below describe the separate Kubernetes deployment. Use a team-owned test cluster and verify scoped permissions before running any action.

## Prerequisites
 
- Linux, macOS or Windows (WSL2)
- **16 GB RAM recommended** (8 GB works with the load generator scaled down and Loki disabled)
- Docker, [kind](https://kind.sigs.k8s.io/docs/user/quick-start/), kubectl, Helm 3
- Python 3.11+ and Node.js 20+
- A Gemini API key from [Google AI Studio](https://aistudio.google.com/) (free tier)
 
## Setup and running locally
 
### 1. Configure environment
 
```bash
git clone <repo-url> exhibit && cd exhibit
cp .env.example .env
# edit .env: set GEMINI_API_KEY and GEMINI_MODEL
```
 
`.env.example`:
 
```dotenv
GEMINI_API_KEY=your-key-here          # never commit this
GEMINI_MODEL=gemini-3.5-flash-lite      # confirm the current model name in the Gemini docs
PROMETHEUS_URL=http://localhost:9090
JAEGER_URL=http://localhost:16686
LOKI_URL=http://localhost:3100
K8S_NAMESPACE=default
MAX_TOOL_CALLS=12
MAX_ATTEMPTS=3
CONFIDENCE_THRESHOLD=0.6
CONTEXT_BUDGET_TOKENS=30000
```
 
### 2. Create the cluster and deploy Online Boutique
 
```bash
kind create cluster --name exhibit --config infra/kind-config.yaml
 
git clone --depth 1 https://github.com/GoogleCloudPlatform/microservices-demo /tmp/ob
kubectl apply -f /tmp/ob/release/kubernetes-manifests.yaml
kubectl wait --for=condition=available deploy --all --timeout=300s
```
 
### 3. Install telemetry
 
```bash
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo add grafana https://grafana.github.io/helm-charts
helm repo add jaegertracing https://jaegertracing.github.io/helm-charts
helm repo add open-telemetry https://open-telemetry.github.io/opentelemetry-helm-charts
helm repo update
 
helm install kps prometheus-community/kube-prometheus-stack -n monitoring --create-namespace \
  -f infra/monitoring/prometheus-values.yaml
helm install jaeger jaegertracing/jaeger -n monitoring -f infra/monitoring/jaeger-values.yaml
helm install otel open-telemetry/opentelemetry-collector -n monitoring -f infra/monitoring/otel-values.yaml
helm install loki grafana/loki-stack -n monitoring -f infra/monitoring/loki-values.yaml   # optional
 
# enable tracing in Online Boutique (sets ENABLE_TRACING and COLLECTOR_SERVICE_ADDR)
kubectl apply -k infra/online-boutique/
 
# alert rules
kubectl apply -f infra/alerts/
```
 
### 4. Install Chaos Mesh
 
```bash
helm repo add chaos-mesh https://charts.chaos-mesh.org
helm install chaos-mesh chaos-mesh/chaos-mesh -n chaos-mesh --create-namespace \
  --set chaosDaemon.runtime=containerd \
  --set chaosDaemon.socketPath=/run/containerd/containerd.sock
```
 
### 5. Port-forward the data sources
 
```bash
kubectl -n monitoring port-forward svc/kps-kube-prometheus-stack-prometheus 9090 &
kubectl -n monitoring port-forward svc/jaeger-query 16686 &
kubectl -n monitoring port-forward svc/loki 3100 &
```
 
> Service names depend on chart versions. Run `kubectl -n monitoring get svc` to confirm them.
 
### 6. Run the backend
 
```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
 
### 7. Run the frontend
 
```bash
cd frontend
npm install
npm run dev            # http://localhost:3000
```
 
### 8. Inject a fault and investigate
 
```bash
kubectl apply -f faults/chaos/catalog-delay.yaml
# wait for the latency alert, or submit one from the UI, then open the incident
kubectl delete -f faults/chaos/catalog-delay.yaml
```
 
### Teardown
 
```bash
kind delete cluster --name exhibit
```
 
## Fault scenarios
 
Each scenario is a YAML file in `faults/scenarios/` that records how to inject the fault, which alert to expect, and the **known cause** used for scoring.
 
```yaml
id: S01
name: Product catalog latency
fault_type: latency
inject: faults/chaos/catalog-delay.yaml
target_service: productcatalogservice
expected_alert: FrontendHighLatency
ground_truth:
  service: productcatalogservice
  cause_type: latency
duration_seconds: 300
```
 
Example Chaos Mesh experiment:
 
```yaml
apiVersion: chaos-mesh.org/v1alpha1
kind: NetworkChaos
metadata:
  name: catalog-delay
  namespace: default
spec:
  action: delay
  mode: all
  selector:
    namespaces: [default]
    labelSelectors:
      app: productcatalogservice
  delay:
    latency: "800ms"
  duration: "5m"
```
 
### Planned scenario set
 
| Fault type | Injection | Target services (examples) | Expected signal |
|---|---|---|---|
| Slow service | Chaos Mesh `NetworkChaos` delay | productcatalogservice, currencyservice, recommendationservice | Latency spike, long trace spans |
| Crashed pod | Chaos Mesh `PodChaos` pod-kill / container-kill | cartservice, paymentservice, shippingservice | Restarts, upstream 5xx, failing spans |
| Out of memory | Chaos Mesh `StressChaos` memory or a reduced memory limit | recommendationservice, adservice | `OOMKilled` events, memory climbing, restarts |
| Bad setting | Script: `kubectl set env` with a wrong port or address | paymentservice, emailservice | Errors starting right after a rollout event |
 
Target: **at least 12 scenarios across 4 fault types**, each run several times. The PS suggests at least 10 faults across 3 types as an illustration, not a mandatory minimum.
 
## Evaluation and baseline
 
### Baseline
 
**One plain Gemini prompt with raw logs.** For each scenario, the baseline receives the alert and the raw logs from all services in the same time window, truncated to an approximate input budget, and is asked for the top 3 likely causes.
 
**Its specific limitation:** it cannot fetch metrics, traces or events, it cites no checkable evidence, and it cannot tell a guess from a fact. Both systems use the same model, faults, telemetry window and evaluation conditions.
 
### Running the evaluation
 
```bash
python eval/evaluate.py --scenarios faults/scenarios/ --runs 3 --out eval/results/
```
 
For each scenario and run, the evaluator:
 
1. Checks the cluster is healthy
2. Injects the fault and records the start time
3. Waits for the alert, or times out
4. Runs Exhibit, then the baseline, on the same alert and window
5. Removes the fault and waits for recovery
6. Scores both results against the ground truth and records everything, including failures
 
### Metrics reported
 
| Metric | Definition |
|---|---|
| Top-1 accuracy | Rank-1 cause names the correct service **and** cause type |
| Top-3 accuracy | The correct cause appears in the top 3 |
| Time to diagnosis | From alert received to final ranked result |
| Tokens per incident | Prompt + output tokens across all Gemini calls |
| Cost per incident | Tokens × current published price (free tier shown as equivalent cost) |
| Evidence-backed claims | Share of claims citing at least one verified exhibit |
| Hypothesis rate | Share of claims labelled as hypotheses |
| Tool calls / retries | Per incident, including HTTP 429 retries |
| Reviewer edits | Corrections made in the UI (where tested with users) |
| Unsafe actions blocked | Proposed actions stopped by the action gate or a reviewer |
 
## Results
 
### Historical replay of 12 synthetic incidents

[Evaluation](http://127.0.0.1:3000/evaluation) shows the [saved comparison](frontend/src/lib/archiveReplay.json) when no current benchmark is loaded. The archived first diagnosis matched both service and fault type in 12 of 12 cases. A rule using the first anomalous metric matched 8, missed 1 and abstained on 3. The rule cannot identify configuration faults. It uses the metrics selected during each investigation. This comparison measures ranking on saved evidence and leaves current accuracy and engineer time savings open.

See the [replay instructions and known miss](docs/LOCAL_DEMO.md#historical-comparison) before presenting these results.

### Single-case rehearsal · 13 December 2026

A real Gemini investigation used synthetic Online Boutique telemetry for S01. Both Exhibit and the [offline metric rule](eval/offline_compare.py) ranked productcatalogservice latency first. The rule reuses the tool results that Exhibit selected. This single tie cannot establish relative performance. No repeated raw-log benchmark is bundled.

| Measure | Observed result |
|---|---|
| Model | gemini-3.5-flash-lite |
| Investigation duration | 12.2 seconds |
| Requests and tokens | 4 requests, 9,399 tokens |
| Estimated investigation cost | USD 0.005532 excluding Copilot |
| Exhibits | 7 records opened in Chrome on desktop and mobile |

An [earlier degraded run](docs/LIVE_CHECK.md) with Jaeger unavailable ranked the wrong service first. In the later Copilot check, a log-level change was dismissed more confidently than its evidence allowed. See [verification notes](docs/DEVELOPMENT_STATUS.md) for limits and [local instructions](docs/LOCAL_DEMO.md) for reproduction.

## API reference
 
| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/alerts` | Submit an alert (or receive one from the Alertmanager webhook) and create an incident |
| `GET` | `/api/incidents` | List incidents, newest first. Optional `status`, `service`, `severity`, `limit`, `offset` |
| `GET` | `/api/incidents/{id}` | Full case file: causes, exhibits, history, metrics |
| `GET` | `/api/incidents/{id}/audit` | Append-only audit trail of alert receipt, investigation, review and action events |
| `POST` | `/api/incidents/{id}/investigate` | Start or rerun the investigation |
| `GET` | `/api/incidents/{id}/stream` | Server-sent events: tool calls and progress, live |
| `GET` | `/api/exhibits/{exhibit_id}` | Exhibit content (log lines, metric series, trace, event) |
| `POST` | `/api/incidents/{id}/review` | `{decision: accept \| correct \| reject, reason, corrected_cause?}` |
| `POST` | `/api/incidents/{id}/actions/{action_id}/simulate` | Predict the effect of a proposed action on a copy of the simulated cluster |
| `POST` | `/api/incidents/{id}/actions/{action_id}/dry-run` | Server-side dry run of a proposed action |
| `POST` | `/api/incidents/{id}/actions/{action_id}/approve` | Execute after explicit approval (scoped account). The diagnosis must be accepted first. `{reason}` is required if the latest trial run failed |
| `POST` | `/api/incidents/{id}/actions/{action_id}/recovery` | Record a reviewer-requested simulator observation after execution |
| `POST` | `/api/incidents/{id}/actions/{action_id}/block` | Block a proposed action |
| `POST` | `/api/incidents/{id}/impact` | Count the failed requests again. The result is `impact` in the case file |
| `GET` | `/api/incidents/{id}/transactions` | Every trial run, dry run, approved command and recovery check on this incident, with its outcome |
| `GET` | `/api/transactions`, `/api/transactions/{transaction_id}` | The same for all incidents, newest first. Optional `status`, `kind`, `limit`, `offset` |
| `GET` | `/api/transactions/incomplete` | Stuck steps, commands with an unknown outcome and fixes nobody confirmed. Optional `incident_id` |
| `POST` | `/api/transactions/{transaction_id}/settle` | `{result: ran \| did_not_run \| recovered \| not_recovered, note}`: record by hand what Exhibit could not find out |
| `GET` | `/api/eval/latest` | Latest evaluation summary for the dashboard |
| `GET` | `/health`, `/ready` | The process is up; the case database also answers |
 
## Frontend
 
The review UI is a Next.js (React) app with three main views:
 
- **Inbox:** incoming alerts and incidents with their status (new, investigating, diagnosed, confirmed, rejected), status filters, search, and a **Submit alert** form with presets for each fault type. The list refreshes while an investigation is running.
- **Investigation:** the alert header with time / token / cost / attempt metrics, the live investigation log (each tool call, unavailable data sources and retry attempts), ranked causes with confidence, supported/hypothesis labels, the unknowns list, the incident timeline, and an **exhibit viewer** (log lines, metric chart with the anomaly window, trace waterfall, events, config diff). Exhibits are lettered in citation order (`Exhibit A · MET-3`). It also holds the review bar (accept / correct / reject, with a required reason) and the action gate (dry run → confirm → approve, or block with a reason), both with audit logs. **Download case file** exports the whole case as JSON.
- **Evaluation:** Exhibit vs baseline, with summary bars for every metric, a breakdown by fault type, and a per-scenario table including misses (filterable, downloadable as CSV).
 
All backend calls go through `frontend/src/api.js`.
 
## Safety, security and data handling
 
- **Human in control:** no system change happens without explicit approval. Every proposed action is dry-run first, and users can block any action.
- **Diagnoses are hypotheses** until a person confirms them. Exhibit is not presented as autonomous operations or as production-ready.
- **Least privilege:** the investigation service account can only read (pods, events, logs, deployments). Remediation uses a separate, narrowly scoped account, used only by the action gate.
- **Secrets:** API keys and kubeconfigs stay server-side in `.env` or local config. They are never committed, logged or shown in demos.
- **Redaction:** tool executors strip tokens, keys, passwords and email-like strings from telemetry before anything is sent to Gemini.
- **No confidential inputs:** free-tier Gemini requests may be used by Google to improve its products, so Exhibit only ever sends telemetry generated by our own test cluster.
- **Team-owned systems only:** fault injection and remediation run only on our local kind cluster.
 
## Handling failures
 
| Failure | Behaviour |
|---|---|
| Gemini HTTP 429 / 5xx / timeout | Bounded retries with exponential backoff and jitter (max 3), then a clear "investigation failed: API unavailable" state. The partial evidence is kept |
| Data source down (e.g. Jaeger) | The tool returns `unavailable`. Gemini is told explicitly, the gap goes in the unknowns list, and confidence is capped |
| Too much telemetry | Tools summarise, deduplicate and window the data. A hard context budget is enforced, and context size is reported per run |
| Invalid model output | Schema validation, one repair attempt, then the run fails with the raw output saved for debugging |
| Citation of a missing exhibit | The proof linker drops the citation and downgrades the claim to a hypothesis |
| Tool-call loop | Capped by `MAX_TOOL_CALLS` and `MAX_ATTEMPTS` |
 
## Data provenance
 
- All telemetry is generated by our own kind cluster running Online Boutique (Apache 2.0) under synthetic load from its built-in load generator.
- Faults are injected by us with Chaos Mesh (Apache 2.0) and our own scripts. Every scenario's ground truth is recorded at injection time.
- No employer, client or production logs are used. No proprietary datasets are used.
 
## Limitations and known failures
 
- Accuracy is measured **only on our own injected faults** on a small cluster. It says nothing about faults outside this set or about large production systems.
- Synthetic load and simplified telemetry differ from real traffic patterns.
- Cascading faults can make an upstream symptom look like the cause. We report these cases explicitly.
- LLM output is non-deterministic, so results are averaged over several runs and the variance is reported.
- Free-tier rate limits constrain how many scenarios can run back to back.
- Known failures from the final evaluation will be listed here.
 
## Roadmap
 
- [ ] Cluster + telemetry stack running end to end
- [ ] Tool executors with exhibit IDs
- [ ] Gemini investigation loop with structured output
- [ ] Proof linker and hypothesis labelling
- [ ] Review UI: inbox, investigation, exhibit viewer
- [ ] Action gate with dry run, approve / block
- [ ] 12+ scenarios across 4 fault types
- [ ] Baseline + `evaluate.py` + results table
- [ ] Demo recording (end-to-end investigation, cited evidence, approval, missing-data and API-failure handling)
- Stretch: alert grouping, evidence-backed postmortem draft, Google ADK agents
 
## Team
 
**Team Telepath**, BMS Institute of Technology and Management, Bengaluru
 
| Name | Role |
|---|---|
| Adarsh Kumar (Team Leader) | Gemini investigation loop, orchestration |
| Arnav Paniya | Cluster, telemetry stack, alerting |
| Adithya S P | Fault scenarios, evaluation, baseline |
| Deepak Kumar | Review UI (React), backend API |
 
## Acknowledgements and references
 
- [CODERED'26 PS 02: AI Incident Investigation for Cloud-Native Systems](https://www.codered26.xyz/tracks/track-1/problems/ps-2), NTT DATA Google Cloud Business Unit / Niveus Solutions
- [Gemini API documentation](https://ai.google.dev/gemini-api/docs)
- [Vertex AI generative AI documentation](https://cloud.google.com/vertex-ai/generative-ai/docs)
- [Agent Development Kit](https://google.github.io/adk-docs/)
- [Online Boutique](https://github.com/GoogleCloudPlatform/microservices-demo)
- [OpenTelemetry Demo](https://opentelemetry.io/docs/demo/)
- [Chaos Mesh](https://chaos-mesh.org/)
- [Google SRE books](https://sre.google/books/)
 
## License
 
MIT. See `LICENSE`. Third-party components keep their own licenses (Online Boutique and Chaos Mesh are Apache 2.0).
