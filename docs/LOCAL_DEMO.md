# Local demo and verification

The homepage contains labeled static examples. Open /incidents for the workspace. A fresh database starts empty. The simulator is a separate local service that produces synthetic telemetry. In local simulator mode, sign in as a reviewer and open Fault Lab in the inbox. Select Blind or a named exercise, approve the start, open the returned case and run its investigation. Return to the inbox and reveal the result before clearing. Clearing resets the dedicated simulator including history. Use one simulator per operator. Never present these records as a production cluster.

## Local rehearsal on Windows

Use Python with the backend dependencies, Node and npm. Run each block from the repository root. In the first terminal install the dependencies once.

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
npm.cmd ci --prefix frontend --ignore-scripts
```

For local rehearsal keep the simulator on loopback. This first server generates telemetry without calling Gemini.

```powershell
.venv/Scripts/python.exe -m uvicorn simulator.app:app --host 127.0.0.1 --port 9900
```

In a second terminal use a fresh local database for the rehearsal. Configure a private Gemini API key and reviewer tokens only in the backend environment when needed. Reviewer credentials use the format in backend/app/auth.py. Never put these in frontend variables. Leave tokens unset for read-only review and action controls.

```powershell
$env:EXHIBIT_SIMULATOR_URL="http://127.0.0.1:9900"
$env:PROMETHEUS_URL=$env:EXHIBIT_SIMULATOR_URL
$env:LOKI_URL=$env:EXHIBIT_SIMULATOR_URL
$env:JAEGER_URL=$env:EXHIBIT_SIMULATOR_URL
$env:KUBECONFIG=(Resolve-Path simulator/kubeconfig.yaml).Path
$env:EXHIBIT_DB_PATH="$PWD/rehearsal.db"
$env:GEMINI_MODEL="gemini-3.5-flash-lite"
.venv/Scripts/python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

In a third terminal build and serve the frontend.

```powershell
$env:NEXT_PUBLIC_API_URL="http://127.0.0.1:8000"
Set-Location frontend
npm.cmd run build
npm.cmd run start -- -H 127.0.0.1 -p 3000
```

Open http://127.0.0.1:3000/incidents and verify simulated mode before injecting anything. To submit a synthetic alert, use a fourth terminal on a dedicated simulator with no active fault.

```powershell
$api="http://127.0.0.1:8000/api"
$sim="http://127.0.0.1:9900/sim"
if ((Invoke-RestMethod "$api/config").data_source -ne "simulated") { throw "Expected simulator" }
if ((Invoke-RestMethod "$sim/state").injected.active) { throw "Existing active fault" }
$result=Invoke-RestMethod "$sim/inject" -Method Post -ContentType "application/json" -Body '{"scenario_id":"S01","notify":true}'
$result.incidents
```

Open the returned incident ID. Starting a new investigation or asking Copilot calls Gemini and can incur charges. Existing saved evidence can be inspected without another generation. After the investigation, clear the fault in the fourth terminal and verify the active flag is false. Use the same cleanup if the run fails.

```powershell
(Invoke-RestMethod "$sim/clear" -Method Post).injected.active
```

## What was measured

On the original development laptop the saved case INC-20261213-BDFEBB contains seven exhibits. It is local and absent from a fresh checkout. See DEVELOPMENT_STATUS.md for the S01 result, the separate S10 recovery rehearsal and limitations. The reviewer rehearsal used an isolated database and seeded proposals. The frontend labels recovery unverified until an independent check is available. Real cluster setup remains separate.

For a no-cost comparison use Case JSON and run the following command with the correct scenario for the saved case. Do not infer superiority from a single example.

```powershell
.venv/Scripts/python.exe -m eval.offline_compare CASE.json faults/scenarios/s01-catalog-delay.yaml
```

## Checks without model calls

Run backend tests from backend using the virtual environment and python -m pytest -q. From frontend use node --test src/lib/*.test.mjs and npm.cmd run lint. The separate browser checks in frontend/tests require local Chrome, playwright-core and axe-core available to Node. Run live-case.cjs and accessibility.cjs with a saved simulated incident ID. review_check.py runs its own isolated API, simulator and temporary reviewer. It exercises simulated changes only. Test fixtures are excluded from the app. The automated accessibility scan covers selected page states rather than full manual conformance.


## Fault Lab verification

Use a dedicated loopback simulator and the same simulator for all telemetry URLs and kubeconfig. The backend and simulator are single-process local services. The simulator control port is trusted and should remain private. An exercise resets simulator history and clears its synthetic source outage on cleanup. Saved Exhibit cases remain in SQLite. The lab does not operate on an external application.

Blind selection draws uniformly from the 17 entries. Only the symptom, time window and telemetry enter the investigation. Prior incident memory is disabled for lab cases. The answer key stays outside exported cases. Reveal after a completed investigation, before resetting. If an injection is interrupted, refresh the lab to inspect or clear the active exercise.

| Exercise | Expected observation |
|---|---|
| S01–S12 | Standard definitions and answer keys in faults/scenarios |
| V01 | Frontend delay outside the standard latency service set |
| V02 | Catalog delay with a nearby unrelated frontend rollout |
| V03 | False alert on healthy services. Look for insufficient evidence |
| V04 | Slow catalog spans conflict with a flat latency metric |
| V05 | Catalog delay with Jaeger offline |

Run backend tests with the backend Python environment from the repository root using `python -m pytest -q backend/tests eval/test_offline_compare.py`. Run `node frontend/tests/lab-browser.cjs` with playwright-core and Chrome against the local frontend. QA_BASE overrides the default frontend address. The browser test supplies isolated API responses. The backend test uses seeded findings to check reveal and reset.

## Real application boundary

CustomWorks was inspected read-only via its repository listing and backend dependency names. Express and PostgreSQL are present. The repository URL alone supplies no running staging measurements. To connect without app edits, use existing team-owned test telemetry with service labels matching the alert and the metric names in backend/app/tools/prometheus.py. Check the configured trace, log and metric endpoints against a known staging request before collecting results. Keep simulator mode off for that run. External verification remains open.

## Offline rehearsal with fictional data on macOS

From the Exhibit root, start `bash demo/api.sh` and `bash demo/web.sh` in separate terminals using the installed backend virtual environment and frontend dependencies. Open http://127.0.0.1:3101/incidents. Each API start creates a separate ignored SQLite database. The lab uses loopback ports 19900 and 18001. Stop each terminal with Ctrl+C.

Select Simulated cluster and enter the public dummy reviewer token `demo-reviewer-0001` for Asha Demo. Keep this rehearsal on loopback. Inspect the saved catalogue slowdown or open the new checkout case and select Start investigation. Check the rollout and refused port before reviewing. Use Fault Lab to reveal or clear the active case. Only one exercise is active, so review the saved case without rerunning it against the checkout exercise.

Local rules cover the seeded slowdown and checkout configuration examples. Other scenarios can be inconclusive. Confidence values are illustrative. Questions use keyword lookup. Neither scores nor timings are Gemini measurements. No CustomWorks services are required.
