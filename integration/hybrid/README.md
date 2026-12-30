# Member 4 integration and verification

Base commit `2a87edf`. Run from the Exhibit repository root. The tools here do not start the shared API, change its database, provision a tenant or authorize a recovery.

## What the team can use

| Consumer | Interface | What it proves |
|---|---|---|
| M1 | Reviewer GET /api/v2/service-snapshots | Show source age, rate, error percentage and p95. Render unavailable or stale explicitly. This endpoint contains no rollout history. |
| M2 | Source bearer POST /api/v2/service-snapshots | Existing numeric contract. Give each environment a separate credential. The receiver maps the credential to the workspace and source. Never trust a client-provided tenant. |
| M3 | Local doctor JSON and rollout JSON lines | Use observed_at, service, environment, evidence_id, freshness and observation. deployed_sha is null without Git proof. A container digest identifies an artifact. Compare baseline, fault, control, dry_run, repair and cleanup for one namespace. |
| M4 | Read-only doctor, disposable API check, isolated exercises | Keep collector and operator credentials separate. Never invoke the exercises from an AI tool or a public endpoint. |

The source timestamp is the most recent matching Prometheus server call counter sample. A fresh scrape does not establish recent customer traffic. The default 45-second limit assumes this lab's scrape interval. The backend independently marks reports older than 90 seconds stale. Env, digest and evidence IDs remain local until an authenticated evidence contract is agreed. Never send the full doctor envelope to the strict snapshot endpoint.

## Trust boundaries

```mermaid
flowchart LR
  subgraph Customer
    P[Prometheus] --> C[Read-only connector]
    G[Customer CI] --> R[Running revision]
    R --> V[Independent read]
  end
  subgraph Exhibit
    A[Scoped intake] --> D[Reviewer dashboard]
    D --> H[Human review]
  end
  C -->|Outbound HTTPS aggregates| A
  H -. Proposed approved change .-> G
  V -. Proposed result contract .-> A
```

Hybrid uses a customer-side connector. Managed uses the hosted API and customer-authorized sources. Self-hosted places the API, dashboard and storage inside the customer boundary. This sprint proves local components. Hosted rollout, self-hosted egress control, historical queries and customer CI are still unverified. The isolated test below uses an operator's local kubectl context. It is not a remotely deployable executor.

## Read-only checks

Use a Python 3.12 environment with the backend dependencies. On the Windows lab, replace `python` with `../.work/team312/Scripts/python.exe` if needed. Boutique needs the existing port forwards. The artifact check invokes kubectl through Ubuntu-24.04 on Windows.

```powershell
./exibit.ps1 doctor -Json
$env:EXHIBIT_ENVIRONMENT = 'kind-exibit-lab'
$env:EXHIBIT_SERVICES = 'frontend,checkoutservice,shippingservice'
$env:PROMETHEUS_URL = 'http://127.0.0.1:9090'
python -m integration.hybrid init
python -m integration.hybrid doctor
python -m integration.hybrid.doctor --service frontend
python -m integration.hybrid.check_api
python -m pytest backend/tests/test_v2.py integration/hybrid/test_hybrid.py -q
```

The first init prints a credential-free manifest without writing files. The generic doctor checks only the configured metric source. The dotted doctor checks the fixed local Boutique source and deployment. check_api mounts only the actual V2 routes in a disposable application with generated identities and a temporary SQLite database. It checks accepted intake, replay, reviewer readback, source denial and cross-workspace isolation. It does not contact the running backend or validate network TLS.

For an authorized installation only, configure EXHIBIT_URL as the HTTPS origin and EXHIBIT_V2_TOKEN via the host's secret store. Run `python -m integration.hybrid connect --once` for one authorized upload. Omit --once for a foreground loop under an external supervisor. A collection failure sends unavailable values for that service. An HTTP rejection stops the process. Do not auto-restart on revoked credentials. Use a dedicated monitoring source per environment. No ambient proxy credentials are used. Generic CLI registration is local configuration only.

## Isolated Boutique proof

Each run needs new human permission. Do not run on a shared customer cluster. In WSL with kubectl, Python 3 and cryptography installed, use `python3 -B -m integration.hybrid.rollout`. Review the printed target before confirming. The runner only addresses kind-exibit-lab. It creates a random namespace with one short-lived standalone deployment, no ingress, no service account token and no checkout destination. Storefront reads use existing Boutique dependencies. It never submits an order.

1. Read the real Service port, check a ready EndpointSlice and pin the original running image by digest. Verify a healthy page with product links.
2. Change only the temporary copy's catalogue port. Confirm the actual running configuration and a failed read, then check the original frontend still serves the baseline count. A timeout alone is insufficient.
3. Submit a server-side dry run. The session key seals the exact plan for 120 seconds. An in-memory guard rejects a second validation in this run. The key does not establish customer identity. The patch checks the current revision and original value atomically.
4. Require a new healthy pod with the original template digest and an HTTP 200 read with the original number of products. This verifies a catalogue read only. It cannot establish payment, shipping or subscription outcomes.
5. Cleanup verifies namespace ownership and waits for removal. On interruption, use `kubectl --context kind-exibit-lab get ns` and check the exact run ID and ownership before authorizing any further action. Never delete boutique or observability. No repair or order is retried on an unknown outcome.

Before live customer use M2 must integrate authenticated approval, durable one-use reservations, revocation and policy checks. Require a separate human-approved business plan and independent receipts. Keep unattended autopilot disabled. A 404 on the switch endpoint is an unknown state.

## CustomWorks on WSL

See [continuous monitoring and GitHub staging](CUSTOMWORKS.md) for the rolling catalogue probe, V2 intake and approved port correction.

With separate approval and a local Git repository containing the pinned revision, run `python3 -B -m integration.hybrid.customworks ../CustomWorks` from WSL. This uses the existing prepare.py, compose.yaml and catalog.sql inside a temporary folder. It installs locked dependencies with lifecycle scripts disabled, starts an internal Compose network without published ports and checks the actual Express catalogue with synthetic PostgreSQL data. The result must contain the expected test product and zero orders. Cleanup removes the temporary project. Downloaded container images can remain cached. This does not deploy the public site or attach its production database.

## Verified run on 28 December 2026 UTC

The first isolated attempt stopped on a read timeout and removed its namespace. After explicit reapproval the corrected run used namespace exhibit-proof-330db4b7e081. Its baseline returned nine product links. Port 3551 timed out while the original served nine. A server-side dry run and correction to the observed port 3550 restored nine links at generation 3. Both temporary namespaces were removed. The original lab reported seven orders before and after. CustomWorks commit a38bf7aae3591c281b5a23caf97e2c5c1e02d7a9 returned one synthetic product with no orders. No external AI, customer CI or commercial backend was exercised.
