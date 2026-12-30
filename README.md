<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="frontend/public/brand/lockup-dark.png" />
    <source media="(prefers-color-scheme: light)" srcset="frontend/public/brand/lockup.png" />
    <img src="frontend/public/brand/lockup.png" alt="Exhibit" width="280" />
  </picture>
</p>

<p align="center">
  <strong>Trace the fault. Prove the fix.</strong><br />
  Evidence-backed incident investigation, Fault DNA root-cause analysis, and recovery within limits you set for distributed systems.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/License-MIT-191919?style=flat-square&labelColor=0e0e11&color=ff3b00" alt="MIT License" />
  <img src="https://img.shields.io/badge/Next.js-16-0e0e11?style=flat-square&logo=nextdotjs&logoColor=white" alt="Next.js 16" />
  <img src="https://img.shields.io/badge/FastAPI-Backend-0e0e11?style=flat-square&logo=fastapi&logoColor=2dd4bf" alt="FastAPI" />
  <img src="https://img.shields.io/badge/Gemini-ADK-0e0e11?style=flat-square&logo=googlegemini&logoColor=ff845c" alt="Google Gemini" />
  <img src="https://img.shields.io/badge/Kubernetes-kind-0e0e11?style=flat-square&logo=kubernetes&logoColor=326ce5" alt="Kubernetes" />
</p>

Exhibit helps engineering teams investigate production outages without black-box guesses or unsafe automation. When an alert fires, Exhibit correlates **metrics, logs, distributed traces, and Kubernetes changes**, uses **Gemini or OpenAI** to rank candidate root causes, anchors every claim to retained telemetry evidence, and checks every remediation with a dry run. A reviewer approves each fix, or you turn on [automatic fixes](#automatic-fixes): Exhibit then deploys a proven fix by itself and **hands every unclear case to a person**.

Built in Bengaluru by **Team Telepath**.

---

## Connect a backend to Exhibit

Create a workspace key in **Data sources → API keys** and save it as `EXHIBIT_API_KEY` in the connected service’s server-side environment. Its backend or monitoring worker must send the data. For example, a Node.js monitoring job can call this function with its measured request rate, error percentage and p95 latency. Use `null` for a missing measurement.

```js
async function sendMetrics(requestsPerSecond, errorPercent, p95Ms) {
  const key = process.env.EXHIBIT_API_KEY;
  if (!key) throw new Error("Set EXHIBIT_API_KEY in the backend environment");

  const response = await fetch("https://exhibit-duaj.onrender.com/api/v2/service-snapshots", {
    method: "POST",
    redirect: "error",
    signal: AbortSignal.timeout(10000),
    headers: { Authorization: `Bearer ${key}`, "Content-Type": "application/json" },
    body: JSON.stringify({
      sampled_at: new Date().toISOString(),
      services: [{
        service: "customworks",
        requests_per_second: requestsPerSecond,
        error_percent: errorPercent,
        p95_ms: p95Ms,
      }],
    }),
  });
  if (response.status !== 202) throw new Error(`Exhibit returned HTTP ${response.status}`);
}
```

For self-hosted Exhibit, use your backend origin in the URL. After an accepted snapshot, check **Data sources → Connected services**. Send workflow events to `POST /api/v2/events` using the same key. Logs and traces require configured telemetry sources. See the [V2 API contract](docs/contracts/v2.md).

## Tech Stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | ![Next.js](https://img.shields.io/badge/Next.js-0e0e11?style=for-the-badge&logo=nextdotjs&logoColor=white) ![React](https://img.shields.io/badge/React_19-0e0e11?style=for-the-badge&logo=react&logoColor=61dafb) ![TypeScript](https://img.shields.io/badge/TypeScript-0e0e11?style=for-the-badge&logo=typescript&logoColor=3178c6) ![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS_v4-0e0e11?style=for-the-badge&logo=tailwindcss&logoColor=38bdf8) ![Motion](https://img.shields.io/badge/Motion-0e0e11?style=for-the-badge&logo=framer&logoColor=white) |
| **Backend & Storage** | ![Python](https://img.shields.io/badge/Python_3.12-0e0e11?style=for-the-badge&logo=python&logoColor=ffd43b) ![FastAPI](https://img.shields.io/badge/FastAPI-0e0e11?style=for-the-badge&logo=fastapi&logoColor=2dd4bf) ![SQLite](https://img.shields.io/badge/SQLite-0e0e11?style=for-the-badge&logo=sqlite&logoColor=60a5fa) ![pytest](https://img.shields.io/badge/pytest-0e0e11?style=for-the-badge&logo=pytest&logoColor=0a9edc) |
| **AI & Investigation** | ![Google Gemini](https://img.shields.io/badge/Google_Gemini-0e0e11?style=for-the-badge&logo=googlegemini&logoColor=ff845c) ![Pydantic](https://img.shields.io/badge/Pydantic-0e0e11?style=for-the-badge&logo=pydantic&logoColor=e92063) ![Fault DNA](https://img.shields.io/badge/Fault_DNA_%C2%B7_NetworkX-ff3b00?style=for-the-badge&labelColor=0e0e11) |
| **Observability & Infra** | ![Prometheus](https://img.shields.io/badge/Prometheus-0e0e11?style=for-the-badge&logo=prometheus&logoColor=e6522c) ![Grafana Loki](https://img.shields.io/badge/Loki-0e0e11?style=for-the-badge&logo=grafana&logoColor=f46800) ![Jaeger](https://img.shields.io/badge/Jaeger-0e0e11?style=for-the-badge&logo=jaeger&logoColor=66cfe3) ![OpenTelemetry](https://img.shields.io/badge/OpenTelemetry-0e0e11?style=for-the-badge&logo=opentelemetry&logoColor=f5a800) ![Kubernetes](https://img.shields.io/badge/Kubernetes-0e0e11?style=for-the-badge&logo=kubernetes&logoColor=326ce5) ![Helm](https://img.shields.io/badge/Helm-0e0e11?style=for-the-badge&logo=helm&logoColor=white) |

---

## Table of Contents

- [Why Exhibit](#why-exhibit)
- [Architecture](#architecture)
- [Core Capabilities](#core-capabilities)
- [Repository Layout](#repository-layout)
- [Quick Start](#quick-start)
  - [Option 1: Local Development](#option-1-local-development)
  - [Option 2: Local Kubernetes Cluster (kind + Online Boutique)](#option-2-local-kubernetes-cluster-kind--online-boutique)
- [Application Routes](#application-routes)
- [Backend & Safety Model](#backend--safety-model)
- [Investigation & Fault DNA](#investigation--fault-dna)
- [Configuration](#configuration)
- [Testing & Evaluation](#testing--evaluation)
- [Documentation Index](#documentation-index)
- [Team & License](#team--license)

---

## Why Exhibit

Modern incident response breaks down in three ways:
1. **Unverified AI guesses** — LLM assistants hallucinate root causes without linking claims to actual runtime telemetry.
2. **Unsafe auto-remediation** — Blind retries and unreviewed patches can double-charge customers, double-ship orders, or widen an outage.
3. **Symptom vs. cause confusion** — Downstream config drift often surfaces as latency or 502 errors in an upstream caller.

Exhibit enforces strict engineering discipline:
- **Zero execution authority for the AI.** The model only proposes hypotheses and requests read-only observations.
- **Facts vs. hypotheses are visually separated.** Claims backed by retained artifacts are marked as verified; unsupported ideas remain clearly provisional or inconclusive.
- **Gated actions.** Every remediation passes a dry run, and then needs a reviewer (with separation of duties) or, if you turned on automatic fixes, every one of their limits. Plain rules decide that, not the model.
- **Honest failure states.** If a telemetry source or model is unavailable, Exhibit surfaces an explicit `unavailable` or `inconclusive` state rather than inventing confidence.

---

## Architecture

```mermaid
flowchart TB
    subgraph UI["Frontend · Next.js 16 (Port 3000)"]
        LP["Landing Page (/)"]
        WS["Workspace App (/overview, /incidents, /fault-dna, ...)"]
    end

    subgraph API["Backend · FastAPI + SQLite (Port 8000)"]
        ORCH["Orchestrator & Case Engine"]
        PL["Proof Linker"]
        AG["Action Gate (Dry-Run + Reviewer or Limits)"]
        AUTO["Autopilot (off by default)"]
        OD["Order DNA Bridge (order_dna.py)"]
        WATCH["Post-Fix Recovery Watch (5 min)"]
    end

    subgraph M3["Investigation (backend/intelligence/)"]
        HF["handoff.py (Frozen Snapshot Interface)"]
        ADK["engine.py (Gemini via Google ADK)"]
        DNA["dna.py (Fault DNA Evidence Matrix)"]
        RR["recovery_review.py (Transaction Reconciliation)"]
    end

    subgraph OBS["Read-Only Telemetry Sources"]
        PROM["Prometheus · Metrics"]
        LOKI["Loki · Logs"]
        JAEG["Jaeger · Traces"]
        K8S["Kubernetes · Events & Diffs"]
        SIM["Local Simulator (Port 9900)"]
    end

    LP --> WS
    WS -->|"REST + SSE"| API
    ORCH --> PL
    ORCH --> AG
    AUTO --> ORCH
    AUTO --> AG
    ORCH --> WATCH
    OD --> HF
    HF --> ADK
    ADK --> DNA
    HF --> RR
    API --> OBS
    M3 -->|"Scoped Read-Only"| OBS
```

---

## Core Capabilities

- **Public website (`/`, `/login`, `/signup`):** Landing page with sections by kind of business, sign-in for the workspace, and an access request to send by hand. Signup does not create accounts.
- **Evidence-Linked Root Cause Analysis:** Queries Prometheus, Loki, Jaeger, and Kubernetes events/diffs within scoped incident windows. Links every diagnosis claim to retained evidence IDs via `proof_linker.py`.
- **Fault DNA Matrix (`backend/intelligence/dna.py`):** Classifies observations as supporting, contradicting, neutral, or unknown; isolates distinguishing evidence pairs; and abstains when unresolved alternatives remain.
- **Approval-Gated Action Controls (`action_gate.py`):** Enforces dry-run verification, token-authenticated reviewers (`EXHIBIT_REVIEWERS`), and separation of duties (a different reviewer approves execution from the one who opened the case).
- **Automatic Fixes (`autopilot.py`):** Takes a new alert through investigation, trial run, dry run, fix and recovery check without a person. Off by default. See [Automatic fixes](#automatic-fixes).
- **Transaction Safety & Recovery Review:** Distinguishes uncertain dispatch timeouts from verified pre-dispatch rejections so operators never blindly trigger duplicate shipments or repeat charges.
- **Post-Fix Watch (`watch.py`):** Monitors affected services for five minutes after remediation before confirming recovery.
- **Built-in Simulator & Evaluation Harness:** Reproducible fault scenarios, and paired comparison against a raw-log baseline (`baseline/raw_log_prompt.py`).

---

## Repository Layout

| Directory / File | Purpose |
| --- | --- |
| `frontend/` | Next.js 16 (App Router, React 19, Tailwind v4, Motion) website, login, signup and investigation workspace |
| `backend/` | FastAPI server, SQLite persistence, tool-calling orchestrator, proof linker, action gate, recovery watcher, and pytest suite |
| `backend/intelligence/` | Investigation package: Gemini ADK engine, Fault DNA matrix, JSON schemas and recovery review |
| `backend/v2_investigation/` | Local investigation rules for V2 incidents |
| `backend/evaluation/` | Benchmarks and scoring for the investigation package |
| `simulator/` | Local cluster & telemetry simulator for running incidents offline without Kubernetes |
| `faults/` | Fault scenario definitions, Chaos Mesh manifests, guards, rehearsals, and injection scripts |
| `infra/` | `kind` cluster config, Online Boutique kustomization, Prometheus/Loki/Jaeger/OTel configs, alert rules, and RBAC helpers |
| `baseline/` | Raw-log prompt baseline used for apples-to-apples evaluation comparisons |
| `eval/` | Root evaluation scripts (`evaluate.py`, `blind.py`, `claim_review.py`, `offline_compare.py`, `replay_archive.py`) |
| `integration/` | Checkout and custom-works integration assets |
| `examples/` | Example V2 workflow files and events, with a replay script |
| `docs/` | API contracts, design system, roadmap, requirements matrix, team integration guide, and local demo docs |

---

## Quick Start

### Option 1: Local Development

Needs Python 3.12 and Node.js 22 or newer. For Windows, WSL2, V2 and start errors see [Start Exhibit](docs/STARTUP.md).

1. **Install dependencies:**
   ```bash
   python3 -m venv backend/.venv
   backend/.venv/bin/python -m pip install -r backend/requirements.txt
   npm --prefix frontend install
   ```

2. **Configure environment:**
   ```bash
   cp .env.example .env
   ```
   Set the provider keys and `EXHIBIT_REVIEWERS` on the backend (see [Configuration](#configuration)).
   When both keys are configured, select the provider on the incident report, investigation or Ask form. Each selection applies only to that request. Order investigations use the backend default. The browser receives model names and configuration status only. To check the default model using a single test prompt, run `python -m app.preflight` from `backend/`.

3. **Check the settings and start backend and frontend together:**
   ```bash
   ./run.sh
   ```
   - Backend API: **http://127.0.0.1:8000**
   - Frontend UI: **http://localhost:3000**

   Or start the frontend alone against an already-running backend:
   ```bash
   npm --prefix frontend run dev
   ```

### Option 2: Local Kubernetes Cluster (`kind` + Online Boutique)

Requires `kind`, `kubectl`, and `helm`. Follow [`infra/README.md`](infra/README.md) to create the cluster, list the faults and delete it again.

---

## Application Routes

| Route | Description |
| --- | --- |
| `/` | Public landing page |
| `/login`, `/signup` | Workspace sign-in, and an access request to send by hand |
| `/overview` | Workspace home and active incident summary |
| `/incidents` | Incident list, intake form, and case detail view |
| `/investigations` | Active and historical investigation timelines |
| `/fault-dna` | Fault DNA evidence matrix and candidate comparison |
| `/services` | Live service topology and dependency map |
| `/transactions` | Checkout journal and incomplete-order review |
| `/approvals` | Pending dry-runs, remediation approvals, and audit trail |
| `/recovery` | Post-fix monitoring and recovery verification |
| `/evaluation` | Model vs. baseline evaluation results |
| `/reports` | Retained incident reports and case exports |
| `/integrations` | Connected telemetry sources and health status |
| `/settings` | Workspace and reviewer configuration |

---

## Backend & Safety Model

Key modules inside `backend/app/`:

| Module | Responsibility |
| --- | --- |
| `main.py` | FastAPI entrypoint, CORS, route registration, and SSE streaming |
| `orchestrator.py` | Coordinates bounded read-only tool-calling investigations |
| `gemini_client.py`, `openai_client.py` | Provider selection, request handling and token accounting |
| `proof_linker.py` | Validates and links diagnosis claims to retained evidence records |
| `action_gate.py` | Enforces dry-run checks, reviewer authentication, and separation of duties |
| `autopilot.py`, `autopilot_policy.py` | Fixes clear incidents by itself, and the limits it must stay within |
| `auth.py` | Parses and validates `EXHIBIT_REVIEWERS` tokens |
| `order_dna.py` | Bridges backend case evidence to `backend/intelligence/` (`intelligence.handoff.investigate`) |
| `watch.py` | Tracks five-minute post-remediation recovery windows |
| `recovery.py` / `shipping.py` / `purchases.py` | Transaction reconciliation and safe shipment retry checks |
| `tools/` | Read-only adapters for Prometheus, Jaeger, Loki, Kubernetes, changes, and secret redaction |

---

## Investigation & Fault DNA

The Python 3.12 investigation package in `backend/intelligence/` exposes a frozen-snapshot interface imported by `backend/app/order_dna.py`:

```python
from intelligence.handoff import investigate

finding = await investigate(
    job,
    evidence,
    send_progress,
    alerts=alerts,
    limits=limits_ms,
)
```

- **Published schemas (`backend/intelligence/schemas/`):** `InvestigationInput.schema.json`, `Evidence.schema.json`, `Progress.schema.json`, `Finding.schema.json`.
- **Return states:** `provisional` (supported lead awaiting human review), `inconclusive` (provider responded without a supported lead), or `unavailable` (missing config, quota, timeout, invalid output, or provider error).
- **Recorded development benchmark** ([`docs/investigation/BENCHMARK.md`](docs/investigation/BENCHMARK.md), 7 local checkout packets on `gemini-3.5-flash-lite`):

| Method | Top-1 Faults | Supported Hits | All Checks | Errors | Engine Median | Reported Tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Single-prompt Gemini | 5/5 | 5/5 | 6/7 | 1 | 2,032 ms | 8,445 |
| Gemini with Fault DNA | 5/5 | 5/5 | 6/7 | 1 | 2,264 ms | 8,474 |
| HolmesGPT SDK 0.50.0 | 3/5 | 3/5 | 5/7 | 0 | Separate timing | Unreported |

See [`docs/investigation/README.md`](docs/investigation/README.md) for limitations, integration decisions, and verification instructions.

---

## Discover services from GitHub

Enable V2 on the backend and build the frontend with `NEXT_PUBLIC_EXHIBIT_V2=1`. Assign the operator to a V2 workspace.

For self-service access, register a public GitHub App that customers can install. Grant repository **Contents: Read-only** and keep GitHub’s required Metadata access. Disable webhooks and **Request user authorization during installation**. Set both **Setup URL** and **Callback URL** to `FRONTEND_ORIGIN/services`. Set `EXHIBIT_GITHUB_APP_SLUG`, `EXHIBIT_GITHUB_CLIENT_ID`, `EXHIBIT_GITHUB_CLIENT_SECRET` and `EXHIBIT_GITHUB_PRIVATE_KEY_FILE` on the backend. Use the path to the App’s private key outside the repository.

In Exhibit, open **Services → Connect GitHub**, choose **Only select repositories** in GitHub, and select one to four repositories. Back in Exhibit, authorize the GitHub account and finish connecting. Exhibit builds the map immediately. Later, **Scan GitHub repositories** reads the latest default-branch commits. **Disconnect GitHub** removes the link from Exhibit. Manage or uninstall the App from GitHub to revoke the installation itself.

For server-managed access instead, set `EXHIBIT_V2_GITHUB_REPOS` to comma-separated `workspace:owner/repository` entries. Private repositories need a read-only `EXHIBIT_V2_GITHUB_TOKEN` on the server.

The scan reads a bounded selection of source and configuration files at each repository's default-branch commit. It maps Vercel configuration, Render Blueprints, literal calls to recognized Render hosts, and supported SDK imports. The resulting map is a source-derived view. Deployment records and traces are required to establish what is running and which paths were exercised.

## Connect a microservices application

Run the [Prometheus connector](integration/prometheus_connector.py) inside the application's network. It reads selected services and sends only request rate, error percentage and p95 latency to Exhibit over HTTPS. It needs Python 3.10+ and `httpx`, and a Prometheus instance exposing OpenTelemetry server span metrics (`traces_span_metrics_calls_total` and `traces_span_metrics_duration_milliseconds_bucket` with `service_name` and `span_kind` labels).

1. Enable `EXHIBIT_V2=1` on the backend and build the frontend with `NEXT_PUBLIC_EXHIBIT_V2=1`. Accounts in `EXHIBIT_REVIEWERS` share the `default` workspace. Set `EXHIBIT_WORKSPACE` to use another shared workspace. For separate workspaces, set `EXHIBIT_V2_MEMBERS` explicitly, for example `alice:acme,bob:globex`. Sign in as an operator, open **Data sources → API keys** and create a key named after the environment, for example `production`. It is shown once.
2. On the connector host, set `EXHIBIT_URL` to the HTTPS origin of the Exhibit API, `PROMETHEUS_URL` to the local Prometheus origin, `EXHIBIT_SERVICES` to a comma-separated list of up to 50 service names, and `EXHIBIT_V2_TOKEN` to the API key. Keep the key in the host's secret store.
3. Run `python integration/prometheus_connector.py` as a supervised process. Use a distinct source per environment. Open **Data sources → Connected services** as a workspace reviewer. Reports older than 90 seconds show as stale.

The connector posts to `/api/v2/service-snapshots`. The workspace comes from the credential. Each source retains its latest snapshot only. A revoked or expired key stops working at the next request. Keys set in `EXHIBIT_V2_SOURCES` still work, but only the backend settings can change them. The connector supports monitoring without granting access to application logs, traces, cluster credentials or recovery commands. Incident investigation still uses the configured investigation tools.

## Configuration

Copy `.env.example` to `.env` and configure the variables you need. Never commit real keys or tokens.

| Variable | Default / Example | Purpose |
| --- | --- | --- |
| `EXHIBIT_AI_PROVIDER` | `gemini` | Default provider for investigations, Copilot and order analysis. Set to `openai` to use OpenAI. |
| `EXHIBIT_AI_FAILOVER` | `on` | Switch to the other provider when the first runs out of quota, refuses its key or stops answering. Needs both keys. Set to `off` so only the selected provider receives incident data. |
| `EXHIBIT_AI_ROUTES` | — | A model for each type of issue (`errors`, `latency`, `crash`, `memory`), for example `errors=openai,memory=gemini/gemini-3.5-flash`. Types without an entry use `EXHIBIT_AI_PROVIDER`. |
| `EXHIBIT_AI_MODE` | `compact` | One diagnosis request with review before dry run. Use `agent` for iterative tool calls. |
| `OPENAI_API_KEY` | — | Server-only OpenAI API key |
| `OPENAI_MODEL` | `gpt-6-luna` | OpenAI Chat Completions model |
| `GEMINI_API_KEY` | — | Gemini API key for live investigations |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Primary Gemini model |
| `GEMINI_FALLBACK_MODELS` | `gemini-3.5-flash` | Fallback model order in agent mode |
| `GEMINI_TIMEOUT_S` | `40` | Per-request Gemini timeout in seconds |
| `PROMETHEUS_URL` | `http://localhost:9090` | Prometheus endpoint |
| `JAEGER_URL` | `http://localhost:16686` | Jaeger Query endpoint |
| `LOKI_URL` | `http://localhost:3100` | Loki endpoint |
| `K8S_NAMESPACE` | `default` | Target Kubernetes namespace |
| `KUBECONFIG` | — | Read-only kubeconfig for investigation tools |
| `REMEDIATION_KUBECONFIG` | — | Narrowly scoped kubeconfig used only by the action gate |
| `EXHIBIT_REVIEWERS` | — | Comma-separated `name:token` pairs (min 16-char tokens). Empty disables review/approval endpoints |
| `EXHIBIT_AUTOPILOT` | — | `1` sets up automatic fixes. Empty means a person approves every fix |
| `EXHIBIT_SIMULATOR_URL` | `http://127.0.0.1:9900` | Optional local simulator target |
| `EXHIBIT_SOURCE_REPOS` | empty | `service=owner/repository`, comma-separated. An investigation of that service reads its code at the newest commit and sends the closest passages to the AI provider |
| `EXHIBIT_GITHUB_WRITE_TOKEN` | empty | Lets a code fix, approved by a second person, open a pull request. Exhibit never merges |
| `EXHIBIT_SERVICE_HEALTH` | empty | `service=https://address`, read again after the merge to see which commit is running |
| `MAX_TOOL_CALLS` | `12` | Maximum read-only tool calls per investigation |
| `MAX_ATTEMPTS` | `3` | Maximum investigation attempts |
| `CONFIDENCE_THRESHOLD` | `0.6` | Minimum threshold for surfacing a lead |
| `CONTEXT_BUDGET_TOKENS` | `30000` | Token budget cap per case |
| `FRONTEND_ORIGIN` | `http://localhost:3000` | Allowed CORS origin for the backend |

---

## Automatic fixes

Set `EXHIBIT_AUTOPILOT=1` on the backend. Exhibit then handles each new alert from Alertmanager by itself:

```text
alert → investigation → limits → trial on a copy → dry run → fix → five minutes of recovery checks → closed
                          any limit not met, any failure, or a person stepping in → a person continues
```

It deploys a fix only while **all** of these hold. They are checked again at the moment the command starts:

- One cause clearly stands out, with at least 80% confidence and two kinds of evidence, and nothing collected speaks against it.
- The fix is a rollback, a restart, a scale or a memory limit, on the service that caused the problem.
- A rollback undoes a change that Exhibit found in the records.
- The fix worked in a trial on a copy, and the dry run passed.
- Exhibit can measure whether the service recovers.
- No related incident has a fix in progress.
- The same service was not fixed automatically in the last 30 minutes.

Exhibit tries one fix per incident and never a second one. Any operator can stop automatic fixes on the Settings page or with `POST /api/autopilot/stop`; only a reviewer can turn them on again. The switch survives a restart. The audit trail records automatic steps under `Exhibit autopilot`, never under a person's name.

**Today the trial and the recovery measurement need the simulator.** On a real cluster Exhibit investigates by itself and hands every fix to a person, because it cannot copy the cluster or measure the recovery there. Exhibit repairs running services. It does not write or ship code.

---

## Testing & Evaluation

```bash
# Backend pytest suite + frontend ESLint
(cd backend && .venv/bin/pytest -q)
npm --prefix frontend run lint

# Frontend typecheck, unit tests, and production build
npm --prefix frontend run typecheck
npm --prefix frontend test
npm --prefix frontend run build

# Compare Exhibit vs. baseline on the local simulator
backend/.venv/bin/python eval/evaluate.py --runs 3
```

The backend command also runs the investigation tests in `backend/intelligence/tests/` and `backend/v2_investigation/tests/`. They need Python 3.12.

---

## Documentation Index

- **Product & API**
  - [`docs/API_CONTRACTS.md`](docs/API_CONTRACTS.md) — REST & SSE API contracts
  - [`docs/DESIGN_SYSTEM.md`](docs/DESIGN_SYSTEM.md) — Visual and UI conventions
  - [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — What is built and what is planned, with diagrams
  - [`docs/STARTUP.md`](docs/STARTUP.md) — Install, settings, start and start errors, on Windows and Ubuntu
  - [`docs/LOCAL_DEMO.md`](docs/LOCAL_DEMO.md) — Walkthrough of the local demo
  - [`docs/LIVE_CHECK.md`](docs/LIVE_CHECK.md) — Live environment verification checklist
  - [`docs/MASTER_ROADMAP.md`](docs/MASTER_ROADMAP.md) — Roadmap and milestones
  - [`docs/REQUIREMENTS_MATRIX.md`](docs/REQUIREMENTS_MATRIX.md) — Functional and safety requirements
  - [`docs/DEVELOPMENT_STATUS.md`](docs/DEVELOPMENT_STATUS.md) — Development status notes
  - [`docs/Exhibit_Team_Integration_v1.0.md`](docs/Exhibit_Team_Integration_v1.0.md) — Full team integration spec (M1–M4)
- **Investigation**
  - [`docs/investigation/README.md`](docs/investigation/README.md) — Module overview and integration decision
  - [`docs/investigation/PHASE13.md`](docs/investigation/PHASE13.md) — Frozen evidence handoff interface
  - [`docs/investigation/PHASE12.md`](docs/investigation/PHASE12.md) — Telemetry prerequisites
  - [`docs/INTEGRATION.md`](docs/INTEGRATION.md) — Connect an application, from telemetry to pull requests
  - [`docs/REQUIRED_FEATURES.md`](docs/REQUIRED_FEATURES.md) — Required features, their proof and what is open
  - [`docs/investigation/BENCHMARK.md`](docs/investigation/BENCHMARK.md) — Recorded development benchmark
  - [`docs/investigation/DEMO.md`](docs/investigation/DEMO.md) — Demo script and judge Q&A

---

## Team & License

Built in Bengaluru by **Team Telepath**:
- **Adarsh Kumar**
- **Arnav Paniya**
- **Adithya S P**
- **Deepak Kumar**

Licensed under the [MIT License](LICENSE).
