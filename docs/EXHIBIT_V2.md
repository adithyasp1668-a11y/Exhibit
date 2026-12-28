# Exhibit V2 — Production integration and incident recovery

Exhibit connects to an existing application, maps its services, investigates failures and helps an engineer deploy a verified fix. The first release targets teams running microservices across managed platforms, self-hosted infrastructure or both. A customer can start with one service and add dependencies as they connect more sources.

## What to ship first

Hybrid is the first working path. The product connects deployment evidence to customer outcomes. An engineer should be able to answer three questions. What failed? Which tested revision restored service? Which customer operations still need attention?

**Baseline at 7c8a9ae.** The V2 API accepts events and service snapshots and reads transactions and snapshots. It does not expose recovery writes. The isolated CustomWorks catalogue is a candidate for service verification. Confirm availability and permission with the owner. The documented Kubernetes viewer observes HTTP telemetry and lacks database spans, automatic case creation, model invocation and remediation. Its Apple Silicon instructions have not been verified here on Windows. The repository does not establish that this is the team's intended website.

**Two honest proofs.** Prefer one complete authorized workflow. If the second site only supports catalogue reads, use it to show a real failed request and verified deployment. Use Boutique separately to show an approved shipping-only recovery with one payment, one shipment and no additional charge. Keep their IDs, screenshots and claims separate. Do not infer a purchase from a catalogue request.

### Ownership for this sprint

| Lead | Exclusive write area | First deliverable | Handoff |
|---|---|---|---|
| M1 Frontend | frontend/ and UI tests | One incident with a blocked state and evidence links | F04, F24–F28, F41–F42, F89 |
| M2 Backend | backend/app/v2/, routes, migrations, shared contract and integration branch | One tenant-scoped event, one incident and a published API schema | F02, F06–F10, F29–F31, F37–F38, F40, F43, F53, F86 |
| M3 Investigation | backend/intelligence/, backend/v2_investigation/ and agreed investigation adapter | One cited hypothesis and a restricted change proposal | F16–F23, F59, F84–F85, F87–F88 |
| M4 Infrastructure | integration/, isolated infrastructure and runbook | One redacted observation, target revision and independent verification check | F01, F03, F05, F11–F15, F32–F36, F39, F44–F45, F82, F90–F91 |

## Shared sprint brief

Work from the same agreed revision of origin/main. The reviewed baseline is 7c8a9ae. Check for newer team work, read repository instructions, docs/EXHIBIT_V2.md and integration/customworks/README.md, and record the base SHA. Protect uncommitted edits. Use one writer per file on separate local branches. A second assistant may review tests. M2 owns integration and publishes the shared contract. No direct main changes, new repositories, external push, production data or deployment credentials. A separate customer repository is undecided. No live changes, fault, order, model data transfer or recovery without specific authorization. Prior approvals are spent.

**Goal.** Show an actual incident, an evidence-backed diagnosis, a tested correction, human approval, automated deployment to an authorized target and independent verification. Check customer recovery separately. A dry run, merged PR, expired fault or green pod alone does not prove resolution. No simulated runtime answers. Fixtures belong in tests only.

**Clock.** Plan for 13 hours from team kickoff, conservatively rounded down from the last 14-hour update. Check the actual deadline now. Use the remaining-time column if less time remains. Preserve the final two hours. Drop optional work before dropping safety checks.

| Time left | Output and handoff |
|---|---|
| 13 to 12.5 h | M1 names a customer-visible check. M2 shares schemas and one test payload. M3 agrees evidence fields. M4 confirms the target, deployed revision and restore path. |
| 12.5 to 10 h | M4 supplies one real permitted observation. M2 exposes it. M3 returns one cited finding. M1 shows it. If the second site is unavailable, use Boutique. |
| 10 to 7 h | Join the incident, explanation and exact diff. Demonstrate a blocked retry on an unknown outcome. Freeze the API. |
| 7 to 4 h | Test the isolated patch, denial and expiry. Only if approved, deploy the exact tested revision and verify the failed request again. |
| 4 to 2 h | Check independent business evidence, duplicate protection and V1 regression. Merge reviewed work on the agreed integration branch. Freeze features. |
| Last 2 h | Rehearse a restart, save sanitized evidence and fix blockers only. Record every untested claim. |

**Interfaces.** Enable EXHIBIT_V2=1 only in the isolated test configuration. Existing routes are POST /api/v2/events (202), GET /api/v2/transactions and GET /api/v2/transactions/{workflow}/{transaction_id}. Follow backend/app/v2/contract.py. Use event_id, transaction_id, workflow, workflow_version, sequence, operation, status, occurred_at and evidence_ref. Status is succeeded, rejected or timed_out. Use UTC timestamps. Treat evidence references as opaque IDs. Resolve workspace and source from verified credentials. Bind the environment server-side before writes. No model, log text or event may grant permission.

**Proposed handoff, to freeze with M2.** M4 supplies service, environment, observed_at, deployed_sha, evidence_id, source, freshness and a redacted observation. M3 returns incident_id, ranked findings, supporting and conflicting evidence IDs, gaps, risk and a proposed change or no change. M2 owns the HTTP schemas for incidents, previews, approval, rejection, execution and verification. M1 consumes the published schema. Bind each plan to one target, base revision, change digest, expiry and policy revision. M2 reserves a single dispatch and M4 validates scope locally. Approval and dispatch are distinct. Business retry requires a separate approved plan and a fresh authoritative outcome check. A timeout blocks another attempt.

**Handoff.** Report changed files, base and current revision, commands and results, evidence IDs, integration needs and outstanding risks. Never mark Verified without a reproducible check. Distinguish code found, test passed and live outcome observed.

### Three deployment profiles for final V2

| Customer choice | Data path and authority | Evidence required before advertising support |
|---|---|---|
| Managed cloud | Customer APIs and authenticated webhooks feed hosted Exhibit. Customer CI controls private writes. | Hosted intake, isolation, revocation and authorized pipeline result. A local run proves only local behavior. |
| Hybrid, first priority | An outbound customer connector exports permitted evidence. A separate executor checks local policy. | Close the setup terminal, observe fresh evidence, revoke access and prove a denied action. |
| Self-hosted | Dashboard, API, workers and storage run in the customer environment. External AI is off until explicitly permitted. | Start without cloud dependencies, verify outbound restrictions and report unavailable model features. |

Keep one versioned contract across all profiles. Record each profile as untested, read-only or verified for a specific action. Keep deployment choice separate from billing and permission. Default to Observe. Recommend permits previews. Controlled Recovery permits only a separately approved, policy-checked action. Enforce permissions on the server and executor.

### One reversible change and its failure cases

1. Verify the intended service endpoint, current configuration and deployed revision. Compare port mismatch with DNS, unavailable endpoints and credential errors. Never assume the port from a database brand. If unsupported, return insufficient evidence.
2. Show the exact minimal configuration diff, evidence and rollback prerequisites. Run tests in isolation. Block if the revision changed, the test failed or permissions are missing. Never accept arbitrary shell or SQL from the model.
3. With permission, open a scoped PR. Customer review and CI govern release. For an authorized local lab without Git integration, a separately approved local deployment can demonstrate rollout. Label it accurately. Do not report a PR or CI run that did not occur.
4. Check the deployed SHA or immutable artifact, actual running setting, successful request and baseline error rates. Stop on failure. Rollback requires compatible state and explicit authorization. Suspected corruption or failed migrations go to a database specialist for isolated restore and validation.
5. Reconcile receipts and independent customer state. Never retry a payment. A lost reply, stale evidence or disconnected adapter leaves the outcome unknown. Verify the final effect independently and retain an audit record. The incident stays open while confirmed business impact remains unresolved.

### After the sprint

Finish all three deployment profiles, supervised CLI installation, multi-provider onboarding, managed access, policy comparison and production hardening. The order below describes the product lifecycle. It does not commit every integration to the remaining hours.

## Current foundation

- The [V2 event API](../backend/app/v2/api.py) accepts authenticated workflow events and scopes reads to a workspace. [Versioned workflows](../backend/app/v2/contract.py) preserve completed steps and distinguish a rejection from an unknown outcome.
- The [CustomWorks lab](../integration/customworks/README.md) documents Prometheus, Loki and Jaeger. Verify a workspace-scoped historical evidence path before relying on it. Reuse the [Prometheus connector](../integration/prometheus_connector.py) for numeric aggregates via POST /api/v2/service-snapshots and verify with GET /api/v2/service-snapshots.
- The [investigator](../backend/app/orchestrator.py) supports Gemini and OpenAI. Compact mode collects evidence before one diagnosis request. Agent mode can select tools. Claude, Git integration, the CLI and customer code deployment are planned.
- V1 has [incident linking](../backend/app/linking.py) and [reviewed recovery](../backend/app/cases.py). V2 needs environment-specific identity and independent verification before those controls can apply to a customer deployment.

- [Controlled autopilot](../backend/app/autopilot.py) exists separately. M2 must check its policy and keep unattended changes disabled for this sprint. Every modification requires explicit human approval. Confirm the effective setting before any lab test.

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

**Proposed default for the first pilot.** After a successful dry run and explicit approval, Exhibit creates a branch and pull request using a separately authorized Git identity. The customer's CI and branch protection govern merging and deployment. Automate the approved deployment only within the exact authorization granted by the customer.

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

Retain Next.js and FastAPI. Keep SQLite for the local lab. For shared deployments evaluate PostgreSQL with tenant-aware access controls, OIDC and MFA, durable background jobs, encrypted object storage and managed secrets. Introduce Redis only where measurements justify caching. Plan regional data boundaries, backup and restore drills, load tests, rate limits, deletion and retention enforcement, customer incident notification and independent security review. Validate Hybrid first and qualify managed and self-hosted profiles independently.

| Owner | Next work after the first milestone |
|---|---|
| Member 1 | Registration, customer portal, onboarding, service map, diagnosis review and deployment status |
| Member 2 | Workspace isolation, identity, entitlements, event contract, deployment approvals and audit records |
| Member 3 | Git source mapping, evidence selection, Claude integration, cited diagnoses, usage reporting and Shadow Mode comparisons |
| Member 4 | CLI, deployment metadata, connector permissions, source redaction and pilot measurements |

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
