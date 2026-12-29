# Member 4 • V2 Gemini and verified memory

## One live Gemini request with synthetic evidence

Use Python 3.12, the pinned backend requirements including google-genai 2.34.0,
and pytest. From backend, with an authorized Gemini Developer API key in the
process environment, run in a dedicated PowerShell session.

```powershell
$env:EXHIBIT_V2_GEMINI_SCOPE = "acme/staging"
$env:EXHIBIT_V2_GEMINI_MODEL = "gemini-3.5-flash-lite"
python -m v2_investigation.live_verification --allow-live-gemini
```

Choose a model enabled for the project. The example was used previously and
availability can change. No model listing or separate ping is needed. The
generation itself checks availability. Never paste a key into a command,
report, screenshot or Git file. To use the existing local EXIBIT-Member3-Solo
.env without loading any other fields, replace the last command with

```powershell
python -c "import os,runpy; from pathlib import Path; from dotenv import dotenv_values; os.environ['GOOGLE_API_KEY']=dotenv_values(Path.home()/'Downloads'/'EXIBIT-Member3-Solo'/'.env',interpolate=False).get('GOOGLE_API_KEY') or ''; runpy.run_module('v2_investigation.live_verification',run_name='__main__')" --allow-live-gemini
```

Expected success includes first model 1 and repeat verified memory hit.
The live command uses the local quota ledger and sends only normalized aliases,
failure category and allowed clauses. It uses a temporary SQLite database, real
V2 API, synthetic observations, test reviewers and simulated executor. It advances
the test clock and blocks any second generation. A second attempt fails the
test. A pass proves one accepted response and a stored match in this lab only.

## CustomWorks physical demonstration

Use the shared backend rehearsal in integration/hybrid/V2_STAGING.md, steps 1–9.
The isolated cw_lab command explicitly clears Gemini scope and discards its database.
Use a new rehearsal folder for the first run. Before step 3 add or update these
settings once in the private backend.env, keeping all generated security settings.

```dotenv
EXHIBIT_V2_INVESTIGATOR=v2_investigation.integration:investigate
EXHIBIT_V2_MEMORY=v2_investigation.memory
EXHIBIT_V2_PORT_BINDING=customworks/staging/customworks-api/catalogue-listener/probe/LISTENER_PORT/target/EXPECTED_PORT
EXHIBIT_V2_GEMINI_SCOPE=customworks/staging
EXHIBIT_V2_GEMINI_MODEL=gemini-3.5-flash-lite
```

Supply GOOGLE_API_KEY privately to the backend process only. Keep the same
policy, signing keys, database, deployment revision and connector identities.
Check the pinned CustomWorks PR and CI prerequisites in the staging runbook.
Only stage faults with permission in the disposable project.

1. Follow steps 3–5. In the authorized incident detail GET /api/v2/incidents/{incident_id},
   inspect analysis and report. Require memory miss, decision_source model,
   model_requests 1 and three supporting IDs for a live first occurrence.
   A rules result is still useful but does not prove AI. No order impact is inferred.
2. Follow steps 6–8 for a human-reviewed PORT correction from 4001 to 4000.
   Verify the plan after two healthy readings, close the incident and confirm
   its entry in GET /api/v2/resolutions. Save only the incident and resolution IDs.
3. Let the connector clean up. Keep the backend database. Wait 31 minutes
   after the last old observation so the 30-minute evidence window excludes
   the earlier deployment. Do not edit timestamps or purge records.
4. With fresh permission repeat the connector step using the same settings.
   Require a new incident ID, analysis.memory hit, decision_source memory,
   previous_incident_id equal to the first ID, matching resolution_id,
   model_requests 0, review null and no plans. No execution should occur.
   Any correction still needs a fresh diagnosis review, tested plan, approval
   and signed execution. Preserve the audit trail and clean up per the runbook.

## Diagnosing failures

V2 uses Gemini only. V1 OpenAI configuration does not enable a V2 provider.
The SDK makes one attempt. The request hook counts HTTP dispatch attempts,
including failures, independently of whether Google bills them. A blocked local
quota, duplicate incident or failed scope check sends zero requests.
The HTTP timeout is 12 seconds and the outer deadline is the smaller of
15 seconds and remaining job time minus one second. Check report.usage.status.

* connect_timeout or read_timeout identifies the transport stage. Generic timeout
  can also be the outer deadline or HTTP 408/504. The old timeout has no proof
  of a specific cause.
* rate_or_quota_limit is HTTP 429. quota_blocked is local admission control.
* model_or_endpoint_not_found is HTTP 404. access_denied is HTTP 403.
* invalid_output, output_truncated and incomplete_response use local rules.
  Keep safe status and elapsed time only. Do not log SDK exceptions or bodies.

For offline reproduction from backend run
`python -m pytest -q v2_investigation/tests/test_verification.py`.
These tests mock the HTTP transport and executor. They use no live provider.
