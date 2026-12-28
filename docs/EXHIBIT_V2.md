# Exhibit V2 — Production integration and incident recovery

Exhibit connects to an existing application, maps its services, investigates failures and helps an engineer deploy a verified fix. The first release targets teams running microservices across managed platforms, self-hosted infrastructure or both. A customer can start with one service and add dependencies as they connect more sources.

## Current foundation

- The [V2 event API](../backend/app/v2/api.py) accepts authenticated workflow events and scopes reads to a workspace. [Versioned workflows](../backend/app/v2/contract.py) preserve completed steps and distinguish a rejection from an unknown outcome.
- The [Prometheus connector](../integration/prometheus_connector.py) sends selected service metrics. Its latest snapshots support monitoring. The investigation engine still needs a workspace-scoped path to request historical evidence.
- The [investigator](../backend/app/orchestrator.py) supports Gemini and OpenAI. Compact mode collects evidence before one diagnosis request. Agent mode can select tools. Claude, Git integration, the CLI and customer code deployment are planned.
- V1 has [incident linking](../backend/app/linking.py) and [reviewed recovery](../backend/app/cases.py). V2 needs environment-specific identity and independent verification before those controls can apply to a customer deployment.

## Planned architecture

```mermaid
flowchart LR
  Developer --> CLI[Exhibit CLI]
  CLI -->|Enroll| API[Exhibit API]
  CLI -->|Configure| Connector[Customer connector]
  Connector -->|Outbound HTTPS| API
  Git[Git provider] -->|Authorized revisions| Map[Service map]
  Connector -->|Runtime evidence| Map
  Alerts[Alerts and events] --> API
  API --> Jobs[Investigation worker]
  Map --> Jobs
  Jobs -->|Scoped requests| Connector
  Connector --> Sources[Logs metrics traces and changes]
  Sources --> Connector
  Jobs -->|Redacted evidence| Model[Claude Gemini or OpenAI]
  Model -->|Cited causes| Review[Engineer review]
  Review --> Test[Isolated dry run]
  Test -->|Approved patch| PR[Git pull request]
  PR --> CI[Customer CI and deployment]
  CI --> Verify[Verify service and workflow]
  Verify --> API
```

The CLI installs configuration once. A supervised connector runs independently of the developer's terminal. It polls Exhibit for authorized evidence requests or maintains an outbound connection. The API never needs an inbound route into the customer's network. The connector accepts typed read requests for registered services and time windows. Repository writes use a separate Git identity.

## Implementation sequence

### 1. Connect a project

A workspace owner registers the application and environment, then creates a scoped API key in Exhibit. Proposed CLI commands are `exhibit init`, `exhibit connect` and `exhibit doctor`. Installation should work from a project root and be safe to repeat.

- Generate a reviewable manifest with service names, repository paths and source aliases. Keep keys in a secret manager or OS credential store. Exchange the enrollment key for a revocable connector credential. Never include credentials in Git, command arguments or diagnostics.
- Configure the connector as a managed process. Show last contact, version, permissions and source health. Allow a customer to rotate credentials and disconnect one environment.
- Connect Vercel and Render deployments and logs where authorized. Use OpenTelemetry and Prometheus for request paths and metrics. Support Loki, Jaeger and Kubernetes when present. For Redis, databases, payment and AI providers, start with application spans and approved operational metrics. Keep customer records, query parameters and prompt bodies out of exports.

**Acceptance.** A developer connects an existing project using the guide, closes the terminal and sees fresh data. A revoked key stops access. Missing permissions identify the affected source and the minimum access needed.

### 2. Connect Git and build the service map

Start with a GitHub App installed on selected repositories. Read repository metadata and contents with least privilege. Map each deployed service to its repository, directory, environment and exact commit SHA using deployment records. Refresh affected entries on authenticated push and deployment events.

- Inspect dependency manifests, deployment definitions, routes, client calls and queue bindings. Support monorepos and services spread across repositories. Parse files without executing repository code. Exclude secrets, generated files and vendor directories.
- Record each directed dependency with its evidence. A code reference identifies a possible edge. A matching trace confirms an observed call. Show unresolved targets, stale revisions and disagreements for human correction.
- Extract only relevant source ranges for an incident. Cite repository, commit, path and line range. Keep a link to the deployed revision even after the branch advances. Send only approved, redacted excerpts to the selected model.

**Acceptance.** A frontend calls an API that uses Redis and a database. The map shows the observed request path and links the API to its deployed commit. A newer unshipped commit does not replace the incident's source citations. A disconnected repository stops supplying code.

### 3. Detect incidents and collect evidence on demand

Accept authenticated alerts, application errors and deployment events. Deduplicate deliveries and scope each incident by workspace, environment, service and time. Preserve the original alert and correlation IDs.

- Give the selected model the alert, relevant service map and source availability. Let it request logs first, then traces, request timings, events, code or deployment changes when needed. Batch related reads and reuse evidence within the incident.
- Use a bounded request budget. Start with a compact diagnosis when the initial evidence is sufficient. Allow a limited follow-up when it would distinguish competing explanations. Record requested, missing and excluded sources. Stop at the budget and ask the engineer what to inspect next.
- Rank up to three plausible causes. For each, show supporting and conflicting evidence, uncertainty and the affected service. Cite exact log records, trace spans, changes and source ranges. Validate references and measurements before display. Mark unsupported claims as hypotheses.

**Acceptance.** A log-only failure needs no trace query. A downstream timeout triggers a trace lookup and a targeted Git read. A missing source produces an explicit gap. The system can return fewer than three causes when the evidence is weak.

### 4. Review the diagnosis and test the fix

The SRE inspects the evidence, accepts, corrects or rejects the diagnosis and proposes a patch or configuration change. Record the reasoning. Build a preview against the deployed revision with the exact diff, affected services, test plan, expected outcome and rollback procedure.

Run the dry run in an isolated checkout or staging environment with restricted credentials. Validate the patch, run targeted tests and replay the failing request where safe. Show the outputs and any skipped checks. A failed check, changed base commit or new contradictory evidence blocks the proposed change until reviewed again.

**Acceptance.** The reviewer can trace a proposed edit to the cited source. A failed test leaves production untouched. A changed diff invalidates the earlier preview and approval.

### 5. Deliver and verify the fix

**Proposed default for the first pilot.** After a successful dry run and explicit approval, Exhibit creates a branch and pull request using a separately authorized Git identity. The customer's CI and branch protection govern merging and deployment. Decide with each customer whether to permit automatic merge or deployment under a specific policy.

- Automate status tracking from the pull request through build, deployment and health checks. Bind the approved patch to its base revision, target environment and expiry. Deduplicate deliveries and reconcile uncertain results before retrying.
- Verify the deployed SHA, repeat the failed request safely and compare error rates and latency with the baseline. Keep the incident open if any affected service still fails. Record the deployment, verification and rollback outcome.
- For linked incidents, allow one active fix for the shared fault. A matching timestamp alone is insufficient. Require a shared change or direct evidence of propagation. Verify each affected service independently.

**Acceptance.** An approved fix reaches the intended environment through the customer's pipeline. A failed build stops deployment. A successful deployment with persistent errors leaves the incident open.

### 6. Connect service health to business outcomes

Use optional workflow events to connect technical failures to customer impact. A streaming application can track sign-in, entitlement and playback. A booking service can track availability, reservation and confirmation. Link events using opaque transaction and trace IDs. Keep authoritative receipts separate from telemetry.

Show affected requests, incomplete workflows and time to customer recovery. A service can recover while a workflow remains unresolved. Any business retry requires a separate operation-specific adapter, duplicate protection and independently verified state.

**Acceptance.** Two applications with different workflows use the same integration contract. A timeout remains uncertain until reconciled. A shared service outage can affect several workflows without replaying successful operations.

## Pilot and release gates

1. **Read-only pilot.** Connect an existing application across at least two hosting providers. Verify source permissions, Git attribution, service mapping, tenant isolation and evidence quality. Measure setup time, missing data and model cost.
2. **Controlled changes.** Test the complete path from an alert to an approved pull request and verified deployment in a customer-authorized staging environment. Exercise stale approvals, failed checks, duplicate events and rollback.
3. **Production rollout.** Require customer policy, independent outcome checks, revocation, audit export and backup restoration. Measure recovery time, unresolved workflows and false diagnoses before expanding automation.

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
- **Data minimization.** Allowlist fields and redact locally before export. Exclude credentials, payment details and personal data. Support a mode with no external AI transmission. Review provider terms, retention, residency and contractual requirements before handling customer data.
- **Emergency controls.** Allow an authorized customer to pause new executions, disable AI transmission, disconnect sources and invalidate outstanding approvals independently. Recheck policy at dispatch. Reconcile in-flight actions by operation ID instead of assuming cancellation.
- **Audit trail.** Record actor, time, workspace, evidence references, model and policy versions, decision, reason, action ID and independent result. Plan tamper-evident, access-controlled storage and export. Test that changes to recorded history are detectable.

### Earn trust before execution

**Shadow Mode.** Offer a configurable read-only pilot, for example 14 days. Compare timestamped recommendations with later operator actions and verified outcomes. Report observed incidents, investigation coverage, incomplete transactions, outstanding exposure by currency, accepted and corrected recommendations, blocked proposals, unresolved cases and actual writes. Require zero writes. Keep unreviewed cases visible and avoid claiming hypothetical savings.

**Recovery eligibility.** Show each check and the evidence behind it. Separate eligible for review, missing evidence, blocked and manual reconciliation. For business retries, require authoritative evidence of the prior outcome, explicit failure before dispatch, duplicate protection, healthy dependencies, fresh evidence and valid human authorization. A timeout or unknown outcome must block retry. Show the exact step, scope, maximum side effects, expiry and independent verification method in the preview.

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
| Member 1 | Registration, customer portal, onboarding, service map, diagnosis review and deployment status |
| Member 2 | Workspace isolation, identity, entitlements, event contract, deployment approvals and audit records |
| Member 3 | Evidence selection, Claude integration, cited diagnoses, usage reporting and Shadow Mode comparisons |
| Member 4 | CLI, Git integration, service mapping, connector permissions, source redaction and pilot measurements |

Agree on workspace identity, event schemas, permission checks and failure behavior before parallel implementation. Keep the pilot behind a feature flag. Require a third-party onboarding exercise, tenant isolation tests and V1 regression results before expanding access.

### Design references

- [AWS tenant isolation](https://docs.aws.amazon.com/whitepapers/latest/saas-architecture-fundamentals/tenant-isolation.html) and [OpenTelemetry Collector security](https://opentelemetry.io/docs/security/config-best-practices/)
- [Gemini API terms](https://ai.google.dev/gemini-api/terms) and [Datadog remediation guardrails](https://docs.datadoghq.com/bits_ai/bits_remediation/guardrails/)
- [Dynatrace Business Flow](https://docs.dynatrace.com/latest/observe/business-flow) and [AWS Step Functions redrive](https://docs.aws.amazon.com/step-functions/latest/apireference/API_RedriveExecution.html)

## Existing code to consult

- [Checkout ledger](../backend/app/purchases.py) and [ledger tests](../backend/tests/test_checkout_ledger.py)
- [Approval and execution](../backend/app/action_api.py) and [shipping verification](../backend/app/shipping.py)
- [Recovery UI](../frontend/src/components/live/order-recovery.tsx) and [sandbox prerequisites](../faults/guard/recovery/README.md)

Keep business-operation recovery separate from source-code deployment. Each customer must authorize the relevant adapter and verification method.
