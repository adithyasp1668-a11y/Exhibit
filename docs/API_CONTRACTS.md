# Exhibit API guide

Use `NEXT_PUBLIC_API_URL` pointing at FastAPI. Restart the frontend after changing this setting and rebuild production bundles. See /openapi.json for request schemas. Below, CASE means /api/incidents/{incident_id}.

| Method and path | Frontend contract |
|---|---|
| GET /health, /api/config | Check reachability and read data_source, models and reviewers_configured. Health alone does not test Gemini. |
| GET /ready | Returns 200 when the case database answers, otherwise 503. Telemetry and Gemini are not checked. |
| GET /api/me | Send Authorization Bearer token to resolve reviewer identity. |
| POST /api/alerts | Provide alert_name and service, optionally metric, threshold, observed_value, firing_time, severity and summary. Use the returned incident id. |
| POST /api/alerts/alertmanager | Webhook returns created IDs in created. |
| GET /api/incidents, GET CASE | Newest first list or one case. Status moves from new to investigating then diagnosed or failed. Corrections and acceptances both produce confirmed, so inspect review history. The list accepts status, service, severity, limit (1 to 200) and offset. Without them it returns every case. The X-Total-Count header holds the number of matches before paging. |
| POST CASE/investigate | Launches background work. Do not launch twice on reconnect. |
| GET CASE/stream | EventSource JSON messages. Deduplicate replayed steps by step number. Close on complete or error and refresh CASE. A complete event can also mean no investigation is running. |
| GET /api/exhibits/{exhibit_id}, GET CASE/audit | Evidence payload or case audit list. Missing IDs return 404. |
| POST CASE/ask | Send question and render answer with cited_exhibits. |
| POST CASE/review | Reviewer required. Send decision (accept, correct or reject) and reason. For correct include corrected_cause with service, cause_type and summary. |
| POST CASE/actions/{action_id}/dry-run, /approve or /block | Each suffix follows the action ID. Reviewer required. Approval executes after a passing preview. Blocking requires reason. Refresh the case and audit after changes. |
| GET CASE/transactions, /api/transactions, /api/transactions/{transaction_id} | Steps Exhibit took. See Transactions below. The full list accepts status, kind, limit (default 50, at most 200) and offset, and sets X-Total-Count. |
| GET /api/eval/latest | Latest saved summary. Treat scenarios_count of zero as no results. |

Handle 400 invalid decisions, 401 sign-in, 403 permission, 409 state conflicts, 422 validation and 503 unavailable dependencies. Show the returned detail without exposing credentials.

## Where backend code goes

- `api/` holds one module per resource. A route reads the request, calls one service and returns the result.
- `cases.py` and `services/` hold the rules. They do not import FastAPI.
- `factory.py` creates the services and puts them on `app.state`. Routes receive them through `api/deps.py`.
- To refuse a request, raise a `CaseError` subclass from the service. `api/errors.py` turns it into the status and a `detail` message.
- To replace a service in a test or demo, pass it to `create_app()`. `demo/offline.py` is an example.

`backend/tests/test_api.py` lists every public path. Add new paths there.

## Transactions

A transaction is one step Exhibit takes on an action. Refused requests and human decisions, such as a review or a block, are only in the audit trail.

| Field | Values |
|---|---|
| kind | dry_run, execute (an approved command) or recovery_check |
| status | running, succeeded, failed or interrupted |
| detail | What the step returned, or why it did not succeed |

- A step is saved as running before it starts. Its outcome is saved in the same commit as the case and the audit entry.
- One step can run on an incident at a time. Other steps, a block or a rerun return 409 until it finishes. A review is still accepted.
- interrupted means Exhibit cannot tell whether the step took effect: the backend stopped, or the command got no answer. After an interrupted execute the action goes back to pending. Check the cluster, then start again with a dry run.
- On startup, steps still marked running are closed as interrupted. Run one backend per database.

Audit entries for these steps carry the matching transaction_id. Databases from earlier versions open as they are, and the transactions table is added.

## Verified locally

From the repository root run `../.exhibit-win/Scripts/python.exe -B scripts/check_simulator.py` with the Windows environment. The check starts two temporary loopback servers, uses a disposable reviewer and SQLite database, and makes no Gemini requests.

Phase 0.4 found 12 scenarios. S01 created a new FrontendHighLatency case. List and detail matched, the idle stream completed, unauthenticated review was refused, cleanup ended the fault and restarting FastAPI preserved the case and its single audit entry. Other rows describe source contracts, not full live verification.

## Integration issues to revisit

- The inbox demo opens the newest case instead of the ID from the injection response. Test concurrent alerts before switching to returned IDs.
- The frontend API wrapper lacks the audit reader. Keep case decisions distinct from the action-only history.
- Test active streaming and model-backed answers separately with Gemini. This check does not evaluate diagnosis accuracy.

## Simulator recovery observations

`POST /api/incidents/{incident_id}/actions/{action_id}/recovery` requires a reviewer and an executed simulator action. Wait at least 12 seconds. The API requests three points five seconds apart for the original alert service and checks for traffic at each point. It supports p95 latency in milliseconds and error rate in percent with an upper limit. The check only reads telemetry and records its result in SQLite with an audit event. No command is rerun.

The latest successful observation is stored on `proposed_action.recovery`. Inspect `checked_at` before interpreting old readings. A failed check returns 409 and preserves the previous observation. All values must be strictly below the limit for `below_limit` to be true. The 10-second window does not establish alert clearance, sustained recovery or causation. Exported `recovery_verified` stays null. The live cluster path requires separate manual verification.
