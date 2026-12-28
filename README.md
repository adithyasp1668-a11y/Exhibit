<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="frontend/public/brand/lockup-dark.png" />
    <source media="(prefers-color-scheme: light)" srcset="frontend/public/brand/lockup.png" />
    <img src="frontend/public/brand/lockup.png" alt="Exhibit" width="280" />
  </picture>
</p>

<p align="center">
  <strong>Trace the fault. Prove the fix.</strong><br />
  Evidence-backed incident investigation, Fault DNA root-cause analysis, and approval-gated recovery for distributed systems.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/License-MIT-191919?style=flat-square&labelColor=0e0e11&color=ff3b00" alt="MIT License" />
  <img src="https://img.shields.io/badge/Next.js-16-0e0e11?style=flat-square&logo=nextdotjs&logoColor=white" alt="Next.js 16" />
  <img src="https://img.shields.io/badge/FastAPI-Backend-0e0e11?style=flat-square&logo=fastapi&logoColor=2dd4bf" alt="FastAPI" />
  <img src="https://img.shields.io/badge/Gemini-ADK-0e0e11?style=flat-square&logo=googlegemini&logoColor=ff845c" alt="Google Gemini" />
  <img src="https://img.shields.io/badge/Kubernetes-kind-0e0e11?style=flat-square&logo=kubernetes&logoColor=326ce5" alt="Kubernetes" />
</p>

Exhibit helps engineering teams investigate production outages without black-box guesses or unsafe automation. When an alert fires, Exhibit correlates **metrics, logs, distributed traces, and Kubernetes changes**, uses **Gemini or OpenAI** to rank candidate root causes, anchors every claim to retained telemetry evidence, and requires **explicit human review and dry-run verification** before any remediation can execute.

Built in Bengaluru by **Team Telepath**.

---

## Tech Stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | ![Next.js](https://img.shields.io/badge/Next.js-0e0e11?style=for-the-badge&logo=nextdotjs&logoColor=white) ![React](https://img.shields.io/badge/React_19-0e0e11?style=for-the-badge&logo=react&logoColor=61dafb) ![TypeScript](https://img.shields.io/badge/TypeScript-0e0e11?style=for-the-badge&logo=typescript&logoColor=3178c6) ![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS_v4-0e0e11?style=for-the-badge&logo=tailwindcss&logoColor=38bdf8) ![Framer Motion](https://img.shields.io/badge/Framer_Motion-0e0e11?style=for-the-badge&logo=framer&logoColor=white) |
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
  - [Option 1: Offline Demo (No API Key or Cluster Required)](#option-1-offline-demo-no-api-key-or-cluster-required)
  - [Option 2: Local Development](#option-2-local-development)
  - [Option 3: Local Kubernetes Cluster (kind + Online Boutique)](#option-3-local-kubernetes-cluster-kind--online-boutique)
- [Application Routes](#application-routes)
- [Backend & Safety Model](#backend--safety-model)
- [Member 3 Intelligence & Fault DNA](#member-3-intelligence--fault-dna)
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
- **Human-in-the-loop action gate.** Proposed remediations pass through dry-run checks and require explicit reviewer approval (with separation of duties) before execution.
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
        AG["Action Gate (Dry-Run + Reviewer Approval)"]
        OD["Order DNA Bridge (order_dna.py)"]
        WATCH["Post-Fix Recovery Watch (5 min)"]
    end

    subgraph M3["Member 3 · Intelligence Package (member3/)"]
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

- **Interactive Landing Experience (`/`):** Minimal aperture preloader, live interactive product workbench (clickable service topology, evidence graph, and dry-run diff approval toggle), latency correlation scrubber, and port-drift replay.
- **Evidence-Linked Root Cause Analysis:** Queries Prometheus, Loki, Jaeger, and Kubernetes events/diffs within scoped incident windows. Links every diagnosis claim to retained evidence IDs via `proof_linker.py`.
- **Fault DNA Matrix (`member3/intelligence/dna.py`):** Classifies observations as supporting, contradicting, neutral, or unknown; isolates distinguishing evidence pairs; and abstains when unresolved alternatives remain.
- **Approval-Gated Action Controls (`action_gate.py`):** Enforces dry-run verification, token-authenticated reviewers (`EXHIBIT_REVIEWERS`), and separation of duties (a different reviewer approves execution from the one who opened the case).
- **Transaction Safety & Recovery Review:** Distinguishes uncertain dispatch timeouts from verified pre-dispatch rejections so operators never blindly trigger duplicate shipments or repeat charges.
- **Post-Fix Watch (`watch.py`):** Monitors affected services for five minutes after remediation before confirming recovery.
- **Built-in Simulator & Evaluation Harness:** Reproducible fault scenarios, offline seeded demo mode, and paired comparison against a raw-log baseline (`baseline/raw_log_prompt.py`).

---

## Repository Layout

| Directory / File | Purpose |
| --- | --- |
| `frontend/` | Next.js 16 (App Router, React 19, Tailwind v4, Framer Motion) landing page and investigation workspace |
| `backend/` | FastAPI server, SQLite persistence, tool-calling orchestrator, proof linker, action gate, recovery watcher, and pytest suite |
| `member3/` | Standalone Python 3.12 investigation package: Gemini ADK engine, Fault DNA matrix, JSON schemas, recovery review, and phase benchmarks |
| `simulator/` | Local cluster & telemetry simulator for running incidents offline without Kubernetes |
| `demo/` & `demo.sh` | One-command offline demo environment with pre-seeded simulated incidents and reviewer tokens |
| `faults/` | Fault scenario definitions, Chaos Mesh manifests, guards, rehearsals, and injection scripts |
| `infra/` | `kind` cluster config, Online Boutique kustomization, Prometheus/Loki/Jaeger/OTel configs, alert rules, and RBAC helpers |
| `baseline/` | Raw-log prompt baseline used for apples-to-apples evaluation comparisons |
| `eval/` | Root evaluation scripts (`evaluate.py`, `blind.py`, `claim_review.py`, `offline_compare.py`, `replay_archive.py`) |
| `integration/` | Checkout and custom-works integration assets |
| `docs/` | API contracts, design system, roadmap, requirements matrix, team integration guide, and local demo docs |
| `Makefile` | Convenience targets for setup, testing, evaluation, UI, and `kind` cluster lifecycle |

---

## Quick Start

### Option 1: Offline Demo (No API Key or Cluster Required)

Starts the seeded simulator (`:19900`), FastAPI backend (`:18001`), and Next.js frontend (`:3101`) in offline demo mode:

```bash
./demo.sh
```

Open **http://127.0.0.1:3101/incidents**

Pre-configured demo sign-ins (name and code):
- `Asha Demo`, `demo-reviewer-0001` — opened the seeded incidents
- `Ben Demo`, `demo-reviewer-0002` — authorized to approve remediations

### Option 2: Local Development

1. **Install dependencies:**
   ```bash
   make setup
   ```
   *(Creates `backend/.venv`, installs `backend/requirements.txt`, and runs `npm install` in `frontend/`.)*

2. **Configure environment:**
   ```bash
   cp .env.example .env
   ```
   Set the provider keys and `EXHIBIT_REVIEWERS` on the backend (see [Configuration](#configuration)).
   When both keys are configured, select the provider on the incident report, investigation or Ask form. Each selection applies only to that request. Order investigations use the backend default. The browser receives model names and configuration status only. To check the default model using a single test prompt, run `python -m app.preflight` from `backend/`.

3. **Start backend and frontend together:**
   ```bash
   ./run.sh
   ```
   - Backend API: **http://127.0.0.1:8000**
   - Frontend UI: **http://localhost:3000**

   Or start the frontend alone against an already-running backend:
   ```bash
   make ui
   ```

### Option 3: Local Kubernetes Cluster (`kind` + Online Boutique)

Requires `kind`, `kubectl`, and `helm`. Set `ALERTMANAGER_TOKEN` in `.env` first (at least 32 random characters), because the backend refuses alerts without it:

```bash
make up        # Create kind cluster, install Prometheus, Jaeger, OTel, Loki, Chaos Mesh, and Online Boutique
make faults    # List available fault scenarios and injection commands
make down      # Delete the kind cluster when finished
```

---

## Application Routes

| Route | Description |
| --- | --- |
| `/` | Public landing page with interactive trace workbench, correlation scrubber, drift replay, and FAQ |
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
| `auth.py` | Parses and validates `EXHIBIT_REVIEWERS` tokens |
| `order_dna.py` | Bridges backend case evidence to `member3` (`intelligence.handoff.investigate`) |
| `watch.py` | Tracks five-minute post-remediation recovery windows |
| `recovery.py` / `shipping.py` / `purchases.py` | Transaction reconciliation and safe shipment retry checks |
| `tools/` | Read-only adapters for Prometheus, Jaeger, Loki, Kubernetes, changes, and secret redaction |

---

## Member 3 Intelligence & Fault DNA

The standalone Python 3.12 investigation package in `member3/` exposes a frozen-snapshot interface imported by `backend/app/order_dna.py`:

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

- **Published schemas (`member3/schemas/`):** `InvestigationInput.schema.json`, `Evidence.schema.json`, `Progress.schema.json`, `Finding.schema.json`.
- **Return states:** `provisional` (supported lead awaiting human review), `inconclusive` (provider responded without a supported lead), or `unavailable` (missing config, quota, timeout, invalid output, or provider error).
- **Recorded development benchmark** ([`member3/docs/BENCHMARK.md`](member3/docs/BENCHMARK.md), 7 local checkout packets on `gemini-3.5-flash-lite`):

| Method | Top-1 Faults | Supported Hits | All Checks | Errors | Engine Median | Reported Tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Single-prompt Gemini | 5/5 | 5/5 | 6/7 | 1 | 2,032 ms | 8,445 |
| Gemini with Fault DNA | 5/5 | 5/5 | 6/7 | 1 | 2,264 ms | 8,474 |
| HolmesGPT SDK 0.50.0 | 3/5 | 3/5 | 5/7 | 0 | Separate timing | Unreported |

See [`member3/README.md`](member3/README.md) for limitations, integration decisions, and verification instructions.

---

## Configuration

Copy `.env.example` to `.env` and configure the variables you need. Never commit real keys or tokens.

| Variable | Default / Example | Purpose |
| --- | --- | --- |
| `EXHIBIT_AI_PROVIDER` | `gemini` | Default provider for investigations, Copilot and order analysis. Set to `openai` to use OpenAI. |
| `EXHIBIT_AI_MODE` | `compact` | One diagnosis request with review before dry run. Use `agent` for iterative tool calls. |
| `OPENAI_API_KEY` | — | Server-only OpenAI API key |
| `OPENAI_MODEL` | `gpt-4.1-mini` | OpenAI Chat Completions model |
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
| `EXHIBIT_SIMULATOR_URL` | `http://127.0.0.1:9900` | Optional local simulator target |
| `MAX_TOOL_CALLS` | `12` | Maximum read-only tool calls per investigation |
| `MAX_ATTEMPTS` | `3` | Maximum investigation attempts |
| `CONFIDENCE_THRESHOLD` | `0.6` | Minimum threshold for surfacing a lead |
| `CONTEXT_BUDGET_TOKENS` | `30000` | Token budget cap per case |
| `FRONTEND_ORIGIN` | `http://localhost:3000` | Allowed CORS origin for the backend |

---

## Testing & Evaluation

```bash
# Backend pytest suite + frontend ESLint
make test

# Frontend typecheck, unit tests, and production build
npm --prefix frontend run typecheck
npm --prefix frontend test
npm --prefix frontend run build

# Compare Exhibit vs. baseline on the local simulator
make eval RUNS=3
```

Member 3's standalone tests live in `member3/intelligence/tests/` (`pytest -q intelligence/tests` from inside `member3/` using Python 3.12 with `member3/intelligence/requirements.txt` installed).

---

## Documentation Index

- **Product & API**
  - [`docs/API_CONTRACTS.md`](docs/API_CONTRACTS.md) — REST & SSE API contracts
  - [`docs/DESIGN_SYSTEM.md`](docs/DESIGN_SYSTEM.md) — Visual and UI conventions
  - [`docs/LOCAL_DEMO.md`](docs/LOCAL_DEMO.md) — Walkthrough of the local demo
  - [`docs/LIVE_CHECK.md`](docs/LIVE_CHECK.md) — Live environment verification checklist
  - [`docs/MASTER_ROADMAP.md`](docs/MASTER_ROADMAP.md) — Roadmap and milestones
  - [`docs/REQUIREMENTS_MATRIX.md`](docs/REQUIREMENTS_MATRIX.md) — Functional and safety requirements
  - [`docs/DEVELOPMENT_STATUS.md`](docs/DEVELOPMENT_STATUS.md) — Development status notes
  - [`docs/Exhibit_Team_Integration_v1.0.md`](docs/Exhibit_Team_Integration_v1.0.md) — Full team integration spec (M1–M4)
- **Member 3 Intelligence**
  - [`member3/README.md`](member3/README.md) — Module overview and integration decision
  - [`member3/docs/PHASE13.md`](member3/docs/PHASE13.md) — Frozen evidence handoff interface
  - [`member3/docs/PHASE12.md`](member3/docs/PHASE12.md) — Telemetry prerequisites
  - [`member3/docs/BENCHMARK.md`](member3/docs/BENCHMARK.md) — Recorded development benchmark
  - [`member3/docs/DEMO.md`](member3/docs/DEMO.md) — Demo script and judge Q&A

---

## Team & License

Built in Bengaluru by **Team Telepath**:
- **Adarsh Kumar**
- **Arnav Paniya**
- **Adithya S P**
- **Deepak Kumar**

Licensed under the [MIT License](LICENSE).
