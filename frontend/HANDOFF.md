# Member 1 pre-integration handoff

**Connected to API 1.0, not yet rehearsed on the lab.** The website signs in with the `/api/v1/session` cookie and CSRF token, and runs refused orders through the v1 case, review and action routes with separate approval and execution. Alert incidents and their suggested fixes still use the earlier `/api` routes, where approval also runs the command. Gate D still needs the joint case rehearsal on the lab. The reference is the [team agreement](../docs/Exhibit_Team_Integration_v1.0.md), especially §§04, 09–11, 15 and 21–22.

| Item | Handoff |
| --- | --- |
| Member / branch / latest commit inspected | 1 · frontend · `5b1fdd4452206f365e4a9cf0ef0609004e13d9bc`. This report covers additional working-tree changes. |
| Completed frontend | Landing and Three.js signature, dashboard, incident filters, case views, Fault DNA workspace, service map, recovery and verification views, integration inspection, evaluation and preferences. Local search, deep links, tabs and mobile navigation work. |
| Pending | Connected inbox, history, actual diagnosis and evidence inspection, case graph and error propagation, transaction details, server-authorized simulation, approval, execution and verification, measured evaluation. Screenshots show disconnected states. |
| Other members' inputs | M2 supplies reviewed OpenAPI, session and CSRF lifecycle, replay/reset examples, sanitized evidence, action audit shape and verification results. M3 provides scoped findings and benchmark attempts via M2. M4 supplies observed calls, order projections and independent restoration/shipment proof via M2. |
| Interfaces provided | Browser routes in the screenshot register below, case deep links at `/incidents/{id}`, an internal typed client, authenticated stream hook and presentation components. The frontend publishes no backend or lab service. |
| Environment | Server-only `API_INTERNAL_URL`. Example and installation in the [README](README.md). |
| Dependencies verified | Node 24.20.0, npm 12.0.2, Next 16.5.3, React/DOM 19.3.1, TypeScript 5.9.3, Tailwind 4.3.3, ESLint 10.17.0, React Flow 13.1.0, Recharts 3.11.3, Three.js 0.188.0. |
| Mock / temporary | No mock data feeds. Tests use synthetic records. The visible disconnected state, disabled actions and unavailable counts are intentional. Page search and local motion preferences function independently. |
| Breaking changes | The public root now opens the landing page. The dashboard remains at /overview. Legacy UI links to /approvals, /transactions and /evaluation resolve within the new workspace. No M2 route, schema or service was modified. |

## Browser contract for M2 to confirm

All paths below are relative to the proposed `/api/v1`. These are expected exchanges, not a certification of existing routes. JSON uses snake_case, UTC timestamps, opaque UUIDs where specified and integer minor units per currency. Lists return `{items, next_cursor}`. Detail requests have no body. The complete field and enum definitions used by the draft client are in [contracts.ts](src/types/contracts.ts) and method signatures in [api.ts](src/lib/api.ts).

| Method and path | Request | Successful response expected |
| --- | --- | --- |
| GET /session | Session cookie | actor_id, roles, csrf_token |
| POST /session | Login credentials, currently username and password | SessionInfo and server-managed HttpOnly cookie |
| DELETE /session | Current session | Sign-out acknowledgement |
| GET /integrations | None | List of source, status, last_sample_at, checked_at and reason |
| POST /integrations/test | environment_id | Integration status list |
| POST /alerts | environment_id, service, title, severity, observed_at, optional trace_id | alert_id, incident_id |
| GET /incidents | environment_id, status, service, q, limit, cursor | Incident list |
| GET /incidents/{id} | Case ID | Incident with case_version, evidence_version, finding, review, exposure and verification |
| POST /incidents/{id}/investigate | evidence_version | 202 with job_id and state |
| GET /incidents/{id}/events | Session cookie, browser resume cursor on reconnect | text/event-stream as below |
| POST /incidents/{id}/challenge | evidence_version, exactly one of omitted_source or omitted_evidence_id | Sensitivity comparison, precise wrapper pending |
| POST /incidents/{id}/review | evidence_version, decision, reason, correction if applicable (service, fault_type, evidence_ids) | review_id and updated case_version |
| GET /evidence/{id} | Evidence ID | EvidenceRecord including case, version, provenance, window, status and retained observation |
| GET /traces/{id} | Trace ID | trace_id, spans, partial |
| GET /services | None | ServiceSummary list with state, last_sample_at and evidence_ids |
| GET /transactions | incident_id or state | Transaction list |
| GET /transactions/{id} | Transaction ID | Transaction, events, receipt, tracking, exposure and eligibility reason |
| GET /actions | incident_id or state | ActionRecord list |
| GET /actions/{id} | Action ID | Versioned preview, action state and verification |
| GET /actions/{id}/audit | Action ID | Ordered decision history. M2 to confirm entry fields and pagination before M1 adds the method. |
| POST /actions/dry-run | kind, environment_id, target, parameters, incident_id, review_id, evidence_version, subject to §21 exceptions | ActionRecord with effect, preconditions, scope, target revision and expiry |
| POST /actions/{id}/approve | plan_version, reason | Explicit approval of exact preview, response envelope pending confirmation |
| POST /actions/{id}/block | plan_version, reason | Blocked action, response envelope pending confirmation |
| POST /actions/{id}/execute | plan_version and stable Idempotency-Key | 202 with action_id |
| GET /evaluation | None | List of attempts, model, measured outcome, abstention and usage |

User writes require session identity, CSRF protection and idempotency as agreed in §09. M2 returns errors with code, message, request_id and retryable. M1 needs decisions on session bootstrap/logout, replay keys on retries, exact challenge and review responses, audit entries, and whether execute also returns state. Current draft types assume a full incident on challenge, a review object on review and state on execute. Confirm before connecting. Webhook delivery, transaction event ingestion and private lab operations belong to other components.

## Investigation stream

`useIncidentStream({incidentId, onEvent, onGapOrReset})` uses the centralized same-origin EventSource constructor with credentials. A null incident ID opens no connection. EventSource handles reconnects and Last-Event-ID within the lifetime of the stream. On reopening after interruption the hook requests an authoritative refresh. While disconnected it schedules at most four refresh callbacks at 15-second intervals. Case switches and unmounts close the old stream and cancel the timer. A full page reload needs the authoritative case snapshot before resuming.

| SSE field | Target |
| --- | --- |
| id | Monotonic positive integer within the case |
| event | job.started, tool.finished, evidence.added, finding.ready, review.saved, impact.changed, action.changed, verification.updated, job.failed, or reset |
| data | incident_id, case_version, occurred_at, payload |
| Continuity | Expected server heartbeat every 15 s. Duplicate IDs are ignored. A gap, reset, malformed envelope or wrong case asks the consumer to refetch. EventSource hides comment heartbeats from JavaScript. Confirm heartbeat format and proxy behavior in the live rehearsal. |

## Service and transaction verification

The Recovery view renders two independent fields. Only `verification.service_state` determines the service label. Only `verification.transaction_state` determines the customer transaction label. A verified action is its own result. A healthy service can therefore appear alongside **Transaction recovery pending** or **Manual intervention required**. Missing records display unknown. Faults, review, dry-run, approval and execution remain disabled in the disconnected UI.

[Recovery presentation](src/components/workspace/recovery.tsx) · [Lifecycle mapping](src/lib/lifecycle.ts) · [Regression tests](tests/lifecycle.test.mjs)

## Current conflicts and release gate

The website uses two sets of routes. Refused orders use v1. Alert incidents, their evidence and suggested fixes use the earlier `/api` routes, whose approval executes immediately. Checked against the real backend with a stand-in lab adapter: live event replay, plan expiry, blocking, one shipment after a double click, and refusal when another person tries to run an approved plan. Not checked: the real lab, a configured Gemini model, and duplicate shipment prevention in the cluster.

## Screenshot register

Each image was captured from the disconnected production frontend with no private case data.

| Workflow | Production screenshots |
| --- | --- |
| Entry and dashboard | [Landing](docs/screenshots/landing.webp) · [Overview](docs/screenshots/overview.webp) |
| Intake and case investigation | [Inbox](docs/screenshots/incidents.webp) · [Investigation](docs/screenshots/investigations.webp) · [Evidence](docs/screenshots/evidence.webp) · [Timeline](docs/screenshots/timeline.webp) |
| Dependencies and findings | [Service map](docs/screenshots/service-map.webp) · [Fault DNA](docs/screenshots/fault-dna.webp) |
| Human decisions and verification | [Plan, approval, execution and separate outcomes](docs/screenshots/recovery.webp) · [Transactions](docs/screenshots/transactions.webp) · [Decision history](docs/screenshots/history.webp) |
| Measurement | [Reports](docs/screenshots/reports.webp) · [Evaluation](docs/screenshots/evaluation.webp) |
| Workspace administration | [Integrations](docs/screenshots/integrations.webp) · [Settings](docs/screenshots/settings.webp) |

## Checks performed

Cloned the current local frontend branch into a fresh directory and overlaid only Git-eligible frontend source changes, including the safe environment example. No node_modules, private .env.local, build output or database was copied. This verifies the proposed working tree. A remote clone of the recorded commit alone will not contain these uncommitted changes.

- Clean install with npm ci installed 643 packages. Lint, standalone typecheck and the Next.js production build all passed. The build generated 17 static pages and reported partial prerendering for dynamic case and Fault DNA routes.
- Six regression tests passed. Coverage includes service restored with an unresolved order, manual intervention, stale diagnosis reviews, preview/approval/execution separation, partial traces, event gaps and duplicates, and currency precision.
- Chrome captured 15 views of the clean production build. The tested navigation generated zero browser API requests or page errors. The disabled execute button, independent verification readouts and mobile navigation were checked.
- Node 24 issued a module-type detection warning while running TypeScript unit tests. Test execution completed successfully.
- No live incident was ingested or repaired. Authenticated SSE over the actual proxy and all live authorization and recovery gates await the integration rehearsal.
