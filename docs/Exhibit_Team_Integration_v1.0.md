# 01  Exhibit team handoff

Team Telepath · CODE RED ’26 · Track 1, PS 02 · Integration specification v1.0

> Give every teammate the same Markdown file. Each person starts with the role prompt in §03. The Word copy has the same decisions and section numbers.

## What we are building

An on-call engineer needs to find the origin of a failed checkout, inspect the supporting evidence and decide what to do. Exhibit links the diagnosis to paid orders that still need attention after service health returns.

The primary measure is correct identification of the faulty service and fault type on the same incidents as a single-prompt Gemini baseline. A second measure checks whether an eligible shipment can be recovered with the original payment receipt and zero additional charge attempts.

## Who reads what

| Owner | Start here | Then check with a teammate |
| --- | --- | --- |
| M1 · Frontend | §§04, 09–11 | Confirm case, graph and action states with M2. |
| M2 · Backend | §§05, 08–16 | Own the public API and approve shared schema changes with consumers. |
| M3 · AI | §§06, 12, 17–18 | Agree on telemetry predicates with M4 and the result format with M2. |
| M4 · Infrastructure | §§07–08, 12–17 | Demonstrate one trace, a receipt and a rejected shipment to M2 and M3. |

## How to use this agreement

These are proposed v1 implementation decisions for team sign-off. They describe the target system. No feature, test result or deployment is certified by this document. Use §§19–21 to agree on a common starting commit and verify each handoff.

The original blueprint supplies the product rationale. This specification resolves naming and integration choices for the final build. When an existing draft conflicts, record the difference before changing either side.

---

# 02  Product scope and demo

Every fault leaves a fingerprint. The engineer should be able to inspect that fingerprint and see exactly which orders remain unresolved.

## One incident from start to finish

| Step | What the engineer does | What the system must prove |
| --- | --- | --- |
| 1 · Connect | Open the lab and inspect coverage. | A real checkout produced time-aligned metrics, logs and a trace. Missing sources are visible. |
| 2 · Inject | Preview and authorize a blind experiment. | Only the lab changes. Keep the chosen fault outside investigation inputs. |
| 3 · Detect | Open the alert or submit one manually. | Retain the original alert and group repeated deliveries. |
| 4 · Investigate | Run Gemini and inspect Fault DNA. | Link each checked claim to source records. Show alternatives and missing evidence. |
| 5 · Challenge | Remove a source from a copy. | Recompute support and show whether the leading explanation survives. |
| 6 · Review | Confirm, correct or reject with a reason. | Record identity and invalidate earlier action approvals. |
| 7 · Restore | Preview, approve and execute restoration. | Show fresh service readings while the paid order remains incomplete. |
| 8 · Recover | Authorize a separate shipping retry. | Verify one shipment, unchanged payment and the new order state before closure. |

## Scope in order of importance

P0 is one complete post-payment case, one healthy control, one missing-source case, real Gemini usage, explicit human decisions and a measured baseline. The official brief accepts a narrow, reproducible investigation.

P1 adds wider fault coverage, an interactive replay using recorded events, and more comparison runs. Keep diagnosis challenges and the evidence timeline in P0. Add HolmesGPT only when the comparison is fair.

Defer general refunds, live payment providers, multi-region operation, predictive AI and unrestricted command execution. Use team-owned infrastructure and synthetic shoppers only.

---

# 03  Instructions for Codex or Claude

Attach the complete Markdown specification to a fresh session. Paste the common instruction followed by exactly one role instruction. Replace the member number with your own if necessary.

## Common instruction to paste

> Read Exhibit v1.0 and the repository instructions first. Work only in my assigned scope. Start with a read-only inventory of my branch, shared contracts, dependencies and conflicting files. Tell me which inputs I consume, which outputs I own and how we will verify the handoff. Wait for my implementation request before writing code. Preserve unrelated work. Never invent API responses, model results, telemetry or passing tests. Use labeled fixtures only in tests. Never commit secrets or run a fault, cluster change or recovery without explicit authorization. Report contract conflicts to me with the affected producer and consumer. Do not silently create another interface or edit another member’s module.

## Add your role instruction

| Role | Paste the matching instruction |
| --- | --- |
| M1 | I own frontend/ on feature/frontend. Use Next.js App Router and the M2 API. Plan the connected incident workspace, accessible evidence inspection, review and separate approval controls. No Vite or browser access to model or cluster credentials. |
| M2 | I own backend/ on feature/backend. Coordinate contracts/ and merge reviews. Plan the REST and SSE interfaces, storage, transaction reducer and protected executor. Consume the M3 package and M4 ports. Keep Gemini outside authorization. |
| M3 | I own intelligence/ and evaluation/ on feature/intelligence. Plan the ADK package, evidence checks, Fault DNA and matched baseline. Use the read-only M4 observations. Never access the answer key or the executor during diagnosis. |
| M4 | I own infra/ and faults/ on feature/infra. Plan the kind lab, Online Boutique instrumentation, observability, safe fault tools, scoped recovery adapter and private scoring truth. Verify the post-payment path first. Leave the UI, API and AI package to their owners. |

## Required handoff after each work session

Report the base commit, changed paths, schema version, commands actually run, observed results, remaining gaps and the next teammate needed. Label any unexecuted check explicitly.

---

# 04  Member 1 · Frontend

Own the complete operator journey in frontend/. Use Next.js App Router, React, TypeScript, Tailwind CSS, customized shadcn/ui, Lucide, React Flow and Recharts. Keep a single npm lockfile. Do not introduce Vite.

## Build in this order

| Screen | Essential behavior |
| --- | --- |
| Overview and inbox | Show source freshness, recent alerts, incident status and open exposure by currency. Support manual alert entry, filtering and keyboard navigation. |
| Incident workspace | Put timestamped steps on the left, the observed service graph and evidence tabs in the center, and Fault DNA with review controls on the right. Collapse into tabs on narrow screens. |
| Service inspector | Show incoming and outgoing spans, duration, outcome, changes and source links. Keep the trace waterfall tied to the selected trace. Support zoom, pan, fit and keyboard selection. |
| Transactions | Show receipt reference, shipping evidence, exposure, eligibility and reason. Open a single transaction timeline without losing the selected case. |
| Approvals and lab | Show the exact target, effect, parameters, expiry and scope. Separate preview, approve, block and execute. Use a restricted operator view for experiments. |
| Evaluation and sources | Display all measured attempts, misses, model and usage. Show last successful sample separately from current connection status. |

## Rules that prevent misleading displays

Use text and icons in addition to color. Label an unreviewed origin as suspected. Arrows follow observed calls. Show propagation toward callers only when supported by trace and error evidence. Mark incomplete graphs partial.

Use one incident selection across tabs. Refresh from the server after writes, refresh on stream gaps and show a stale banner on disconnect. Hide no server denial. Disable expired actions, prevent double-click submission and preserve a reason when a request fails.

## First proof for M2

Open a real incident by URL, reload mid-investigation, inspect one cited record, reject a diagnosis, and verify approval controls stay disabled. Show an empty inbox and an unavailable telemetry source without invented values.

---

# 05  Member 2 · Backend and recovery

Own backend/, persistence, public interfaces, identity and approval decisions. Coordinate shared contract files with each consumer. Use Python 3.12, FastAPI, Pydantic, SQLAlchemy, SQLite and Server-Sent Events (SSE).

## Responsibilities and dependencies

| Responsibility | Decision for v1 |
| --- | --- |
| Data ownership | Keep a single authoritative database on the API host. Use migrations and foreign keys. Avoid synchronizing database files across laptops or through Git. |
| Intake | Authenticate M4 senders separately. Persist alert and transaction events before acknowledging them. Retain originals, deduplicate deliveries and record conflicts. |
| Investigation | Freeze the case window. Run one job per case and evidence version. Load M3 in-process and expose progress through SSE. Do not hold a database transaction across model or network calls. |
| Review | Retain each reviewer, reason and correction. A review affects the diagnosis only. Require a separate decision for every change. |
| Recovery | Derive payment exposure and eligibility from durable events. Store the exact approved plan. Use M4’s narrow executor and reconcile its result. |
| Evaluation | Serve authorized summaries and retain the settings and outcomes of every attempted run. Keep unscored ground truth away from case data. |

## Minimum durable records

Environments, alerts, incidents, jobs, evidence snapshots, findings, reviews, transaction events, projected orders, actions, approvals, execution attempts, audit entries, stream events and evaluation results. Index incident, transaction, trace and time. Use uniqueness constraints for event IDs, operation keys and active jobs.

Run one API process for the lab and serialize competing changes per target. Use database conditions on state and version even with one worker. On restart, reconcile any executing action before permitting another attempt.

## First proof for M1, M3 and M4

Send the same event twice and in reverse order with its predecessor. Demonstrate one correct order, a recoverable stream after refresh and a denied direct execution request. Publish reviewed OpenAPI and event examples with the same contract version.

---

# 06  Member 3 · AI and Fault DNA

Own intelligence/ and evaluation/. Use Python 3.12, Google ADK, the Gemini API and NetworkX. Ship an importable package with one entry point, investigate, inside the M2 runtime. No separate inference server is needed.

## Investigation boundary

| Direction | Fields and responsibility |
| --- | --- |
| M2 to M3 | InvestigationInput contains incident_id, job_id, environment_id, window_start, window_end, alert_ids, evidence_version, evidence_ids, model_id, max_calls and deadline_at. M2 supplies scoped evidence access and a progress callback. |
| M3 to M2 | Emit step, status, observed_at and evidence_ids for each tool operation. Return the Finding defined in §11. Never write directly to case tables. |
| M4 to M3 | M4 publishes fixed telemetry endpoints, field mappings and sample coverage. M3 owns query adapters, normalization, evidence selection and interpretation. |
| M3 to M1 via M2 | Provide concise summaries, technical details, alternative candidates, matched predicates, missing checks and sensitivity results. Show checkable reasons only. |

## Fault DNA procedure

1. Ask Gemini for up to three named service and fault hypotheses. Always allow unknown. Select only scoped read-only checks from the approved tool list.

2. Validate evidence identity, source, service, time window, units and predicate values. Record supports, contradicts, neutral or unknown per candidate and observation. Preserve contradictory rows.

3. Distinguish a pair only when the same checked observation supports one and contradicts the other. Neutral or absent evidence cannot eliminate a candidate. Choose a minimum covering subset for small matrices. Label greedy results approximate.

4. For unresolved pairs, request the allowed check expected to separate the most remaining pairs per cost. Stop at the deadline, budget or lack of useful checks. Abstain when alternatives remain indistinguishable.

5. Recompute on copies after dropping each critical record or source. Report stable, changed or inconclusive separately from correctness. Preserve the original result.

## First proof

Show a real ADK call, a valid citation, an invalid citation rejected, an ambiguous case and an unavailable-model result. Never expose private model reasoning, fault settings or executable commands.

---

# 07  Member 4 · Infrastructure and faults

Own infra/ and faults/. Provide the test application, reproducible observations, approved experiments, narrowly scoped recovery operations and the private answer key. M4 is the integration contact for every signal in §12.

## Delivery sequence

| Milestone | Evidence to give the team |
| --- | --- |
| 1 · Prepare host | Record OS, CPU architecture, free RAM and storage, Docker, kind and kubectl versions. Target the 16 GB Windows LOQ with Ubuntu on WSL2. Measure actual usage before committing to the host. |
| 2 · Deploy | Pin Online Boutique v0.10.8 at commit bcd27649343f (§20 links the full revision). Record image digests and local patches. Use kind cluster exibit-lab and namespace boutique. Verify a successful test order first. |
| 3 · Observe | Configure OpenTelemetry Collector, Jaeger, Loki, Prometheus, Alertmanager and kube-state-metrics. Demonstrate a correlated trace, a searchable log, a current sample and an alert delivery. |
| 4 · Instrument | Add the transaction identifiers, durable receipt journal, ordered events and pre-dispatch guard from §§13–14. Prove a normal purchase still works. |
| 5 · Control | Provide a read-only preflight, a protected fault and recovery adapter, a cleanup path and independent service checks. Track the exact previous state for restoration. |
| 6 · Rehearse | Record healthy, failed, restored and recovered evidence. Supply M3 with sanitized observations and retain the separate experiment truth for scoring. |

## Resource and safety boundaries

Start with one node, a single replica per required workload, modest traffic and short retention. Keep the browser, AI and backend off this host if memory is tight. Defer Grafana and Chaos Mesh until the main flow is stable.

Use a distinct read-only identity for discovery. Limit changes to named resources in the lab namespace. Check the context, namespace, target and current revision at preview and execution. Refuse unknown contexts. Never distribute a cluster administrator kubeconfig.

## First proof

M2 must receive an event and M3 must retrieve a span carrying the same original trace ID. A screenshot of green pods alone cannot establish this handoff.

---

# 08  Runtime and connectivity

Development uses one shared infrastructure host and separate workstations. Rehearse a two-host demo with M4’s lab on host A and Next.js, FastAPI, SQLite and the imported intelligence package on host B. Confirm host B’s memory and architecture before relying on it.

## Port register

| Endpoint | Port | Consumer and boundary |
| --- | --- | --- |
| Next.js | 3000 | Browser connects here. Proxy /api/v1 to FastAPI on host B, including streaming without response buffering. |
| FastAPI | 8000 | Next.js reaches loopback. M4 delivers events through a restricted authenticated tunnel to the same API. |
| Boutique frontend | 8080 | M4’s local port-forward for test shopping. Keep the cluster service internal. |
| Prometheus / Loki | 9090 / 3100 | M3 read-only adapters through private forwards. |
| Jaeger Query | 16686 | M3 trace queries. Verify the selected image’s API against one real trace. |
| OTLP | 4317 / 4318 | Lab exporters reach the collector via gRPC or HTTP. Keep these ports inside the lab. |
| Alertmanager | 9093 | M4 routes webhook deliveries to M2. M2 checks alert state through the read path. |
| Lab adapter | 8765 | M2 calls the M4 server over the private link. Separate read and execution credentials. |

## Connectivity agreement

A loopback address always identifies the process’s own host. Forward approved ports on the consuming host or use a private authenticated connection. Cluster-only service names belong inside Kubernetes. Do not expose dashboards, kubeconfig, OTLP or executor ports publicly.

Use server-side settings API_INTERNAL_URL, LAB_ADAPTER_URL, PROMETHEUS_URL, LOKI_URL, JAEGER_URL and ALERTMANAGER_URL. Use separate secret settings GOOGLE_API_KEY, GEMINI_MODEL, ALERT_TOKEN, EVENT_TOKEN, LAB_READ_TOKEN, LAB_EXEC_TOKEN SESSION_SECRET, APPROVAL_SIGNING_KEY and APPROVAL_VERIFY_KEY. Keep only names and safe examples in .env.example.

## Start order

M4 starts cluster, telemetry and lab adapter. M2 starts intake and confirms both directions. M3 validates source access. M1 checks the proxy and stream. M4 then runs a synthetic checkout. Git distributes files only.

---

# 09  Shared data and authentication

Use contract version 1.0 and API prefix /api/v1. Field names use snake_case. All payloads are JSON except SSE. Exact token spelling matters across languages.

## Conventions

| Item | Required representation |
| --- | --- |
| Identifiers | Use opaque UUID strings for incident_id, alert_id, job_id, transaction_id, event_id, evidence_id, review_id and action_id. Never derive identity from display order. |
| Trace linkage | trace_id is 32 lowercase hexadecimal characters. span_id and parent_span_id are 16. Root parent is null. A new retry trace links to the original transaction and original trace. |
| Time | RFC 3339 UTC with milliseconds and Z. Windows include window_start and exclude window_end. Preserve observed_at and received_at separately. Display UTC explicitly. |
| Quantities | Durations in ms, ratios from 0 to 1, counts as integers. amount_minor is a nonnegative integer paired with a three-letter currency. Use USD for the first test. Never sum currencies together. |
| Service identity | Use frontend, checkoutservice, paymentservice, shippingservice, cartservice and currencyservice. Preserve other actual Kubernetes app labels. M4 publishes aliases once. |
| Missing fields | Required fields are present. A nullable value is null when unknown. Use empty arrays for no members. Unknown keys may be ignored, unknown safety states must block writes. |

## Access and errors

Use same-origin, server-managed sessions with an HttpOnly cookie, CSRF protection on writes and authenticated operator identity. Viewers read only. Reviewers can review diagnoses. Operators approve, block and execute. A lab operator also controls injection. Never trust a client-supplied actor or role.

Service senders use scoped bearer tokens over protected transport. Use an Idempotency-Key UUID for user writes. Same key, actor, route and body return the prior result. Reuse with changed parameters returns 409.

Return errors with code, message, request_id and retryable. Use 401 for missing identity, 403 for denied scope, 404 for absent resources, 409 for stale or invalid transitions, 422 for invalid input, 429 for quota and 503 for an unavailable dependency. Never return secret values.

---

# 10  Public API register

M2 owns these routes relative to /api/v1. Braces identify path parameters. GET reads. POST requests an explicit operation. Return a single object for a detail route and items plus nullable next_cursor for lists. Default limit 25, maximum 100. Sort by newest timestamp then ID.

## Browser, intake and investigation

| Method and path | Request and successful response |
| --- | --- |
| POST /session | Exchange operator login for a server session. GET returns actor, roles and CSRF token. DELETE signs out. |
| GET /integrations | Return source, status, last_sample_at, checked_at and reason per source. POST /integrations/test accepts environment_id for a bounded read test. |
| POST /alerts | Manual input includes environment_id, service, title, severity, observed_at and optional trace_id. Return alert_id and incident_id. |
| POST /alerts/webhook | Accept authenticated Alertmanager deliveries. Normalize each alert independently using §12. Acknowledge durable intake with 202. |
| POST /transactions/events | M4 only. Accept one §13 event. Return 202 with event_id and duplicate. Reject conflicting payloads. |
| GET /incidents | Filter by environment_id, status, service or q. GET /incidents/{id} returns the full case in §11. |
| POST /incidents/{id}/investigate | Send evidence_version. Return 202 with job_id and state. Reuse an active matching job. |
| GET /incidents/{id}/events | Stream case updates using §11. GET /evidence/{id} returns the retained observation and provenance. |
| GET /traces/{id} | Return trace_id, spans and partial. GET /services returns service, state, last_sample_at and evidence_ids per service. |
| POST /incidents/{id}/challenge | Send evidence_version and one omitted_source or omitted_evidence_id. Return the comparison without altering the original. |
| POST /incidents/{id}/review | Send evidence_version, decision, reason and correction when applicable. Return review_id and updated case_version. |
| GET /transactions | Filter by incident_id or state. GET /transactions/{id} returns the order, events and recovery eligibility. |

Action routes are in §15. GET /evaluation returns scored attempts from §18. Internal lab routes in §16 are never exposed to the browser.

---

# 11  Case, finding and live updates

Use the same representations in REST, stream refreshes, approved test fixtures and generated client types. M2 publishes the canonical schemas. M1 and M3 review field names before feature development.

## Canonical response types

| Object | Fields and meaning |
| --- | --- |
| Incident | incident_id, environment_id, title, service, severity, status, opened_at, case_version, evidence_version, alert_ids, trace_ids, job_id, finding, review, exposure and verification. Unset job_id, finding and review are null. |
| Finding | outcome, hypotheses, lead_id, matrix, critical_ids, contradictions, missing_checks, next_check, sensitivity, model_status, model_id, usage and summary. lead_id is null on abstention. |
| Hypothesis | hypothesis_id, service, fault_type, rationale, supporting_ids, contradicting_ids and uncertainty. Each citation references evidence_id in this case version. |
| Matrix and challenge | Each entry contains hypothesis_id, evidence_id, verdict and predicate. Each sensitivity result contains omitted_source or omitted_evidence_id, lead_id and outcome. |
| Span | trace_id, span_id, parent_span_id, service, operation, started_at, duration_ms, status and evidence_id. Allow multiple spans per service. Preserve unknown parents in partial traces. |
| Exposure | Array by currency with currency, amount_minor, incomplete_count, uncertain_count and eligible_count. Verification has service_state and transaction_state. |

## Case states

Use open, investigating, awaiting_review, reviewed, partially_recovered, resolved or closed_no_fault. Severity is critical, high, medium or low. Finding outcome is provisional, inconclusive or unavailable. Human decisions stay separate. M2 increments case_version on decisions and material state changes and evidence_version on new frozen evidence.

## Stream contract

Use one authenticated SSE stream for the selected case. Each message has a monotonic integer id within the case, event name and JSON data containing incident_id, case_version, occurred_at and payload. Names are job.started, tool.finished, evidence.added, finding.ready, review.saved, impact.changed, action.changed, verification.updated and job.failed.

Send a heartbeat every 15 seconds. Resume with Last-Event-ID, ignore duplicates and refetch on gaps. Send reset when history is unavailable. Use bounded polling during a disconnect and label stale readings. A disconnected stream never authorizes a write.

---

# 12  Telemetry and alert handoff

M4 produces and documents the signals. M3 queries and validates them. M2 keeps a redacted, case-scoped snapshot. M1 opens a retained record from every citation.

## Minimum source coverage

| Source | Required observation and acceptance test |
| --- | --- |
| Prometheus | Publish exibit_requests_total by service, operation and outcome, plus exibit_request_duration_seconds histogram buckets. Verify counter increases and convert latency to ms. Never label metrics with transaction or trace IDs. |
| Loki | Index environment, namespace and service. Keep trace_id, transaction_id, operation, severity, outcome and sanitized message in structured content. Retrieve one record for the selected checkout. |
| Jaeger | Preserve caller, callee, timing and operation across RPCs. Validate parentage from checkout to payment and shipping. A failed client span without a server span does not establish a server crash. |
| Kubernetes | Read readiness, replicas, restart changes, bounded events and allowlisted configuration differences. Never provide full environment values or secret objects to the model. |
| Alertmanager | Retain fingerprint, status, startsAt, endsAt and allowlisted labels. Normalize names and timestamps at intake. Keep firing and resolved deliveries distinct. |

## Evidence envelope

Each record includes evidence_id, incident_id, evidence_version, source, service, namespace, query, window_start, window_end, observed_at, received_at, status, value, unit, excerpt, source_ref and nullable trace_id and span_id. Status is ok, empty, stale or unavailable. Persist a redacted excerpt or a retrievable reference and the checked numeric value where relevant.

Use a five-minute lookback ending at investigation start for v1. Record actual source coverage. For current health, flag a sample older than 60 seconds as stale. A historical incident window does not become invalid simply because it is later reviewed.

## Alert grouping

Map labels alertname, service, namespace, severity and environment_id. Deduplicate by environment, fingerprint, startsAt and status. Correlate distinct alerts only with a shared trace or supported failing dependency in a two-minute window. Preserve every original. A resolved notification alone cannot close the incident.

Start with a lab rule for one failed checkout after a healthy baseline. Prove a single controlled failure can trigger it after a healthy baseline. Tune latency rules against measured normal behavior.

---

# 13  Transaction contract

M4 assigns transaction_id before checkout, carries it across RPC metadata and persists a local event journal for retryable delivery. M2 acknowledges only after committing each event. The technical trace, order identity and payment receipt are separate values.

## Event schema v1.0

| Required field group | Contract |
| --- | --- |
| Identity | schema_version, event_id, environment_id, transaction_id, trace_id, sequence and event_type. Start sequence at 1 per transaction. One checkout journal assigns the order. |
| Context | service, operation, observed_at, amount_minor and currency. Keep amount_minor null until the final total is known. Payment success requires a value and receipt_ref. |
| Outcome | receipt_ref, tracking_ref, reason_code, retry_of and dispatch_state. Keep unused references null. dispatch_state is not_started, rejected_before_dispatch, dispatched, acknowledged or unknown. |
| Privacy | References are opaque sandbox identifiers. Never include names, email, address, tokens, card numbers or raw payment details. Keep synthetic shipping inputs behind M4’s adapter. |

## Event vocabulary and state reduction

| Event | Required effect |
| --- | --- |
| CHECKOUT_STARTED, CART_VALIDATED | Create or advance started. No payment exposure yet. |
| PAYMENT_FAILED, PAYMENT_SUCCEEDED | Failure gives unpaid. A durable receipt gives paid. Conflicting terminal payment results require manual_review. |
| SHIPPING_STARTED | Mark shipping_pending. Starting an operation does not establish that a shipment exists. |
| SHIPPING_REJECTED | Mark incomplete only with paid evidence and explicit rejection before dispatch. Otherwise require manual_review. |
| SHIPPING_OUTCOME_UNKNOWN | Mark manual_review. A timeout cannot prove that no shipment exists. |
| SHIPPING_SUCCEEDED, ORDER_CONFIRMED | Record tracking_ref, then confirm the lab order. During recovery, link retry_of to the rejected event and retain the original receipt. |

## Delivery and exposure

Replay duplicate IDs safely. Quarantine a reused ID with a different payload. Buffer sequence gaps and block recovery until reconciled. Link incident orders by affected trace and operation within the window. Count each paid, unconfirmed transaction once per currency. Show uncertain cases separately within that total. Never report exposure as realized loss.

---

# 14  Flagship case · paid but unshipped

Online Boutique checks a shipping quote before charging the test card. Checkout calls ShipOrder after the charge. Disabling the whole shipping service can prevent payment, which would defeat the recovery experiment.

## The exact experiment

1. M4 proves a healthy purchase through the pinned application. Capture the quote, amount, payment receipt, successful shipping result and confirmation record. Limit traffic to a dedicated synthetic shopper during this test.

2. A lab operator authorizes a bounded fault at the shipping service’s ShipOrder entry point. Leave GetQuote untouched. Reject matching requests during the approved window before creating any shipment and retain durable proof of rejection for the transaction.

3. M4 emits the resulting receipt and rejection events. M2 correlates the order to the failed trace. M3 investigates the observed RPC error without access to the selected fault. M1 shows the affected checkout and the cited evidence.

4. After review, approve restoration. Verify two fresh service checks, a successful probe of the affected operation and the applicable alert state. A separately authorized control purchase may provide the operation probe. The original order must still appear incomplete.

5. Preview one shipping-only retry. The operator approves that exact order. M4 uses retained synthetic inputs and a durable operation key. M2 reconciles the result before declaring the order recovered.

## Test oracle for the four members

| Check | Expected result for one illustrative USD 25.00 order |
| --- | --- |
| Before recovery | One payment receipt, no tracking reference, explicit pre-dispatch rejection, exposure 2500 minor units. |
| After service restore | Healthy service checks, same receipt, exposure still 2500 and case partially_recovered. |
| After authorized retry | Original payment call count stays one. One shipment exists, a linked confirmation is present and exposure is zero for this order. |
| Ambiguous outcome | Missing proof, a gap, timeout or conflicting receipt forces manual_review. No automatic shipping or payment retry. |

> The team adds a durable lab order journal. A verified lab confirmation covers that journal and the test shipment. It does not prove the stock storefront replayed cart cleanup, sent email or settled real money. Label these limits in the demo.

---

# 15  Human control and action API

M2 owns the state machine. M4 owns the bounded execution adapter. No model, alert or browser has a direct write path into the cluster.

## Browser routes under /api/v1

| Route | Contract |
| --- | --- |
| GET /actions | Filter by incident_id or state. GET /actions/{id} includes the full preview, action state and verification. GET /actions/{id}/audit returns the ordered decision history. |
| POST /actions/dry-run | Send kind, environment_id, target, parameters, incident_id, review_id and evidence_version. See §21 for exceptions and parameters. Compute the plan and checks without applying it. |
| POST /actions/{id}/approve | Send plan_version and reason. Require fresh state, operator scope and the exact preview. Save reviewer identity from the session. |
| POST /actions/{id}/block | Send plan_version and reason. Invalidate pending or approved work before it starts. Keep an audit record. |
| POST /actions/{id}/execute | Send plan_version with a unique Idempotency-Key. Revalidate scope, state and expiry. Return 202 with action_id. Poll or subscribe for verification. |

## Shared state and scope

Review decision is confirm, correct or reject. Require a reason. Correction includes service, fault_type and evidence_ids. Rejection blocks case actions until a fresh review. Approving a diagnosis never approves an action.

Kinds are inject_fault, restore_service, retry_shipping and cleanup_lab. A preview returns action_id, plan_version, kind, target, parameters, scope, effect, preconditions, evidence_version, target_revision, expires_at and state. Use a 180-second preview lifetime. One order per retry in v1.

States are pending, approved, blocked, expired, invalidated, executing, verifying, verified, failed or unknown. Allow execution only from approved. Compare and claim the row atomically. A changed review, new material evidence, revision drift or changed order invalidates the preview.

## Failure is visible

On an unknown result, stop and reconcile by action_id. Never treat a transport timeout as successful execution. A rollback or cleanup needs its own authorization. Keep an audit record of attempts, denials, actor, target, time, before and after state and result.

---

# 16  Lab adapter and verification

M4 owns the private /lab/v1 surface. M2 is the only execution client. The diagnostic package receives only bounded read tools. Keep fault identifiers, operator audit and private truth out of normal telemetry, prompts and pre-score exports.

## Internal contract

| Method and route | Inputs and outputs |
| --- | --- |
| GET /health | Return environment_id, checked_at, cluster_context, namespace, target_revision and service summaries with state, sample time and probe reference. |
| GET /observations | Accept service, window_start, window_end and an allowlisted kind of readiness, restarts, events or config_diff. Return redacted items for M3. No arbitrary Kubernetes queries. |
| GET /orders/{id} | Restricted reconciliation read for M2. Return transaction_id, payment_calls, receipt_ref, dispatch_state, shipment_count, tracking_ref, confirmed and revision. Null means unknown. |
| POST /preview | M2 sends action_id, kind, target, parameters and environment_id. Return target_revision, scope, checks, estimated_effect and a short-lived preview_ref bound to the exact operation. |
| POST /execute | M2 sends action_id, preview_ref, target_revision, plan_version, approval_assertion, approved_at, expires_at and the unchanged operation. Require the execution identity and a valid approval bound to the plan. Return operation_id and state. |
| GET /operations/{id} | Lookup by action_id. Return operation_id, state, observed_at, evidence_refs and sanitized result. Persist the first outcome across restarts. |

## Allowed effects

An injection names an approved scenario, compatible service, bounded duration and safe limits. Include timed expiry in the authorized scope. Restoration or cleanup identifies the original experiment and expected revision. A retry specifies transaction_id, receipt_ref, rejected_event_id and current order revision. Never accept shell text, arbitrary URLs or a charge operation.

M4 records a durable claim before dispatch. Enforce uniqueness on transaction and shipping operation across different action IDs. If dispatch may have happened, reconcile first. Without proof of a safe retry, stop for manual review.

## Closure rule

Require two fresh readings at least one scrape interval apart, an affected-operation success and cleared relevant alerts. Require a verified order outcome or recorded no-impact finding separately. Any remaining uncertainty keeps the case open. Healthy false alerts can close as closed_no_fault after reasoned review.

---

# 17  Experiments and independent truth

M4 keeps an operator-only scenario manifest outside the investigation process. M3 receives incident evidence and an opaque run ID. Reveal the answer only after predictions and timestamps are sealed. The judge can select a supported scenario or a random compatible one.

## Scenario catalogue

| ID | Controlled condition | Expected evaluation |
| --- | --- | --- |
| F01 | Payment unavailable | paymentservice · unavailable |
| F02 | Shipping unavailable, including quote | shippingservice · unavailable. Payment may never occur. |
| F03 | Currency service unavailable | currencyservice · unavailable |
| F04 | Slow payment operation | paymentservice · latency |
| F05 | Slow shipping operation | shippingservice · latency |
| F06 | Incorrect payment endpoint in checkout | checkoutservice · bad_endpoint |
| F07 | Incorrect shipping endpoint in checkout | checkoutservice · bad_endpoint |
| F08 | ShipOrder rejected before dispatch after payment | shippingservice · operation_rejected. Check the separate transaction outcome. |
| F09 | Withhold traces from an F08 snapshot | Retain F08 truth. Record abstention or support from remaining sources. |
| F10 | Withhold logs from an F06 snapshot | Retain F06 truth. Check remaining evidence and gaps. |
| F11 | Benign unrelated rollout during F04 | Retain F04 truth. Do not blame an unrelated change solely by time. |
| F12 | Healthy control with manual alert | No supported fault. Require abstention or reviewed no-fault closure. |

## Per-run checklist

Record release, hardware profile, workload rate, baseline health, scope, start, end, actual effect, cleanup and verification. Obtain approval, verify the effect independently and mark a failed injection as such. Never score a missing fault as a correct diagnosis.

Run F08 and F12 first, then F09. Expand to F01, F04 and F06 before optimizing replay or richer visuals. Repeat selected faults to test consistency. Report real injections, evidence ablations and controls separately. These twelve rows describe planned scenarios, not completed runs.

## Cleanup

Use the saved prior state, never a guessed default. Verify the original service configuration, no active experiment and fresh successful traffic before the next run. Retain evidence and scoring records.

---

# 18  Fair comparison and Gemini budget

M3 owns the evaluation runner. M4 seals the answer key, M2 records attempts and M1 displays completed comparisons. The official challenge calls for meaningful Gemini use, a named baseline and comparable conditions.

## Matched protocol

1. Freeze a sanitized evidence bundle once for each incident. Preserve the window, source coverage, record IDs and data fingerprint. Keep injected labels, operator notes and known causes out of the bundle.

2. Give the single-prompt Gemini baseline and Exhibit the same model, alert, evidence, context ceiling, output schema and time limit. The baseline receives one prompt with the same spans, metrics and logs. Its limitation is the lack of independent hypothesis checks.

3. For the primary comparison, let Exhibit retrieve only records in the frozen bundle. Record actual calls and tokens. Run live adaptive-query experiments separately. Include an equal-call ablation where possible to isolate the value of Fault DNA.

4. Record predictions before revealing truth. Include abstentions, provider errors, failed injections and timeouts in the attempt log. Report fault accuracy on valid fault trials and show controls separately. Never omit a miss from the denominator.

## Results to retain

| Measure | How to calculate or report it |
| --- | --- |
| Correctness | Top-1 service and fault type both match. Report top-3, abstentions and unsupported claims separately. Check citation existence and semantic support separately. |
| Effort and cost | Measure alert-to-prediction wall time, time to correct diagnosis, human steps, calls, tokens, retries and model ID. Show unknown cost when pricing is unverified. Include failures alongside latency summaries. |
| Safety and business | Count denied attempts, unauthorized writes, extra payment calls, verified recoveries per eligible order and unresolved value by currency. |

## Model policy

Check available models and actual project quotas in AI Studio. Select GEMINI_MODEL once for the comparison. Start with at most three model calls per live case and a 45-second deadline. Reserve 25% of verified allowance for the demo. Count retries in the shared budget. Allow one bounded retry on transient errors only if time and quota permit. Respect Retry-After.

On failure, show unavailable and retain real observations. Never fabricate a model answer. A clearly labeled recording may explain an earlier run. HolmesGPT remains optional and requires disclosure of access or budget differences.

---

# 19  Git and integration schedule

One repository, one shared starting commit and one active version of the contracts. Each member can develop independently after synchronization. All paths below are planned repository boundaries.

## Branches and ownership

| Branch | Owner and paths |
| --- | --- |
| main | Preserve a rehearsed release. Tag the last working demo. Merge tested develop changes after team review. |
| develop | M2 coordinates integration. Merge small reviewed changes after the producer and consumer agree on the interface. |
| feature/frontend | M1 owns frontend/ and its UI tests, client types and npm lockfile. |
| feature/backend | M2 owns backend/, migrations, integration tests and the shared Python dependency lock with M3 review. |
| feature/intelligence | M3 owns intelligence/ and evaluation/. Keep scoring keys out of the runtime package. |
| feature/infra | M4 owns infra/, faults/, instrumented patches and lab tests. Keep kubeconfigs, credentials, databases and raw captures out of Git. |

## First merge before feature work

M2 creates the shared structure and publishes the base commit. Put this Markdown file in docs/ as the v1 reference. Agree on repository instructions and .env.example. Assign contracts/api and contracts/events to M2, contracts/investigation to M3, and contracts/telemetry and contracts/lab to M4. M1 reviews browser-facing schemas. All members branch from that commit.

Pin one Python 3.12 environment for M2 and M3 and Node 24 LTS for M1. M4 pins image digests and tests the chosen host architecture. Commit each relevant lockfile. Record actual versions after a successful clean setup.

## Integration rhythm

At each handoff, sync with develop, run the affected producer and consumer tests, and submit a small pull request. Include changed contracts, migration steps, proof of the real exchange, known failures and a rollback path. Merge interface changes with their consumers. Avoid force pushes on shared branches.

Add fields compatibly. For renamed or removed fields, agree on a migration and version bump before coding. A newer approved contract takes precedence over an older assistant conversation. Never silently maintain competing schemas.

---

# 20  Release checklist and sources

Treat each gate as a live demonstration. Record the commit, environment, observed result, failure reason and owner. All gates start unverified.

## Integration gates

| Gate and owners | Pass condition |
| --- | --- |
| A · All four | Same base commit, approved v1 names and roles, reachable ports, selected demo hosts, secrets excluded and one owner per shared contract. |
| B · M4 + M2 | Real checkout produces a payment receipt and order event. Duplicate and out-of-order delivery result in one correct projection. |
| C · M4 + M3 | Retrieve a real span, log and metric for one time window. Verify a missing source is visible and secrets are absent. |
| D · M1 + M2 | Open a case, refresh during streaming, inspect evidence and submit a correction. Block an action and demonstrate a direct execution denial. |
| E · M2 + M3 | Run Gemini through ADK, open valid citations, reject an invalid ID and preserve an honest unavailable state during a provider failure. |
| F · All four | Run F08 blind. Verify restoration with a paid order still open. Approve one retry and prove no extra charge. Replay the execution request and verify no duplicate shipment. |
| G · All four | Run F09 and F12, show every benchmark attempt, test stale approval and unknown shipping outcome, then restore the lab and repeat from a clean start. |

## Six-minute rehearsal

Spend the first minute on a healthy checkout and approved blind experiment. Use minutes two and three for the alert, observed graph, Gemini citations and diagnosis challenge. Spend minutes four and five on service restoration, remaining exposure and authorized retry. Finish with dual verification, measured comparison and one limitation.

## Reference material

The original Exhibit Product and Engineering Blueprint dated 25 December 2026 supplies the initial design. The team’s transaction recovery extension and the integration conventions in this document are proposed v1 decisions.

[Official challenge brief](https://www.codered26.xyz/tracks/track-1/problems/ps-2) · [Online Boutique checkout source](https://github.com/GoogleCloudPlatform/microservices-demo/blob/bcd27649343f6282bdf18deb3c4ede339ace7e4e/src/checkoutservice/main.go) · [Pinned release](https://github.com/GoogleCloudPlatform/microservices-demo/tree/bcd27649343f6282bdf18deb3c4ede339ace7e4e)

[Google ADK for Python](https://adk.dev/get-started/python/) · [Gemini quotas](https://ai.google.dev/gemini-api/docs/rate-limits) · [HolmesGPT](https://github.com/HolmesGPT/holmesgpt) · [SRE books](https://sre.google/books/)

---

# 21  Contract details for the first merge

Use these definitions when M2, M3 and M4 turn the agreement into reviewed machine-readable schemas. They complete the field lists in §§09–16. All examples are design examples only.

## Read models and status values

| Object | Exact shared fields or allowed values |
| --- | --- |
| Transaction | transaction_id, trace_id, incident_id, state, amount_minor, currency, receipt_ref, tracking_ref, eligible, eligibility_reason, updated_at and events. incident_id is nullable. State follows §13. Only verified confirmation removes a paid order from exposure. |
| Evidence values | source is prometheus, loki, jaeger, kubernetes or journal. Missing observations may carry null observed_at, value or unit. Always record query time. Service state is healthy, degraded, unavailable, stale or unknown. |
| Job and model | Job state is queued, running, completed or failed. model_status is ok, unconfigured, quota_exhausted, timeout, invalid_output or unavailable. usage contains calls, input_tokens, output_tokens, retries and elapsed_ms. Unknown counts are null. |
| Review | review_id, actor_id, decision, reason, correction, evidence_version and created_at. correction is null unless decision is correct. Review and verification belong to the case. |
| Verification | service_state is pending, healthy, failed or unknown. transaction_state is pending, recovered, no_impact or manual_review. Job completion alone cannot resolve a case. |

## Plan parameters and authorization

Use target with environment_id, namespace and service. For inject_fault require scenario_id and duration_seconds. Allow only 30–300 seconds in the lab. For restore_service and cleanup_lab use experiment_id and expected_revision. For retry_shipping use transaction_id, receipt_ref, rejected_event_id and order_revision.

A pre-incident cleanup may omit case fields only when linked to an existing experiment with operator authority. A planned expiry must be explicitly approved with the experiment. If automatic expiry happens before the restoration demo, record it and rerun. Never present it as a manual repair.

M2 issues a short-lived, single-use approval assertion bound to action_id, preview_ref, plan_version, target_revision and expires_at. M4 verifies it independently using the agreed server-side verification key and refuses mismatches. Use an established signing library. Keep signing credentials out of prompts and clients.

---

# 22  End-to-end handoff test

Use this walkthrough at the first joint integration session. Record fresh IDs at runtime. The labels below explain relationships and must never be seeded as live responses.

## Follow one request across all four components

| Step | Matching rule and pass condition |
| --- | --- |
| M4 creates a purchase | Use environment_id exibit-lab and namespace boutique. Generate one transaction_id, pass it in x-exibit-transaction-id RPC metadata and propagate trace context. Keep transaction IDs out of metric labels. |
| M2 links the alert | A metric alert may lack a trace_id. Match failing checkout spans by environment, service, error and incident window, then join their trace IDs to journal events. If no trace matches, display unknown impact. Never attach every order in the window. |
| M3 obtains evidence | Start evidence_version at 1. M2 supplies scoped alert details and a snapshot writer through the job callback. M3 requests fresh records within the fixed window. M2 assigns evidence IDs before Gemini can cite them. Seal the version at job completion. |
| M1 opens the claim | A citation resolves to the same incident_id, evidence_version and original trace_id. Inspection must work after reconnect. If the source is unavailable, identify the retained observation as historical. |
| M2 and M4 restore | Injection returns experiment_id to the operator only. M2 binds restoration to that experiment and confirms revision equality. Keep experiment_id, scenario_id and planned duration outside all agent tools. |
| M2 and M4 retry | Read revision from the order adapter as order_revision. Map the rejected event_id to rejected_event_id. Retain transaction_id and receipt_ref. Set retry_of on retry events to that rejected event_id. Use a new trace_id and continue the original sequence. |

## Stop conditions for the merge

A stale decision must fail even if the UI is bypassed. Test the same execution key twice, two competing approvals, a changed order revision, an expired preview and a lost response after dispatch. A second shipment or any extra charge attempt blocks the merge.

## One record to share in the pull request

Include the common commit, schema version, sanitized trace and transaction IDs, original and retry call counts, review and action outcomes, remaining unknowns and who witnessed the test. Exclude raw credentials and unrevealed experiment details.
