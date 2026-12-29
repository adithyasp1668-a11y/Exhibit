# Final integration contract

Member 2 publishes this for Members 1, 3 and 4. It only adds to [the V2 contract](v2.md). Every route, field and rule there stays as it is. The exact fields are in [v2-openapi.json](v2-openapi.json), which is generated from the code. All values below are synthetic.

| You are | You build | Read |
|---|---|---|
| Member 1, website | Pages on the routes below | [Connection](#connection-and-permissions), [memory](#memory-on-the-website), [sandbox](#sandbox-on-the-website) |
| Member 3, Fault DNA | Two functions and one new field in the report | [Memory module](#memory-module-member-3), [model usage](#model-usage) |
| Member 4, sandbox | Four small HTTP routes that Exhibit calls | [Sandbox adapter](#sandbox-adapter-member-4) |

## What already existed and is reused

| Need | Use |
|---|---|
| Activity timeline | `GET /api/v2/audit`, with `incident_id` or `plan_id`. New `kind` values: `memory` and `sandbox` |
| What evidence was read, from which source and when | `evidence[]` of an incident: `source`, `observed_at`, `received_at`. The audit entry `investigation / started` lists the `evidence_ids` that were handed over |
| Permission profiles | `mode` in the policy file: `observe`, `recommend`, `controlled`. The server checks it for every proposal, approval and execution |
| Credentials | `GET` and `POST /api/v2/keys`, `POST /api/v2/keys/{key_id}/revoke`. A revoked key stops with the next request |
| Diagnosis, plan, approval, execution, proof, closing | Unchanged |

Website routes need a signed-in member of the workspace, and a write needs the CSRF header, as before. Errors have the shape `{"code", "message", "detail", "request_id", "retryable"}`.

Member 1: `frontend/next.config.ts` passes on a fixed list of routes. Add `connection`, `resolutions` and `sandbox`.

## Connection and permissions

### `GET /api/v2/connection`

What is connected right now, for each environment. It never contains a key.

```json
{
  "workspace": "acme",
  "environments": [{
    "environment": "staging",
    "profile": "controlled",
    "capabilities": [
      {"name": "business_events", "granted": true, "detail": "shop may send them.", "last_received_at": "2026-12-29T10:00:00+00:00"},
      {"name": "logs", "granted": false, "detail": "No server-configured source.", "last_received_at": null},
      {"name": "approved_execution", "granted": true, "detail": "After a person approved the exact plan.", "last_received_at": null}
    ],
    "sources": [
      {"source": "shop", "credential": "api_key", "key_id": "1f0c", "may_send": ["events", "service_snapshots"],
       "last_received_at": "2026-12-29T10:00:00+00:00", "status": "receiving"},
      {"source": "monitor", "credential": "server", "key_id": null, "may_send": ["events", "observations", "service_snapshots"],
       "last_received_at": null, "status": "never"}
    ],
    "services": [{"service": "catalog", "source": "monitor", "last_observed_at": "2026-12-29T10:00:00+00:00", "stale": false, "healthy": true}]
  }]
}
```

- Capability names: `metrics`, `business_events`, `request_checks`, `logs`, `traces`, `configuration`, `repository_access`, `approved_execution`. The list is always complete.
- `granted` is what the server would accept now. `last_received_at` is what really arrived. Show "connected" only for the second one.
- `status`: `receiving` within the last five minutes, `quiet` after that, `never` when nothing came yet.
- `healthy` is `null` when no request check exists.

### Keys

`POST /api/v2/keys` takes two new optional fields. Without them a key behaves as before.

```json
{"source": "shop", "environment": "staging", "permissions": ["events"], "expires_in_days": 30}
```

- `permissions`: `events`, `service_snapshots` or both. The default is both. Anything else that the key sends gets a 403.
- `environment`: default `default`. All active keys of one source share one environment, otherwise 409.
- A key can never send observations. They prove a recovery, and an operator could otherwise prove their own change. Those sources are set on the server with `EXHIBIT_V2_SOURCES`.

## Model usage

Every incident now has `analysis`. It is `null` until the investigation ended, and for incidents that were investigated before this version.

```json
{"decision_source": "memory", "provider": null, "model": null, "model_requests": 0, "fallback_reason": "",
 "memory": "hit", "memory_detail": "Same port mismatch.", "resolution_id": "7a1e", "previous_incident_id": "90bd"}
```

| Field | Meaning |
|---|---|
| `decision_source` | `memory`, `model`, `rules`, or `none` when the investigation failed |
| `model_requests` | How many requests were really sent. **`null` means that nobody reported it, so do not show zero** |
| `fallback_reason` | Why no model decided, for example `timeout` |
| `memory` | `hit`, `miss`, `unavailable`, or `off` when no memory module is set |

Member 3 reports the use in a new optional field of the `Report`:

```json
{"usage": {"provider": "google", "model": "gemini-3.5-flash-lite", "requests": 1, "status": "timeout", "input_tokens": null, "output_tokens": null}}
```

- Count every request that left, also a failed one and a retry. `requests` is 0 only when none was sent.
- `Report.model` names a model only when its answer was used. A report that names one with `requests: 0` is refused.
- Without `usage`, `model_requests` is `null`.

Also new and optional in the `Report`, for the prevention advice:

```json
{"prevention": [{"check": "intended_config", "service": "catalog", "key": "DB_PORT", "expected": "5432", "summary": "Compare DB_PORT with the intended port before a deployment."}]}
```

`check` is `intended_config`, `endpoint_exists`, `healthy_before_deploy` or `duplicate_protection`. It is advice for people. Exhibit runs nothing from it.

## Verified solution memory

1. When an investigation starts, Exhibit asks the module for a fingerprint and keeps it with the incident.
2. It looks up verified resolutions with the same fingerprint, version, workspace and environment.
3. With candidates, it asks the module which one fits. Then it checks the answer itself, see below.
4. On a hit no model is asked, because the investigator is not called at all (or, with Member 3's callbacks, skips its model). The report names the earlier cause and proposes the same change. A person reviews the diagnosis, and the change needs a new plan, test, approval and signature.
5. On a miss, or if the module fails, the normal investigation runs.

A resolution is stored only when a plan became `verified` and a person had confirmed the cause. It is withdrawn for good when a reviewer rejects or corrects a diagnosis that came from it, or when the same change later ends as `not_recovered`.

Exhibit refuses a match unless all of these hold:

- The cited evidence belongs to this incident, is fresh and shows a failure. Nothing conflicts.
- The newest request check of the service still fails.
- The setting still has the value that was replaced then, or the same revision is running.
- The policy of the environment allows this change now, and its mode is not `observe`.

### Memory module (Member 3)

Set `EXHIBIT_V2_MEMORY=v2_investigation.memory`. The module needs two functions, plain or `async`:

```python
from app.v2.contract import Fingerprint, Job, MemoryMatch, Resolution

def fingerprint(job: Job) -> Fingerprint | None: ...
def match(job: Job, candidates: list[Resolution]) -> MemoryMatch: ...
```

```json
{"version": "m3-1", "value": "<64 hex>", "parts": {"service": "catalog", "check": "connection_refused", "key": "DB_PORT"}}
```

```json
{"resolution_id": "7a1e", "reason": "Same port mismatch.", "supporting_ids": ["observation:monitor/r-9"], "conflicting_ids": [], "confidence": "high", "uncertainty": ""}
```

- `None` means that the evidence is not enough for a fingerprint. Then nothing is reused or stored.
- `parts` is what a person may see. No request IDs, times, customer data or secrets. Raise `version` when the rules change, because old fingerprints then no longer match.
- `resolution_id: null` with a `reason` is a miss.
- Neither function may call a model, the network or the database.
- `candidates` has at most five, the newest first.
- Both share the 90 seconds of the investigation.

#### Member 3's callbacks

`v2_investigation.memory` has another form, and Exhibit supports it under the same setting. The investigator then compares the failure itself and calls `memory_lookup`, `policy_allows` and `audit`, as described in `backend/v2_investigation/MEMORY.md`. The refusals above still apply: `audit` raises when one of them objects, and the investigator goes on with its normal work. Exhibit keeps the fields of the signature as `parts` and offers only the newest resolution of each change. The advice from `audit` is stored only once the change is verified.

### Memory on the website

- `GET /api/v2/resolutions?environment=staging&limit=&offset=` and `GET /api/v2/resolutions/{resolution_id}`

```json
{
  "resolution_id": "7a1e", "environment": "staging", "incident_id": "90bd", "plan_id": "c2d4",
  "fingerprint": {"version": "m3-1", "value": "<64 hex>", "parts": {"service": "catalog"}},
  "service": "catalog", "check_service": "catalog", "cause": "DB_PORT points to a closed port",
  "evidence_ids": ["observation:monitor/r-1"], "change": {"type": "set_config", "key": "DB_PORT", "from_value": "5433", "to_value": "5432"},
  "base_revision": "<40 hex>", "prevention": [], "verified_at": "2026-12-29T10:10:00+00:00",
  "verification_ids": ["observation:monitor/r-3"], "withdrawn_at": null, "withdrawn_reason": "",
  "times_matched": 1, "last_matched_at": "2026-12-29T11:00:00+00:00"
}
```

The full history of matches, misses and withdrawals is in the audit with `kind: memory`.

## Sandbox

Off unless `EXHIBIT_V2_SANDBOX` names a file. That file is the allowlist:

```yaml
- workspace: customworks
  environment: staging
  scenarios: [CONFIG_PORT_MISMATCH, ORDER_CONFIRMATION_FAILURE]
  max_duration_s: 300      # 30 to 900
  adapter: {url: "http://127.0.0.1:8780", token_env: EXHIBIT_V2_SANDBOX_TOKEN}
```

- An environment whose name contains `prod` or `live` stops the start.
- Starting needs the roles `operator` and `lab_operator` in `EXHIBIT_ROLES`, a reason and `"authorize": true`.
- One experiment per environment at a time.
- The investigator never learns that an experiment runs. Neither its job nor the evidence mentions it.
- No field can carry a command, SQL, address or deployment target.

### Sandbox on the website

| Route | Body or answer |
|---|---|
| `GET /api/v2/sandbox` | `enabled`, `may_start`, and per environment `available`, `detail`, `max_duration_s`, `scenarios[]` |
| `POST /api/v2/sandbox/experiments` | 202. `{"environment": "staging", "scenario_id": "CONFIG_PORT_MISMATCH", "duration_s": 120, "reason": "Rehearsal", "authorize": true}` |
| `GET /api/v2/sandbox/experiments` | `items`, newest first |
| `GET /api/v2/sandbox/experiments/{experiment_id}` | One experiment |
| `POST /api/v2/sandbox/experiments/{experiment_id}/stop` | 202. Ends it early and asks for the cleanup |

```json
{
  "experiment_id": "0d7e", "environment": "staging", "scenario_id": "CONFIG_PORT_MISMATCH", "state": "running",
  "detail": "", "reason": "Rehearsal", "authorized_by": "alice", "started_at": "2026-12-29T10:00:00+00:00",
  "ends_at": "2026-12-29T10:02:00+00:00", "finished_at": null, "incident_ids": ["90bd"]
}
```

| `state` | Meaning |
|---|---|
| `running`, `stopping` | As the adapter says |
| `cleaned_up` | The adapter says that the original configuration is back. The end |
| `refused` | It never began. The end |
| `unknown` | No usable answer. It still blocks the next experiment |
| `cleanup_failed` | Somebody has to look. It still blocks the next experiment |

`incident_ids` are incidents that opened in this environment while it ran. That is a match in time, not a proven cause.

409: the scenario or environment is not registered, the baseline is not healthy, or another experiment is still active. 403: a role is missing. 503: the adapter does not answer.

### Sandbox adapter (Member 4)

Exhibit calls four routes with `Authorization: Bearer <EXHIBIT_V2_SANDBOX_TOKEN>`. The token has 32 characters or more and no other use.

`GET /v2/sandbox/scenarios`

```json
{"scenarios": [{"scenario_id": "CONFIG_PORT_MISMATCH", "title": "Wrong port", "description": "The catalogue listens on another port.", "baseline_healthy": true, "baseline_detail": "Three checks passed."}]}
```

`POST /v2/sandbox/experiments`, answered with an experiment state

```json
{"experiment_id": "0d7e", "workspace": "customworks", "environment": "staging", "scenario_id": "CONFIG_PORT_MISMATCH", "duration_s": 120, "ends_at": "2026-12-29T10:02:00+00:00"}
```

`GET /v2/sandbox/experiments/{experiment_id}` and `POST /v2/sandbox/experiments/{experiment_id}/stop`, both answered with

```json
{"experiment_id": "0d7e", "state": "running", "detail": ""}
```

- `state` is `running`, `stopping`, `cleaned_up` or `cleanup_failed`.
- Repeating a `POST` with a known `experiment_id` changes nothing and answers with its state.
- 400, 401, 403, 409 and 422 mean that nothing was injected. 404 means that the ID is unknown.
- Refuse an order whose `ends_at` has passed. Exhibit relies on it when a start got lost.
- **Clean up at `ends_at` by yourself,** also when Exhibit is not running. Exhibit asks for a stop after that time as a second safeguard.
- Report symptoms through the normal sources only. Never send the scenario, the cause or the fix as evidence.

## Recovery

- The signed executor of the V2 contract is unchanged.
- There is no route that repeats a payment or an order step. `ORDER_CONFIRMATION_FAILURE` uses the existing Boutique shipping recovery of V1, with its own status check, idempotency and approval. In V2 a reviewer records the real outcome from the receipt.
- `DUPLICATE_CHECKOUT`: a second `succeeded` for the same step makes the transaction `uncertain`. Exhibit then says "possible", because only the payment system knows whether money moved twice.
