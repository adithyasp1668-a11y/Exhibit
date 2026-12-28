# M3 investigation plugin for M2 review

Base 7384762d111a6a8b2837b893784730deeaaa86ed. No backend edits or new HTTP fields. The original app.v2.investigator:member3 runs local rules and omits configuration, event context and provider metadata. Its Probe types have no port checks. The earlier M3 model call only checks readiness. This plugin reuses that backend function for deterministic causes, then adds context and an optional Gemini selection. It does not call the earlier provider path.

## Opt-in wiring

M2 must review and configure the host. Include backend on PYTHONPATH. In the existing isolated backend environment select EXHIBIT_V2_INVESTIGATOR=v2_investigation.integration:investigate. Keep EXHIBIT_V2=1 isolated. Reset the investigator to app.v2.investigator:member3 to revert. No credentials are needed for local rules.

Only after explicit external processing authorization, the host may set EXHIBIT_V2_GEMINI_SCOPE to the exact workspace/environment string, EXHIBIT_V2_GEMINI_MODEL to an approved Gemini ID and GOOGLE_API_KEY via its secret store. Never derive settings from a request. Do not enable in an environment with uncontrolled access or a read-only quota store. The plugin uses google-genai, one attempt, no tools. It sends only check categories, per-request aliases and safe choices. Gemini selects a mechanism and follow-up from validated options. No generated free text reaches the report. The model field is set only on a validated answer. Gaps carry fallback status and event context. Local SQLite suppresses repeated calls per workspace, environment and incident, including failed attempts. M2 must retain the single-job claim across hosts.

## M4 evidence binding

Use fresh authenticated observations with a 40-character running Git SHA and a failed call probe naming dependency and trace. A catalogue metric alone cannot establish a cause. The optional host-only EXHIBIT_V2_PORT_BINDING is eight slash-separated components in this order:

    workspace/environment/caller/dependency/runtime_source/current_key/intended_source/intended_key

M2 and M4 must agree that each named key exclusively represents that dependency on the caller. Both sources must be distinct authenticated sources supplying deployment readings for the same caller and SHA. Keys must be uppercase and end in PORT. No default port. Disagreement within a source suppresses the comparison. A difference is a configuration observation, not proof of causation. No plan or action is submitted. Event counts cover only supplied incident events and cannot prove payments, unique affected orders, monetary loss or recovery.

## Verification

From backend with its dependencies installed, run python -m pytest -q intelligence/tests v2_investigation/tests. From backend run python -m pytest -q tests/test_v2_incidents.py. Tests use isolated observations and provider doubles. No live Gemini or customer deployment claim.

## Final integration after restructure

Run from backend with the project's locked dependencies. Tested locally with Python 3.12, google-genai 2.34.0 and Pydantic 2.14.4. The loader resolves this plugin with backend on the Python path. The original app.v2.investigator:member3 remains a local-only alternative. Use the following server configuration for an isolated, authorized staging rehearsal.

```dotenv
EXHIBIT_V2=1
EXHIBIT_V2_INVESTIGATOR=v2_investigation.integration:investigate
EXHIBIT_V2_PORT_BINDING=customworks/staging/customworks-api/catalogue-listener/probe/LISTENER_PORT/target/EXPECTED_PORT
```

Leave the model unset for local rules. Only after external processing consent, supply GOOGLE_API_KEY through the backend secret store and set both variables below. Select a model listed for the authorized project with generateContent support. The model below is the team's earlier working identifier. Its current availability has not been verified.

```dotenv
EXHIBIT_V2_GEMINI_SCOPE=customworks/staging
EXHIBIT_V2_GEMINI_MODEL=gemini-3.5-flash-lite
```

M2 must authenticate both connector sources. Use a fresh request with a failed trace for customworks-api calling catalogue-listener. Supply fresh deployment readings for the same service and running SHA from probe (LISTENER_PORT plus the existing executor PORT) and target (EXPECTED_PORT). Both readings must describe actual measurements. Distinct credentials alone do not establish independent trust. Do not pass a synthetic checkout event. The incident job uses service, null workflow and null step. Monitor the failed request again after a separately authorized fix. Confirm the deployed revision, listener, two consecutive successful checks and any linked business outcomes separately.

The plugin does not populate proposed_change or authorize review, deployment or retries. A non-null model means a response passed citation and clause validation. Low confidence indicates conflicting, competing or uncertain readings. Medium remains provisional. Missing findings require better evidence. Review report.gaps for exclusions and provider status.

### Provider triage

The earlier provider_error did not preserve its cause. Offline SDK tests intercept transport and verify JSON schema serialization, truncated or blocked responses, parsing and validation. They cannot establish model availability or explain the historical error. The request uses the SDK's JSON Schema field with strict local validation. No raw exception or provider text is displayed.

| Status | Check |
|---|---|
| disabled, scope_not_authorized | Model opt-in and exact server-side scope |
| missing_api_key, authentication_failed, access_denied | Backend secret injection, project permissions and API restrictions |
| invalid_model_id, model_or_endpoint_not_found | Bare model ID, availability and generateContent support |
| request_rejected | Provider request compatibility, API key validity and schema |
| invalid_output, incomplete_response, empty_or_blocked, output_truncated | Required fields, exact allowed choices, finish reason and output limit |
| rate_or_quota_limit, quota_blocked, ledger_unavailable | Provider budget, local quota or writable backend/runs ledger |
| deadline, timeout, connection_failed, provider_unavailable | Job age, network path or provider status |
| sdk_or_configuration_error, provider_runtime_error, provider_http_error | Check locked SDK and sanitized runtime diagnostics |
| deduplicated | Existing incident reservation. Do not delete the ledger or automatically retry |
| insufficient_or_conflicting | Resolve disagreements before requesting AI assistance |

Run from backend with python -m pytest -q intelligence/tests v2_investigation/tests tests/test_v2_incidents.py. No external model is required for this suite.
