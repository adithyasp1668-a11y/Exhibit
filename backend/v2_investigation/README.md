# M3 V2 investigation handoff

Local branch `v2/investigation` starts at reviewed `cfff2f49e2381fba715080f38e081b3b92c1eca8`. At inspection only main was advertised, at `2a87edf5f843eb83bd0102ac63a8be579bb437e5`. It includes the reviewed commit. M2 should confirm the integration target, import path and evidence bindings. This standalone draft adds no routes or shared schema edits. It does not connect itself to the dashboard.

## Python interface for M2

Run with backend on the Python path. Import from the existing backend process only after policy, environment and credential checks. The host constructs the packet, never a public client.

```python
from v2_investigation import Snapshot, investigate
from v2_investigation.types import Receipt

# authenticated_event is already validated by app.v2.contract.Event
receipt = Receipt.from_event(authenticated_event)
snapshot = Snapshot.model_validate(host_scoped_packet)
report = await investigate(snapshot)
```

Inspect `Snapshot.model_json_schema()` for the private input definition. All times are millisecond UTC ending in Z. M2 sets as_of, incident_id, workspace, environment, service, dependency, trace_id and deployed_sha. observations carry the same scope and individual evidence_id, observed_at, freshness, source, kind, optional numeric value and trace_id. Bind each source and service pair server-side. Use only sanitized opaque identifiers. M2 must verify trace-to-receipt linkage and redact validation errors. Never load evidence_ref as a URL. Supply receipt time as observed_at. A snapshot covers one transaction, trace and directed service pair.

| Source | Accepted observation | Value |
|---|---|---|
| trace | call_failed, call_ok, connection_refused | trace ID required |
| deployment | revision_changed | timestamp of rollout |
| probe | dns_ok, endpoints_ready, auth_ok | 1 pass or 0 failure |
| metric | error_percent | 0–100 |
| receipt | event | validated event and linked trace ID |
| log | log_error | linked trace ID, text discarded |
| config / registry | deployed_port / intended_port | integer, verified separately by M4 |

Report keys include incident_id, scope, observations, topology, source_mapping, correlation, excluded, ranked_findings, assessment, gaps, risk, business, proposed_change and provider. Findings contain cause, service, dependency, supporting_ids, conflicting_ids, assessment and reason. Uncontested findings rank first, then distinct source types and temporal proximity. At most three are shown. Generic errors and time correlation alone cannot identify a cause. Unknown business outcomes stay blocked. No report authorizes dispatch or proves resolution.

The Git reader maps only the Exhibit CustomWorks deployment declaration in integration/customworks/app.yaml at a supplied full SHA. The reviewed Git object cites lines 2–3. This is a configuration declaration. It does not establish a live revision, repository access for customer code, or an observed call. Other services or missing objects report a gap.

Default operation is local. Only after separate authorization may the trusted host pass authorized_model as a Gemini model ID. Provider review is limited to aliased readiness probes, with Google ADK and Fault DNA citation checks. No raw text, source, customer IDs or receipts leave the module. The local SQLite quota ledger reserves one attempt per workspace/environment/incident including failures. Duplicate calls return prior status without reusing a stale answer. Multiple hosts need M2 shared admission control. Calls count adapter attempts. Billing and network counts require independent measurement.

Only M4-confirmed identifiers may be passed by M2 as verified_port_ids in deployed, intended order. Both readings must be in scope. A review proposal additionally needs a mapped revision, a deployment record, a refused connection, passing DNS, endpoint and credential checks, and no excluded or conflicting readings. It contains values, evidence IDs, risks, checks and rollback prerequisites only. M2 owns policy, exact change digest, approval and expiry. No automatic retries, execution or recovery.

## Offline checks from backend

Use Python 3.12 with intelligence/requirements.txt and PyYAML for the backend contract test. Keep the Git history containing the reviewed base. No environment flags, keys or live systems are needed.

```powershell
& $py -m pytest -q v2_investigation/tests
& $py -m pytest -q -s v2_investigation/tests/test_report.py::test_example_reports
& $py -m pytest -q intelligence/tests v2_investigation/tests
& $py -m evaluation.phase14
```

The example test prints three labeled test-only reports. trace1 and check1 are fixture IDs. No live evidence IDs were available. The revision mismatch test uses a different SHA. The wrong-port scenario awaits M4 verification of both readings. No live provider, deployment, customer outcome or recovery test was authorized.

Known baseline issue for M2: phase14 detects InvestigationInput.model_id schema drift. The checked-in pattern allows Gemini, while the runtime also allows GPT. Evidence, Finding and Progress match. Coordinate changes before publishing any contract.
