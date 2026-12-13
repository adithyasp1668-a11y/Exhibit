# Local demo and verification

The current frontend opens the incident inbox. A fresh database starts empty. The simulator is a separate local service that produces synthetic telemetry. It is optional and has no in-app fault controls. Never present these records as a production cluster.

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

## Blind rehearsal without model usage

From the repository root run `.venv/Scripts/python.exe -m eval.blind --seed 15`. Omit the seed for a shuffled order. Enter a service and fault type separated by a space, or enter healthy, unsure or quit. Fault types are latency, pod_crash, oom and bad_config. The answer appears only after a prediction or abstention. Use quit to stop without revealing the answer.

The exercise uses a fresh in-memory simulator with a fixed clock per case. It includes the 12 standard injections and five separate challenges. A held-out delay affects shipping, a stale metric conflicts with trace duration, one case omits traces, another includes an unrelated rollout, and one has no fault. These are training exercises for human review. They do not run Gemini, save cases, alter the running simulator or count toward benchmark results.
