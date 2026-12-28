# Exhibit V2 — Product integration and commercial roadmap

**Plan for tomorrow · 29 December 2026 · Proposed work**

The first milestone is a working demonstration that a second product can use Exhibit without changes to the investigation or recovery code. Keep V1 available for the hackathon demo. Start a separate Git branch named `v2/integrations` and use a disposable database and synthetic events.

## Tomorrow’s demo

Replay a checkout where payment succeeded and shipping was explicitly rejected. Then import a subscription workflow where payment succeeded and account activation failed. Show both incomplete transactions in Exhibit, each with its own event history, failed step and evidence. Add the second workflow using only a configuration file and event fixtures.

The first day covers detection and inspection. Recovery remains disabled for V2 until a customer adapter can independently verify the business outcome. A missing confirmation alone cannot establish that an operation failed.

## Build in this order

- [x] **1. Define the contract.** Add versioned workflow definitions and events under `backend/app/v2/`. Start with ordered steps. Reject duplicate step names, unknown operations and unsupported versions. Pin each transaction to its original workflow version.
- [x] **2. Ingest events.** Add an authenticated `POST /api/v2/events` endpoint. Derive workspace and source from the integration credential. Persist events separately from the V1 checkout ledger. Deduplicate by workspace, source and event ID. Accept identical replays and reject conflicting payloads with HTTP 409.
- [x] **3. Derive transaction state.** Group events by workspace, workflow and transaction ID. Use sequence numbers to rebuild history when events arrive late. Flag gaps or conflicting outcomes for review. Preserve successful steps and distinguish a definitive rejection from a timeout.
- [x] **4. Expose a read-only view.** Add `GET /api/v2/transactions` and a detail endpoint scoped to the signed-in workspace. Display the ordered timeline, evidence references and reason for the current state. Keep this view behind a V2 feature flag. Leave V1 approval and execution routes untouched.
- [x] **5. Prove portability.** Add two workflow files and a fixture replay command under `examples/v2/`. Document setup, expected output and cleanup. Run the same tests against both workflows, then run V1 regression checks.

**Status, 28 December 2026.** All five steps are built on `v2/integrations`. See the [walkthrough, states and current limits](../examples/v2/README.md). The routes, tables and screen exist only when `EXHIBIT_V2=1`, and the acceptance table below is covered by [test_v2.py](../backend/tests/test_v2.py). Recovery is still disabled for V2.

## Example contract

Proposed workflow file for a subscription product

```yaml
id: subscription
version: 1
steps: [payment, activation]
```

Example second event, following a successful payment

```json
{
  "event_id": "evt-002",
  "transaction_id": "sub-104",
  "workflow": "subscription",
  "workflow_version": 1,
  "sequence": 2,
  "operation": "activation",
  "status": "rejected",
  "occurred_at": "2026-12-29T09:15:00Z",
  "evidence_ref": "fixture://activation/evt-002"
}
```

Use opaque references to evidence. Exclude credentials, payment details and customer personal data. Treat references as identifiers and never fetch arbitrary URLs from incoming events.

## Acceptance tests

| Input or action | Expected result |
|---|---|
| Payment succeeded, shipping rejected | Checkout shows incomplete with payment preserved |
| Payment succeeded, activation rejected | Subscription shows incomplete without a new code branch |
| Every configured step succeeded | Transaction shows complete |
| Timeout or missing sequence | Outcome stays uncertain and recovery is unavailable |
| Event 2 arrives before event 1 | History converges to the same state as ordered delivery |
| Same event delivered twice | One stored event and one timeline entry |
| Same event ID with changed content | HTTP 409 and original evidence preserved |
| Another workspace uses the same transaction ID | Independent records with no cross-workspace reads |
| New workflow version imported | Existing transactions retain their original definitions |
| V2 flag disabled | V1 checkout, review and recovery behavior remains unchanged |

Run `make test`, `npm --prefix frontend test`, `npm --prefix frontend run typecheck` and `npm --prefix frontend run build`. Record results and save a short walkthrough of both fixtures. If time runs short, finish the API and replay tests first and leave the UI explicitly open.

## After tomorrow

1. **Connect existing systems.** Add a read-only customer-hosted connector for OpenTelemetry and Prometheus. Map trace IDs to transaction evidence and pass scoped evidence to Gemini. Support webhooks before adding Node.js and Python SDKs.
2. **Make recovery reusable.** Extract the shipping sandbox behind a common adapter with preview, approval, execution and independent outcome verification. Require a fresh state check, a durable idempotency key and an audit record. On uncertain execution, reconcile before any further attempt. Prove the contract with a second sandbox adapter for subscription activation.
3. **Enable self-service setup.** Add workspace roles, credential rotation, workflow import, connection diagnostics and a guided test incident. Verify isolation before onboarding external customers.
4. **Measure onboarding.** Have a developer integrate a third sample application using the guide alone. Record setup time, required application changes, missed events and any Exhibit core edits.

### Automatic linking of incidents with a shared root cause

**Built for V1 incidents, 28 December 2026.** Rules in [linking.py](../backend/app/linking.py), acceptance test in [test_linking.py](../backend/tests/test_linking.py). V1 separates environments only as simulated or cluster. Refused-order cases are not linked, because each has its own retry protection.

- Compare incidents in the same environment with overlapping timelines and a dependency between affected services. Link them automatically when traces and change records point to the same specific fault. A shared service name or matching AI diagnosis alone should prompt reviewer confirmation.
- Preserve each case and its evidence. Show the suspected common cause and supporting records in both cases. Let reviewers unlink unrelated incidents.
- Allow only one active recovery operation across linked cases. Verify each service independently before closing its incident.
- Acceptance test: a payment port change causes payment and checkout alerts. Both cases link to the same change, concurrent fix requests start only one operation, and checkout stays open if it still times out. An unrelated checkout failure remains separate.

## Commercial roadmap

**Proposed work, separate from the first integration milestone.** Start with e-commerce, subscriptions and marketplaces. The first customer should be able to connect an existing application, find a paid but unfinished transaction, inspect the evidence and assess a recommendation without granting write access.

| Phase | Deliverable | Exit test |
|---|---|---|
| 1 · Portability | The two read-only workflows above | Both pass the same contract tests and V1 remains usable |
| 2 · Private pilot | Admin-approved workspaces, read-only connector, Shadow Mode and Trust Center | Two organizations with overlapping IDs cannot access each other’s data. A pilot runs with no production writes |
| 3 · Controlled recovery | Customer policies, approval gates and independent verification | A second sandbox adapter passes duplicate, stale approval, unknown outcome and revocation tests |
| 4 · Commercial release | Billing, regional operations, support and security review | Restore a backup, exercise incident response and verify isolation under load before onboarding production customers |

### Company access and subscription approval

Build three surfaces with different permissions.

- **Public website.** Explain supported workflows, integration requirements, data handling, indicative plans and limitations. Offer documentation, sign-in and a request-access form. Collect a verified work email, company name and primary use case. Make website, industry, size, provider, monitoring stack and approximate transaction volume optional.
- **Exhibit admin portal.** Review requests, ask for information, approve or reject with a recorded reason, select a plan, set limits and trial expiry, review usage and suspend or reactivate access. Keep subscription history. Platform administration alone grants no access to customer transactions, raw evidence or recovery approvals.
- **Customer portal.** Invite colleagues, assign roles, register environments, connect telemetry, import workflows and review incidents, exposure, transactions, approval requests, recovery history and usage.

**No payment processing in the pilot.** A verified request starts pending. Approval provisions one workspace and activates its trial or subscription. Repeated approval must reuse that workspace. Rejection grants no access. Suspension or expiry must stop ingestion, new investigations and execution, revoke active access and invalidate unexecuted plans. Keep audit records under the agreed retention policy. Reactivation requires a new access check and never revives old approvals. Later, verified billing events can use the same entitlement service with replay protection.

| Proposed entitlement | Trial | Professional | Enterprise |
|---|---|---|---|
| Environments / members | 1 / 3 | 5 / 20 | Contract limits |
| AI investigations | Limited quota | Higher quota | Negotiated quota |
| Monitoring and Shadow Mode | Included | Included | Included |
| Custom workflows | Limited | Enabled | Enabled |
| Recovery | Disabled | Policy-controlled | Policy-controlled |
| Two-person approval | No execution | Supported | Supported |
| Enterprise SSO / self-hosting | Neither | Optional SSO | Both planned |

Validate limits and pricing through pilot interviews and measured costs. A plan can enable a capability. Only customer policy and a valid approval can authorize a particular recovery.

### Customer onboarding and connector

1. **Register an environment.** Identify the workspace, region and staging or production scope. Issue a short-lived enrollment credential. Exchange it for a revocable connector identity bound to one workspace and environment. Rotate credentials and record heartbeats, version and last successful sync.
2. **Connect read-only sources.** Run a lightweight connector inside the customer network. Use outbound HTTPS, narrowly scoped service accounts and explicit source allowlists. Start with Kubernetes, Prometheus, OpenTelemetry, Loki and Jaeger. Add CloudWatch, Google Cloud Monitoring and Azure Monitor after validating demand.
3. **Check compatibility.** Show available, missing, stale and unauthorized sources separately. Check metrics, logs, service dependencies, trace linkage, business events and independent verification. Explain the minimum permission or instrumentation needed for each unavailable feature. An unavailable source must never appear healthy.
4. **Map business events.** Start with authenticated webhooks and the REST contract above, then provide Python and Node.js SDKs. The workflow builder should import, validate, version and preview ordered steps against sample events. Use stable correlation IDs and authoritative receipts. Telemetry alone cannot prove a charge or shipment.
5. **Validate without writes.** Replay a synthetic incident, verify redaction, inspect a correlated timeline and start Shadow Mode. A separate, explicitly authorized adapter is required for future recovery. Keep fault injection, cluster administration and operator credentials out of the customer connector and AI tools.

After checkout and subscriptions, evaluate booking, insurance and transfer workflows with domain specialists. Each requires its own authoritative outcome checks. Never infer permission to retry a financial transfer from a timeout.

### Trust Center and access controls

| Role | Default scope |
|---|---|
| Workspace owner | Subscription, membership, integrations and policy management |
| Organization admin | Team, connector and environment administration |
| Engineer | Investigate, correct causes and propose recovery |
| Approver | Inspect evidence and approve or reject within policy |
| Viewer | Read permitted incidents and reports |

Enforce permissions server-side. Derive tenant identity from verified sessions and integration credentials. Scope database queries, caches, background jobs, event streams, model context, evidence storage and exports to the authorized workspace and environment. Test cross-tenant reads and writes, including guessed IDs and revoked sessions. Ownership does not confer blanket recovery permission.

- **Trust Center.** Display effective permissions, connector health, data destination and region, retention, configured filters, AI sharing, recent access and recovery policy. Allow credential rotation, revocation, export and deletion requests.
- **AI transparency.** Explain which sources were requested, returned, unavailable or excluded. Show an authorized view of the sanitized model input, model version, usage, supporting and conflicting evidence, uncertainty and human corrections. Keep customer history isolated. Treat incoming telemetry as untrusted data. Model output cannot invoke execution.
- **Data minimization.** Allowlist fields and redact locally before export. Exclude credentials, payment details and personal data. Support a mode with no external AI transmission. Keep the free-tier lab synthetic. Review provider terms, retention, residency and contractual requirements before handling customer data.
- **Emergency controls.** Allow an authorized customer to pause new executions, disable AI transmission, disconnect sources and invalidate outstanding approvals independently. Recheck policy at dispatch. Reconcile in-flight actions by operation ID instead of assuming cancellation.
- **Audit trail.** Record actor, time, workspace, evidence references, model and policy versions, decision, reason, action ID and independent result. Plan tamper-evident, access-controlled storage and export. Test that changes to recorded history are detectable.

### Earn trust before execution

**Shadow Mode.** Offer a configurable read-only pilot, for example 14 days. Compare timestamped recommendations with later operator actions and verified outcomes. Report observed incidents, investigation coverage, incomplete transactions, outstanding exposure by currency, accepted and corrected recommendations, blocked proposals, unresolved cases and actual writes. Require zero writes. Keep unreviewed cases visible and avoid claiming hypothetical savings.

**Recovery eligibility.** Show each check and the evidence behind it. Separate eligible for review, missing evidence, blocked and manual reconciliation. Require confirmed payment, explicit failure before dispatch, duplicate protection, healthy dependencies, clear relevant alerts, fresh evidence and valid human authorization. A timeout or unknown outcome must block retry. Show the exact step, scope, maximum side effects, expiry and independent verification method in the preview.

**Policy and approval.** Let customers restrict actions by environment, workflow, transaction count, currency and exposure threshold. Require a different approver from the proposer for high-risk actions and two distinct approvers when policy requires it. Bind approvals to the exact preview and policy revision. A changed plan, expired approval, revoked role or new conflicting evidence invalidates execution. A permitted retry must preserve successful steps.

**Incident replay.** Reconstruct what was known at each point using recorded observation times. Show fault propagation, competing hypotheses, accepted or corrected diagnosis, service restoration, eligibility changes and independently verified business outcomes. Replay has no connection to execution credentials.

### Standout experiment — test a recovery policy against past incidents

Before enabling a policy, let a customer run the existing and proposed rules side by side on the same historical incidents. Use only evidence that existed at each decision time. For every changed decision, show the exact rule and evidence responsible. Include cases with missing or contradictory evidence.

| Replay case | Required behavior |
|---|---|
| Payment confirmed, shipping explicitly rejected, all health checks clear | May propose shipping only, subject to approval |
| Shipment reply lost or tracking uncertain | Block retry and request reconciliation |
| Second approval arrives after policy change | Invalidate the prior preview |
| Customer has paused execution | No dispatch, even with earlier approvals |

Show newly allowed, newly blocked, unchanged and unassessable cases. Flag any known unsafe case that becomes eligible and prevent policy activation until reviewed. Replaying a policy must never call an execution adapter. This gives a customer a concrete way to evaluate risk before granting permissions.

### Measure customer outcomes

**Recovery gap built for V1, 28 December 2026.** Calculated in [recovery_api.py](../backend/app/recovery_api.py) and shown on Business recovery and the incident timeline. The cohort is every order linked to the incident. Without orders, the gap only counts up to the last impact measurement. Refunds and cancellations are not tracked yet.

Define the **Business Recovery Gap** for a fixed affected cohort as the elapsed time from verified service restoration to verified resolution of the last affected transaction, floored at zero. Use UTC and publish the cohort definition. If restoration is unknown, show unavailable. If transactions remain open after restoration, show a running duration, unresolved count and oldest outstanding transaction. Track refunds, cancellations and fulfilled orders separately.

If service returns at 10:08 UTC and the final affected transaction is verified at 10:37 UTC, the gap is 29 minutes. Report outstanding exposure by currency separately from realized loss. Track diagnosis time, human correction rate, missing evidence, false positives, duplicate side effects and model cost alongside the gap.

### Production engineering and ownership

Retain Next.js and FastAPI. Keep SQLite for the local lab. For shared deployments evaluate PostgreSQL with tenant-aware access controls, OIDC and MFA, durable background jobs, encrypted object storage and managed secrets. Introduce Redis only where measurements justify caching. Plan regional data boundaries, backup and restore drills, load tests, rate limits, deletion and retention enforcement, customer incident notification and independent security review. Offer managed deployment first and evaluate customer-hosted deployment for enterprise requirements.

| Owner | Next work after the first milestone |
|---|---|
| Member 1 | Registration, admin and customer portals, onboarding wizard, Trust Center, eligibility and recovery gap views |
| Member 2 | Workspace isolation, identity, entitlements, event contract, recovery policies and audit records |
| Member 3 | Evidence-linked AI explanations, usage reporting, Shadow Mode comparisons and historical evaluation |
| Member 4 | Read-only connector, permission checks, source redaction, integration examples, replay isolation and pilot measurements |

Agree on workspace identity, event schemas, permission checks and failure behavior before parallel implementation. Keep the pilot behind a feature flag. Require a third-party onboarding exercise, tenant isolation tests and V1 regression results before expanding access.

### Design references

- [AWS tenant isolation](https://docs.aws.amazon.com/whitepapers/latest/saas-architecture-fundamentals/tenant-isolation.html) and [OpenTelemetry Collector security](https://opentelemetry.io/docs/security/config-best-practices/)
- [Gemini API terms](https://ai.google.dev/gemini-api/terms) and [Datadog remediation guardrails](https://docs.datadoghq.com/bits_ai/bits_remediation/guardrails/)
- [Dynatrace Business Flow](https://docs.dynatrace.com/latest/observe/business-flow) and [AWS Step Functions redrive](https://docs.aws.amazon.com/step-functions/latest/apireference/API_RedriveExecution.html)

## Existing code to consult

- [Checkout ledger](../backend/app/purchases.py) and [ledger tests](../backend/tests/test_checkout_ledger.py)
- [Approval and execution](../backend/app/action_api.py) and [shipping verification](../backend/app/shipping.py)
- [Recovery UI](../frontend/src/components/live/order-recovery.tsx) and [sandbox prerequisites](../faults/guard/recovery/README.md)

V1’s shipping adapter is lab-specific. The V2 demo establishes configurable event tracking only. Each real customer still needs an authorized event source and an operation-specific recovery contract.
