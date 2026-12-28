# Local demo and verification

The homepage contains labeled static examples. Open /incidents for the workspace. A fresh database starts empty. The simulator is a separate local service that produces synthetic telemetry. In local simulator mode, sign in with the lab_operator role, open Recovery and select Practice. Pick a fault, select Break it, open its incident and run the investigation. Return to Practice and show the real cause before repairing the shop. Clearing resets the dedicated simulator including history. Use one simulator per operator. Never present these records as a production cluster.

## Local rehearsal on Windows

Use Python 3.11 or newer, Node.js 22 LTS or newer and npm. For a source ZIP, extract into a new folder and open PowerShell inside Exhibit, beside README.md. Git is optional for this route. For Git checkouts, use the same revision on both machines. Compare `git rev-parse --short HEAD` and `git status --short`. Local edits require a separate source handoff until published. Keep all three servers on the same laptop. Both laptops can use the same port numbers on loopback.

Create your own virtual environment, tokens and database. Never copy another installation’s .env, .venv, node_modules, .next, SQLite files or private kubeconfigs. If upgrading a checkout with a previously tracked backend/.venv, create the new root environment below before relying on it. The simulator uses the bundled simulator/kubeconfig.yaml. Run each block from the repository root in PowerShell. In the first terminal install the dependencies once.

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
npm.cmd ci --prefix frontend --ignore-scripts
```

The backend refuses alerts without a token. Put ALERTMANAGER_TOKEN, a random value of at least 32 characters, in the ignored root .env. The backend reads it there and the simulator needs it in its own terminal.

For local rehearsal keep the simulator on loopback. This first server generates telemetry without calling Gemini.

```powershell
$env:ALERTMANAGER_TOKEN=(Select-String -Path .env -Pattern '^ALERTMANAGER_TOKEN=(.+)$').Matches[0].Groups[1].Value.Trim()
$env:ALERT_WEBHOOK_URL="http://127.0.0.1:8000/api/alerts/alertmanager"
.venv/Scripts/python.exe -m uvicorn simulator.app:app --host 127.0.0.1 --port 9900
```

In a second terminal use a fresh local database for the rehearsal. Configure a private Gemini API key and reviewer tokens only in the backend environment when needed. For AI and review, put GEMINI_API_KEY and EXHIBIT_REVIEWERS in the ignored root .env before starting the API. Use reviewer names with independent random tokens of at least 16 characters, as described in [auth.py](../backend/app/auth.py). A reviewer who submitted the alert needs a second reviewer to approve the action. Never put these in frontend variables. Without EXHIBIT_REVIEWERS nobody can sign in, and the workspace stays empty. Practice needs EXHIBIT_ROLES with lab_operator beside your other roles, for example `alice:reviewer,alice:operator,alice:lab_operator`.

```powershell
$env:EXHIBIT_SIMULATOR_URL="http://127.0.0.1:9900"
$env:PROMETHEUS_URL=$env:EXHIBIT_SIMULATOR_URL
$env:LOKI_URL=$env:EXHIBIT_SIMULATOR_URL
$env:JAEGER_URL=$env:EXHIBIT_SIMULATOR_URL
$env:KUBECONFIG=(Resolve-Path simulator/kubeconfig.yaml).Path
$env:EXHIBIT_DB_PATH="$PWD/rehearsal.db"
$env:FRONTEND_ORIGIN="http://127.0.0.1:3000"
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
$signIn=@{Authorization="Bearer "+(Read-Host "Your reviewer token")}
if ((Invoke-RestMethod "$api/config" -Headers $signIn).data_source -ne "simulated") { throw "Expected simulator" }
if ((Invoke-RestMethod "$sim/state").injected.active) { throw "Existing active fault" }
$result=Invoke-RestMethod "$sim/inject" -Method Post -ContentType "application/json" -Body '{"scenario_id":"S01","notify":true}'
$result.incidents
```

Open the returned incident ID. Starting a new investigation or asking Copilot calls Gemini and can incur charges. Existing saved evidence can be inspected without another generation. After the investigation, clear the fault in the fourth terminal and verify the active flag is false. Use the same cleanup if the run fails.

```powershell
(Invoke-RestMethod "$sim/clear" -Method Post).injected.active
```

## What was measured

On the original development laptop the saved case INC-20261213-BDFEBB contains seven exhibits. It is local and absent from a fresh checkout. See DEVELOPMENT_STATUS.md for the S01 result, the separate S10 recovery rehearsal and limitations. The reviewer rehearsal used an isolated database and seeded proposals. For S01, block a proposed restart because it does not clear the injected delay. For an approved simulator action, wait at least 12 seconds and use **Check recovery**. Check the three readings and their timestamp, then confirm alert clearance separately. A failed refresh leaves the previous timestamp in place. See [recovery semantics](API_CONTRACTS.md#simulator-recovery-observations). Real cluster setup remains separate.

For a no-cost comparison use Case JSON and run the following command with the correct scenario for the saved case. Do not infer superiority from a single example.

```powershell
.venv/Scripts/python.exe -m eval.offline_compare CASE.json faults/scenarios/s01-catalog-delay.yaml
```

## Historical comparison

Open [Evaluation](http://127.0.0.1:3000/evaluation) with a fresh database. Expand the 12 scenarios to inspect each first prediction, the expected cause and the three unanswered configuration cases. With Git history containing 9f0eff5, regenerate the bundled JSON from the repository root using `.venv/Scripts/python.exe -m eval.replay_archive`. A source-only copy can display the saved results. The replay does not issue model requests. The current raw-log comparison is separate.

Show the [trace outage](LIVE_CHECK.md) too. On a separate S01 run with Jaeger unavailable, Gemini implicated the frontend incorrectly. Neither that check nor the historical replay establishes present-day accuracy.

## Checks without model calls

From the repository root run `.venv/Scripts/python.exe -m pytest -q backend/tests` and `.venv/Scripts/python.exe -m pytest -q eval`. From frontend use node --test src/lib/*.test.mjs and npm.cmd run lint. The separate browser checks in frontend/tests require local Chrome, playwright-core and axe-core available to Node. Run live-case.cjs and accessibility.cjs with a saved simulated incident ID. review_check.py runs its own isolated API, simulator and temporary reviewer. It exercises simulated changes only. Test fixtures are excluded from the app. The automated accessibility scan covers selected page states rather than full manual conformance.

## Blind rehearsal without model usage

From the repository root run `.venv/Scripts/python.exe -m eval.blind --seed 15`. Omit the seed for a shuffled order. Enter a service and fault type separated by a space, or enter healthy, unsure or quit. Fault types are latency, pod_crash, oom and bad_config. The answer appears only after a prediction or abstention. Use quit to stop without revealing the answer.

The exercise uses a fresh in-memory simulator with a fixed clock per case. It includes the 12 standard injections and five separate challenges. A held-out delay affects shipping, a stale metric conflicts with trace duration, one case omits traces, another includes an unrelated rollout, and one has no fault. These are training exercises for human review. They do not run Gemini, save cases, alter the running simulator or count toward benchmark results.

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

From the Exhibit root, run `bash demo.sh` in one terminal using the installed backend virtual environment and frontend dependencies. Open http://127.0.0.1:3101/incidents. Each API start creates a separate ignored SQLite database. It is deleted when the demo stops, so take screenshots of a run before you stop it. The lab uses loopback ports 19900 and 18001. Press Ctrl+C in the launcher terminal to stop all three services. Stop any other `npm run dev` in `frontend` first, because Next allows one development server per folder.

Select Sign in and enter the name `Asha Demo` with the public dummy code `demo-reviewer-0001`. Asha opened both incidents. To approve a fix, sign in as `Ben Demo` with `demo-reviewer-0002`, because nobody can approve a fix for an incident they opened. Keep this rehearsal on loopback. Inspect the saved catalogue slowdown or open the new checkout case and select Start investigation. Check the rollout and refused port before reviewing. Use Recovery, then Practice, to reveal or clear the active case. After running a fix, the numbers need about a minute to fall below the limit. Only one exercise is active, so review the saved case without rerunning it against the checkout exercise.

Local rules cover the seeded slowdown and checkout configuration examples. Other scenarios can be inconclusive. Confidence values are illustrative. Questions use keyword lookup. Neither scores nor timings are Gemini measurements. No CustomWorks services are required.

## Presenting automatic fixes

Run `./demo.sh auto` and open http://127.0.0.1:3101/incidents next to the terminal. Stop a running demo and any `npm run dev` in `frontend` first. No sign-in is needed to follow along. The script only injects two faults and reads what Exhibit saved. It never investigates, approves or runs a command.

| Time | What happens | What to point out |
|---|---|---|
| 0:00, Enter | The storefront is slow | The alert arrives and nobody touches Exhibit |
| 0:05 | Handed to a person | The limit marked NOT MET. Exhibit does not guess |
| Enter | Checkout breaks after a bad setting | Every limit is listed with its evidence |
| +0:05 | The fix is deployed | It was tried on a copy first. The audit trail says `Exhibit autopilot`, not a person |
| +0:05 to +5:05 | Recovery checks every 15 seconds | Error rate falls below 5%. Open the incident and show its timeline and evidence |
| +5:05 | Closed as fixed | Exhibit waits the full five minutes before it says so |

To show the stop switch, sign in as `Asha Demo` with `demo-reviewer-0001`, open Settings and select Stop automatic fixes. Do this after the second incident is fixed, or before it starts to show that Exhibit then leaves the alert alone. In that case the story in the terminal ends with an error, because it waits for a fix.

Say plainly what this is: a simulated shop, with local rules in place of an AI model. An AI model takes longer to investigate. On a real cluster Exhibit still hands every fix to a person. Server logs are in `demo/.local/auto.log`.
