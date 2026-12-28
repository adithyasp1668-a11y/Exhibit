# Exhibit API guide

Use `NEXT_PUBLIC_API_URL` pointing at FastAPI. Restart the frontend after changing this setting and rebuild production bundles. See /openapi.json for request schemas. Below, CASE means /api/incidents/{incident_id}.

| Method and path | Frontend contract |
|---|---|
| GET /health, /api/config | Check reachability and read data_source, models and reviewers_configured. Health alone does not test Gemini. |
| GET /ready | Returns 200 when the case database answers, otherwise 503. Telemetry and Gemini are not checked. |
| GET /api/me | Send Authorization Bearer token to resolve reviewer identity. |
| POST /api/alerts | Provide alert_name and service, optionally metric, threshold, observed_value, firing_time, severity and summary. Use the returned incident id. |
| POST /api/alerts/alertmanager | Webhook returns created IDs in created. |
| GET /api/incidents, GET CASE | Newest first list or one case. Status moves from new to investigating then diagnosed or failed. Corrections and acceptances both produce confirmed, so inspect review history. The list accepts status, service, severity, limit (1 to 200) and offset. Without them it returns every case. The X-Total-Count header holds the number of matches before paging. For a refused customer order, proposed_action holds its shipment once that was sent. It has no command, and recovery_confirmation is set once the order is verified and shipping is healthy. Decide on shipments through /api/v1/actions. |
| POST CASE/investigate | Launches background work. Do not launch twice on reconnect. |
| GET CASE/stream | EventSource JSON messages. Deduplicate replayed steps by step number. Close on complete or error and refresh CASE. A complete event can also mean no investigation is running. |
| GET /api/exhibits/{exhibit_id}, GET CASE/audit | Evidence payload or case audit list. Missing IDs return 404. |
| GET CASE/links | Incidents that share this one's root cause: `linked`, `suggested` or `unlinked`, with the shared change and the records from both cases. |
| POST CASE/links/{other_id}/review | Reviewer decision, `{"decision": "link" or "unlink", "reason": "..."}`. A reason is required. It overrides the automatic result and is audited in both cases. While incidents are linked, approving a fix answers 409 if another one's fix is running or has no confirmed result, or if it would repeat the same rollback. |
| GET /api/autopilot | Whether automatic fixes are set up (`available`) and on (`running`), who changed that last, and the limits. A case that Exhibit handled by itself carries `automation`: status `working`, `watching`, `fixed` or `handed_over`, the reason, and each limit checked. |
| POST /api/autopilot/stop | Operator. No further automatic step starts. A command that is already running finishes, and its recovery is still checked. |
| POST /api/autopilot/resume/review | Reviewer. Covers alerts that arrive from now on. Both answer 409 without `EXHIBIT_AUTOPILOT=1`. |
| POST CASE/ask | Send question and render answer with cited_exhibits. |
| POST CASE/review | Reviewer required. Send decision (accept, correct or reject) and reason. For correct include corrected_cause with service, cause_type and summary. |
| POST CASE/actions/{action_id}/dry-run, /approve or /block | Each suffix follows the action ID. Reviewer required. Approval executes after a passing preview and an accepted diagnosis (409 until then), and requires reason when the latest trial run failed. Accepting a diagnosis never approves its action, and a rerun needs a new review. Blocking requires reason. Refresh the case and audit after changes. |
| POST CASE/actions/{action_id}/simulate | Reviewer required. Tries the command on a copy of the simulated cluster and returns the action with `simulation` filled in. See Trial runs below. |
| POST CASE/fixes/compare | Reviewer required. Tries several fixes on copies of the simulated cluster and returns them ranked. The result is also `fix_comparison` on the case. See Comparing fixes below. |
| POST CASE/fixes/choose | Reviewer required. Send the command of one compared fix to make it the action on the case. Returns the action, which has a new ID. |
| POST CASE/impact | Reviewer required. Counts the failed requests again and returns the result. See Business impact below. |
| GET CASE/transactions, /api/transactions, /api/transactions/{transaction_id} | Steps Exhibit took. See Transactions below. The full list accepts status, kind, limit (default 50, at most 200) and offset, and sets X-Total-Count. |
| GET /api/transactions/incomplete | Steps that need attention, newest first. Accepts incident_id. See Incomplete transactions below. |
| POST /api/transactions/{transaction_id}/settle | Reviewer required. Send result and note to record what you found out about a command. Returns the case. See Settling a step by hand below. |
| GET /api/eval/latest | Latest saved summary. Treat scenarios_count of zero as no results. |
| GET /api/v1/recovery, /api/v1/recovery/{incident_id} | Recovery statistics, financial exposure, and per incident when the service and the business recovered. The second adds the timeline. See [Recovery figures](contracts/member2-handoff.md#recovery-figures). |
| GET /api/v1/recovery/audit | Who approved, rejected, ran and verified what, newest first. Accepts incident_id, action_id, actor_id, kind, limit and cursor. See [Recovery audit trail](contracts/member2-handoff.md#recovery-audit-trail). |

Handle 400 invalid decisions, 401 sign-in, 403 permission, 409 state conflicts, 422 validation and 503 unavailable dependencies. Show the returned detail without exposing credentials.

## Where backend code goes

- `api/` holds one module per resource. A route reads the request, calls one service and returns the result.
- `cases.py` and `services/` hold the rules. They do not import FastAPI.
- `factory.py` creates the services and puts them on `app.state`. Routes receive them through `api/deps.py`.
- To refuse a request, raise a `CaseError` subclass from the service. `api/errors.py` turns it into the status and a `detail` message.
- To replace a service in a test or demo, pass it to `create_app()`. `demo/offline.py` is an example.

`backend/tests/test_api.py` lists every public path. Add new paths there.

## Business impact

`impact` on a case holds how many requests failed during the incident. It is null until the first measurement. Exhibit measures by itself after each investigation, each successful recovery check, the first healthy reading of a watch and the end of it, and a reviewer can ask for a new measurement. Money is not estimated.

`impact.services` holds the alerting service and `frontend`, where customers arrive. Services call each other, so one failed click can count on both. Do not add them up.

| status | Meaning |
|---|---|
| failing | The newest reading is still above the usual level. failing_until is null. |
| recovered | The error rate went up and came back. |
| no_extra_failures | The error rate stayed at its usual level, for example when requests were only slow. failed_requests is 0. |
| no_data | Prometheus has no readings around the alert. failed_requests is null. Show it as not measured, never as zero. |

- failed_requests and total_requests cover failing_from until failing_until. They are estimates from request rates read every 10 seconds.
- The usual error rate is the median between 30 and 15 minutes before the alert. An error rate counts as failing when it is more than 2 points above the usual rate and more than double it. Above 5%, the limit in the alert rules, it always counts.
- Failures are looked for from 15 minutes before the alert until 24 hours after it. Five minutes at the usual level separate two incidents.
- Only requests that reached the service are counted. When a service is down, look at `frontend` for what customers got.
- A measurement returns 409 during an investigation, and 503 when Prometheus does not answer. It also returns 409 when the metrics have since been deleted, and the saved result stays. The simulator holds one fault at a time, so injecting another one deletes them.

## Trial runs

A trial run predicts what a proposed command would do, before anyone approves it. The simulator copies the cluster, runs the command on the copy, and moves the copy five minutes ahead. A second copy runs ahead without the command. The cluster itself does not change. The newest result is `simulation` on the action.

| verdict | Meaning |
|---|---|
| recovers | With the command, every reading ends below its limit. |
| does_not_recover | At least one reading is still at or over its limit. |
| not_needed | Every reading is below its limit without the command too. |
| makes_worse | The command pushes a reading over its limit, or raises an error rate by more than 2 points. |

- Show `summary`. It gives the verdict with its numbers in one or two sentences.
- `readings` holds the metric of the alert first, then the error rate of the alerting service and of `frontend`. Each has `limit`, `without_command` and `with_command`: the worst value in the last minute, or for restarts how many were added in five minutes. The limit comes from the alert. For the other error rates it is 5%, as in the alert rules.
- `recovers_after_s` says how long the fix took. It is null for restart alerts and for other verdicts.
- A trial run is optional and does not replace the dry run. Show the verdict next to the Approve button.
- After does_not_recover or makes_worse, approval returns 400 unless `reason` is sent, as in `{"reason": "The simulator lacks this fault"}`. Ask for it when you show one of these verdicts. The reason goes into the audit trail before the command starts, and into `approval_reason`, the action log and the timeline. It may be sent with any other approval too. A new trial run replaces the old verdict.
- The result stays after approval, so it can be compared with the recovery check. Small differences are normal, because the two read different moments. It is removed when the outcome of a command is unknown. A new trial run then shows what running the command again would do.
- It returns 409 on a real cluster, for alerts other than error rate, p95 latency or restarts in 5m, for `scale` (the simulator does not model replicas), and once the action has run or is blocked. It returns 400 when the command fails on the copy and 503 when the simulator does not answer.
- It also returns 409 while the simulator runs the fault of another incident, because the numbers would be that incident's. The simulator runs one fault at a time. An older result stays on the action. An incident reported by hand is not tied to a fault, so it is tried on whatever runs.
- The prediction is only as good as the simulator. It says nothing about a real cluster.

## Comparing fixes

A comparison gives several fixes a trial run from the same moment and ranks them, best first. It tries the proposed action, and for the service that the diagnosis blames also a rollback, a restart and twice the memory limit. It works without a proposed action too. The ranking is advice: nothing is chosen or run.

| Field | Meaning |
|---|---|
| summary | How many fixes worked and which is best. Show it first. |
| options | Each has `title`, `command`, `proposed` and `simulation`, the same object as in Trial runs. When a command does not work on the copy, `simulation` is null and `error` says why. |
| left_out | Fixes that were not tried, with the reason, such as a `scale` proposal. |

- Fixes that recover come first, the fastest on top. Then not_needed, does_not_recover, makes_worse and commands that do not work. Equal results keep the order above, so the proposed action leads.
- The comparison counts as the newest trial run of the proposed action. If that failed, approving the action needs a reason.
- Choosing another fix replaces the action. It gets a new ID, status pending, `chosen_by` and the trial run it already had. It still needs a dry run and an approval by the usual rules. A request that uses the old ID returns 404, so nobody can approve a command they are not looking at. Choosing the fix that is already on the case changes nothing.
- Only a fix from the newest comparison can be chosen, and only if its command works on the copy.
- A comparison returns 409 without a diagnosis, while the diagnosis stands rejected or corrected, on a real cluster, for alerts that a trial run cannot measure, while another incident's fault runs, and once the action has run or is blocked. It returns 503 when the simulator does not answer.
- A rerun of the investigation and a command with an unknown outcome remove the comparison.

## Watching recovery

One good reading proves little, because a problem can return a minute later. After an approved command ran, Exhibit checks the service by itself every 15 seconds for 5 minutes. The result is `proposed_action.recovery_watch`. There is no request to start it: approving is enough, and so is settling an unknown outcome with ran.

| status | Meaning |
|---|---|
| watching | Not over yet. `ends_at` says when it should be, and `healthy_since` is set once the service looks healthy. |
| recovered | The service was healthy at the end and had been since `healthy_since`. |
| came_back | It was healthy for a while, then not any more. Exhibit says so at once and stops checking. Warn about this one. |
| not_recovered | It was over the limit at the end and was never healthy before. |
| unknown | The readings do not allow an answer, or the simulator no longer runs this incident's exercise. |

- Show `summary`. It says what happened with its numbers and times, in one or two sentences.
- `readings` holds every check so far, oldest first, with the highest of its three samples. Two checks in a row must agree before they count, so one odd reading changes nothing. The end can move by a check or two for the same reason.
- `recovery` always holds the newest reading, so a single good one can show there before the watch is over.
- The incident stays in the incomplete list until the status is recovered or a reviewer's own check or word confirms it. If the problem comes back after that, it is listed again. `next_step` says what the watch found.
- When it ends, the summary goes into the timeline, the failed requests are counted again, and the whole watch becomes one recovery_check transaction by Exhibit with a recovery_watched audit entry. It is failed when the status is unknown.
- The watch is saved on the case, so it carries on after a restart of the backend. A rerun of the investigation ends it, because it replaces the action.
- It is null where the recovery check does not work: on a real cluster, and for alerts other than error rate and p95 latency, such as restarts. Settle those by hand.
- recovered means that the service is healthy. It does not prove that the command was the reason.

## Transactions

A transaction is one step Exhibit takes on an action. Refused requests and human decisions, such as a review, a block or choosing a fix, are only in the audit trail.

| Field | Values |
|---|---|
| kind | simulation (a trial run), comparison (several trial runs; command is null), dry_run, execute (an approved command) or recovery_check |
| status | running, succeeded, failed or interrupted |
| detail | What the step returned, or why it did not succeed |

- A step is saved as running before it starts. Its outcome is saved in the same commit as the case and the audit entry.
- One step can run on an incident at a time. Other steps, a block or a rerun return 409 until it finishes. A review is still accepted.
- interrupted means Exhibit cannot tell whether the step took effect: the backend stopped, or the command got no answer. After an interrupted execute the action goes back to pending. Check the cluster, then start again with a dry run.
- On startup, steps still marked running are closed as interrupted. Run one backend per database.

Audit entries for these steps carry the matching transaction_id. Databases from earlier versions open as they are, and the transactions table is added.

### Incomplete transactions

`GET /api/transactions/incomplete` returns the steps that need someone's attention. Each entry holds the `transaction`, a `reason` and a `next_step` to show the engineer.

| reason | Meaning | What settles it |
|---|---|---|
| stuck | Still marked running after 2 minutes. No step may take that long, so its result was never saved. | The next step on the incident, which closes it as interrupted. |
| outcome_unknown | An approved command was cut off and may have run. | Settling it with ran or did_not_run, a later approved command, or blocking the action. |
| recovery_not_confirmed | The command ran, but no watch or recovery check has shown that the service recovered, or the problem came back. | A watch that ends as recovered, a recovery check below the limit, or settling it with recovered. |

An incident is listed once for its latest command. Rerunning the investigation does not remove it. Steps within their time limit are not listed, and neither are interrupted trial runs, comparisons, dry runs and recovery checks, because they change nothing. Actions approved before transactions were recorded are not listed.

### Settling a step by hand

Exhibit cannot check everything. The recovery check works only on the simulator, and only for error rate and p95 latency alerts. For anything else, and for commands whose outcome is unknown, a reviewer looks for themselves and records the answer with `POST /api/transactions/{transaction_id}/settle`. The transaction_id comes from the incomplete list.

| result | Use it for | Effect |
|---|---|---|
| ran | outcome_unknown | The action becomes approved, so nobody can run it twice. The step is listed as recovery_not_confirmed next. |
| did_not_run | outcome_unknown | The step leaves the list. The action can be dry run and approved again. |
| recovered | recovery_not_confirmed | The step leaves the list, and the failed requests are counted again. |
| not_recovered | recovery_not_confirmed | The step stays in the list. |

- `note` is required. It should say how the reviewer knows. Result, note and reviewer go into the audit trail and the timeline.
- recovered and not_recovered are also saved as `recovery_confirmation` on the action. This is a person's word, not a measurement. Keep it apart from `recovery`, which holds readings. If they disagree, the newer one decides whether the step is listed.
- recovered and not_recovered can be changed later. ran and did_not_run cannot.
- Only an incident's latest command can be settled. This also works after the investigation was rerun or another fix was chosen. The new action is then left as it is.
- The transaction itself does not change. It keeps what Exhibit saw.
- It returns 409 when the result does not fit the step, during an investigation, and while another step is running.

## Verified locally

From the repository root run `../.exhibit-win/Scripts/python.exe -B scripts/check_simulator.py` with the Windows environment. The check starts two temporary loopback servers, uses a disposable reviewer and SQLite database, and makes no Gemini requests.

Phase 0.4 found 12 scenarios. S01 created a new FrontendHighLatency case. List and detail matched, the idle stream completed, unauthenticated review was refused, cleanup ended the fault and restarting FastAPI preserved the case and its single audit entry. Other rows describe source contracts, not full live verification.

## API keys for connected systems

Only with `EXHIBIT_V2=1`. The workspace always comes from the signed-in person (`EXHIBIT_V2_MEMBERS`).

| Request | Role | Answer |
|---|---|---|
| `GET /api/v2/keys` | any member | The workspace and its keys, newest first. Never the key itself, only `hint` |
| `POST /api/v2/keys` with `source` and `expires_in_days` (1 to 365, or null for never, 90 when left out) | operator | 201 with `key`. This is the only answer that contains it |
| `POST /api/v2/keys/{id}/revoke` | operator | The revoked key. It cannot be undone |

- A key can only send to `/api/v2/events` and `/api/v2/service-snapshots`. It cannot read or manage anything.
- Only a SHA-256 digest is stored. Revoked and expired keys stay in the list with who created and revoked them.
- 409 means a limit: 2 active keys for one system, so a key can be replaced without losing data, and 20 for a workspace.
- `last_used_at` is updated at most once a minute.

## Integration issues to revisit

- The inbox demo opens the newest case instead of the ID from the injection response. Test concurrent alerts before switching to returned IDs.
- The frontend API wrapper lacks the audit reader. Keep case decisions distinct from the action-only history.
- Test active streaming and model-backed answers separately with Gemini. This check does not evaluate diagnosis accuracy.

## Simulator recovery observations

`POST /api/incidents/{incident_id}/actions/{action_id}/recovery` requires a reviewer and an executed simulator action. Wait at least 12 seconds. The API requests three points five seconds apart for the original alert service and checks for traffic at each point. It supports p95 latency in milliseconds and error rate in percent with an upper limit. The check only reads telemetry and records its result in SQLite with an audit event. No command is rerun.

The latest successful observation is stored on `proposed_action.recovery`. Inspect `checked_at` before interpreting old readings. A failed check returns 409 and preserves the previous observation. All values must be strictly below the limit for `below_limit` to be true. The 10-second window does not establish alert clearance, sustained recovery or causation. See Watching recovery for the checks that Exhibit makes by itself. Exported `recovery_verified` stays null. On a live cluster, and for restart alerts, look at the metrics and record the result as described in Settling a step by hand.
