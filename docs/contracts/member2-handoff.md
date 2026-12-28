# Member 2 integration handoff

Work started at b6c3817. The shared working tree advanced during the implementation. The API contract version is 1.0. See [OpenAPI](openapi-1.0.json), [browser authentication](session-1.0.md) and [checkout journal examples](checkout-events-1.0.json).

## Running the backend

Use one process. The local environment used Python 3.12.16. The tested dependency versions are in backend/requirements.lock. Run from the repository root.

```sh
python3.12 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.lock
backend/.venv/bin/uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Set EXHIBIT_REVIEWERS, EXHIBIT_ROLES and FRONTEND_ORIGIN for the operator environment. Set distinct ALERTMANAGER_TOKEN and EVENT_TOKEN values for delivery. Use separate LAB_READ_TOKEN, LAB_EXEC_TOKEN, LAB_ADAPTER_URL and APPROVAL_SIGNING_KEY_FILE for the shipping adapter. The adapter must trust the corresponding public key. Set GOOGLE_API_KEY and GEMINI_MODEL for Member 3. Live sources use EXIBIT_LAB=1, OBSERVATION_URL, OBSERVE_TOKEN, JAEGER_URL, PROMETHEUS_URL and LOKI_URL. ALERTMANAGER_URL enables the readiness probe.

## Browser workflow

Use a new UUID Idempotency-Key for each alert, investigation, review, challenge and action decision. Retain the same key and payload across retries. A changed request with the same actor and key returns 409. Use the session CSRF header on writes.

1. POST /api/v1/alerts or select a retained case from GET /api/v1/incidents.
2. Open GET /api/v1/incidents/{incident_id}/events. Persist the last applied SSE id. On reconnect supply Last-Event-ID. On reset refetch the case and reconnect from the start. Discard already applied ids.
3. POST /api/v1/incidents/{incident_id}/investigate with evidence_version. Read evidence using the IDs in evidence.added events. A completed job can have an unavailable model. Check finding.model_status.
4. POST a challenge with one omitted source or evidence ID. The returned case carries the comparison. POST a review with confirm, correct or reject and a reason. Corrections require an observed evidence ID from that job.
5. A retry requires a confirmed or corrected case, its review ID and the exact rejected order revision. Request a dry run, then approve or block the returned plan version. Execution uses a separate key. Poll GET /api/v1/actions/{action_id} and /audit. Reconciliation checks the saved operation, order, tracking, journal and receipt. A lost reply never causes automatic redispatch.

## Recovery figures

GET /api/v1/recovery returns statistics and exposure over everything, and one row per incident, newest first. It takes limit and cursor. GET /api/v1/recovery/{incident_id} returns that row with a timeline, oldest entry first. Both cover the versioned incidents and the older ones under /api/incidents. Unknown values are null, never zero.

Member 1: the website only passes on the API sections listed in frontend/next.config.ts. Add recovery to the /api/v1 list there, otherwise these routes answer 404 through the website.

| Field | Meaning |
| --- | --- |
| service_restored_at | When the service was first shown to be healthy after the failure. service_restored_source says how: shipping_check (the lab adapter), alerts_ended (Alertmanager), recovery_check, recovery_watch or reviewer. |
| business_recovered_at | When customers got what they paid for. With orders this is the last confirmation, and only after every affected order was verified. Without orders it is when requests to the storefront stopped failing. |
| recovery_gap_s | Seconds from service_restored_at to business_recovered_at, and 0 if customers recovered first. While recovery_gap_running is true customers still wait, and it is the time so far. null when the service is not known to be healthy, or when nothing shows how long customers waited. Without orders it only counts up to the last impact measurement. The cohort is every order linked to the incident. |
| orders_open, oldest_open_order | Affected orders that are not recovered yet, and the one that has waited longest, with the time it was paid. |
| average_recovery_gap_s, recovery_gaps, longest_running_gap_s | The average covers finished gaps only, and recovery_gaps is how many there are. Running ones are never averaged in. |
| business_state | open, manual_review, recovered, not_affected, or unknown when nothing links the incident to customers. |
| exposure | By currency, in minor units. Paid orders without a verified shipment. It is not a realized loss. |
| waiting_for_business | Incidents whose service is healthy while customers still wait. |

The backend asks the lab adapter for shipping health every 15 seconds while a refused order waits. It notes the first healthy answer that is at least a minute newer than the refusal. This never sends a shipment and does not change the order.

## Safeguards for a shipping retry

backend/app/safety.py checks six things when a retry is prepared, approved and sent, each time with fresh answers from the lab adapter. The action returns the latest results as safety, a list of check, ok and detail. A refusal is 409 with every reason in the message, or 503 when the lab does not answer. Nothing is sent on a guess.

| Check | Refused when |
| --- | --- |
| one_payment | The journal or the lab shows anything but exactly one payment. |
| not_shipped | The order was shipped, or another retry of it was approved or sent. |
| complete_evidence | Events are missing or conflict, the receipt or revision differs, or the order changed after the plan was made. |
| known_outcome | Nobody knows whether an earlier shipment was sent. |
| healthy_shipping | The lab does not confirm that shipping is healthy right now. |
| valid_approval | The 180 seconds of the plan ran out. The action becomes expired. |

- One receipt or one tracking number on two orders puts both in manual_review.
- When the reply to a sent retry is lost, the action is unknown and the order needs manual_review. The backend keeps asking the lab about the same action and never sends it again.
- An unknown action becomes failed only when the lab has no record of it, the approval has run out and the lab still shows the order as not shipped. Then a new retry can be prepared.
- A refused or late attempt is kept in the action's audit as denied or expired, with the person and the reason.
- Every retry needs a reviewed cause. The older preview, approve and execute routes under /api/v1/orders/{order} skipped the review and are closed. POST /api/v1/orders/{order}/actions/{action}/verify stays for shipments that were sent through them.

## Recovery audit trail

GET /api/v1/recovery/audit lists every approval, rejection, execution and verification, newest first. Filter with incident_id, action_id, actor_id or kind. It takes limit and cursor. It covers diagnoses, commands and shipments.

| Field | Meaning |
| --- | --- |
| kind | approval, rejection, execution or verification. |
| result | What came of it. refused and expired are attempts that Exhibit stopped, and reason says why. unknown means nobody could tell yet. |
| actor_id, actor_type | The signed-in person. system means that Exhibit did it by itself, for example when it verified a shipment after a lost reply. |
| occurred_at | UTC. |
| transaction_id | The customer's order, for shipments. |

Each row is written to audit_log in the same database transaction as the decision. An approval is saved before its command starts, so it is kept when the command fails. The database refuses to change or delete a row. Decisions that older versions kept only inside a plan are copied in at startup with their own times.

GET /api/v1/actions/{action_id}/audit is unchanged and still shows one shipping retry with its preparation.

## Verification boundary

The backend tests use isolated SQLite databases. The signed shipping test replaces the lab transport with a fixture and checks the payment count, tracking, replay, blocking and exposure. The HTTP loopback check exercised cookie login, CSRF, stream replay from id 1 to 2 and logout. The combined suite runs with the following command.

```sh
PYTHONPATH=backend:member3:. backend/.venv/bin/pytest backend/tests member3/intelligence/tests eval -q --disable-warnings
```

Member 1 still needs to rehearse the browser proxy, correction and action flow. Member 3 needs a configured live model, scoped telemetry and scored evaluation output. The evaluation endpoint reads existing scored rows and leaves unavailable legacy incident IDs null. Trace responses are partial. The Member 4 private adapter currently validates retry_shipping only. Injection, restoration and cleanup need corresponding adapter support and backend integration. The shared F08 rehearsal and real shipment verification require the lab host, an approved order, a pinned Boutique checkout and the configured adapter. The local host had no Kubernetes context, Docker daemon, project credentials or evaluation results.
