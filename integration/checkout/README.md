# Single-machine EXHIBIT integration

Run from the Exhibit repository root. Keep this developer setup on loopback. It combines the team’s existing incident, action and SSE endpoints with a customer checkout ledger. The two histories have separate identities and approval flows.

## What to show

1. Open [Customer orders](http://127.0.0.1:3000/transactions) and sign in with the name `operator` and the operator code from the restart steps below. Use this exact address. Sign-in from `localhost:3000` is refused. The operator can see all synthetic orders. The amount outstanding is the sum of confirmed payment receipts without confirmed fulfillment or independently verified recovery. It is exposure, not a realized loss.
2. Select a rejected order and open its linked incident. A committed rejection creates a single incident using a deterministic ID derived from the transaction. Alertmanager signals are retained separately. A coincident alert does not establish an order link.
3. Compare the recorded events, trace IDs, payment and shipment counts. Open [Services](http://127.0.0.1:3000/services) for recent Jaeger parent-child connections and Prometheus measurements. The service map refreshes every 30 seconds and identifies when it is limited to saved cases.
4. Open the rejected order and wait. About 30 seconds after the rejection reaches the backend, the investigation starts by itself. It runs Member 3's journal and telemetry analysis, uses one Gemini request, and shows each check live. The page then explains in plain words what happened, why, the evidence, the money affected and what comes next. The backend tries each order once. If that fails, or the order reached the backend over four minutes late, select **Start investigation** within five minutes of the rejection, while its journal evidence is still in the window. Then confirm, correct or reject the cause and give a reason. The general incident investigation button still uses the team's original orchestrator. They have separate result models. The AI cannot execute a shipping plan. If the model is unconfigured or evidence is missing, read the status and evidence directly. Never present an unavailable result as a diagnosis.
5. Inspect shipping health and the still-open purchase independently. **Preview shipping retry** needs a confirmed or corrected cause. It checks the original payment, explicit rejection, retained fixture, deployment revision, two availability samples, recent successful ShipOrder traffic and cleared alerts. It can expire or be refused.
6. Stop at preview unless the operator has explicitly authorized this particular order. Only with separate approval, review the exact order, enter a reason and select **Approve**. This sends nothing. The same person then selects **Send the shipment** once, before the plan runs out in 180 seconds or less. Wait for the three new journal events and select **Check the result**. A missing response requires reconciliation by action ID. Do not click retry for an unknown shipment. Service repair and order resolution are separate.

## Private local state

The local profile uses a sibling directory `../.work/local-integration/` outside the team repository. Keep the entire directory private. It contains the local SQLite database, credentials, approval signing key and evidence. This machine uses Windows 11, Docker Desktop with Ubuntu-24.04 integration, Python 3.12 and Node 24. The existing virtual environment is `../.work/team312`. Keep the environment on this host. On a fresh checkout prepare it in PowerShell with Python 3.12 and npm available.

```powershell
py -3.12 -m venv ../.work/team312
& ../.work/team312/Scripts/python.exe -m pip install -r backend/requirements.txt -r member3/intelligence/requirements.txt
npm.cmd --prefix frontend ci --ignore-scripts --no-audit --no-fund
npm.cmd --prefix frontend run build
```

Use [the infrastructure runbook](../../infra/monitoring/lab/README.md) to prepare a new host. For an existing lab start Docker Desktop, inspect `bash infra/monitoring/lab/lab.sh status` in WSL and start the named node only if stopped. The checkout and shipping deployments must match the recovery build. On an approved first installation only, build the adapter in WSL with `bash faults/guard/recovery/build.sh ../.work/boutique --test`, run `& ../.work/team312/Scripts/python.exe integration/checkout/provision.py --approved-local-install` from PowerShell, then run `bash faults/guard/recovery/observer.sh --install` and `bash faults/guard/recovery/install.sh --install` in WSL. Provisioning creates separate observer, reader and execution identities. Only the verification key is sent to the adapter. It never replaces an existing Secret.

## Managed restart on Windows

Use this on the provisioned Windows host with Docker Desktop running, Ubuntu-24.04 integrated, the existing kind cluster, private adapter credentials, an initialized operator account and a production frontend build. Rebuild after changes to the website. Stop manual forwards, website, API and sync terminals before switching to managed mode. Run these commands from the repository root.

```powershell
.\exibit.ps1 start
.\exibit.ps1 status
.\exibit.ps1 doctor
.\exibit.ps1 doctor -Json
```

Start reuses the existing cluster, starts its named node if stopped, binds eight loopback forwards, starts the API and site, then waits for a successful journal and alert sync. Repeating start leaves the managed session alone. Visit [Transactions](http://127.0.0.1:3000/transactions). Use the private operator sign-in procedure below. The normal background investigation worker can process newly eligible refusals. Startup creates no test orders, approvals or shipping retries.

Status checks the last successful sync (35 seconds maximum), website, ledger, Prometheus scrape targets and unsilenced alerts. Doctor adds node and deployment readiness, recent logs and traces, storefront, metrics, resource usage, observation samples, the shipping health gate and Gemini configuration. It makes no model request. The gate may return HTTP 409 while alerts are active or recent successful shipping evidence is insufficient. Never override this gate. An unknown shipment requires reconciliation by action ID.

Both checks return exit code 1 if any check fails. With `-Json`, read `schema`, `checked_at` (UTC), `ok` and `checks` keyed by component. Each check has an `ok` boolean. A missing value means unavailable. The ledger reports synthetic USD cents at risk, and container restarts are cumulative. The doctor is an operator diagnostic, never an authorization to ship. It requires a managed session for authenticated probes.

If Prometheus reports a failed scrape, inspect [targets](http://127.0.0.1:9090/targets). A 404 after node restart can indicate a stale connection. Compare the current Service endpoints with the actual destination before considering any approved fix. Ready pods alone cannot prove that metrics are being collected.

When idle, run `.\exibit.ps1 stop` to end the managed session. This leaves Docker, the kind node, volumes and private state intact. Inspect `../.work/local-integration/console.log` and the corresponding component log locally on failure. Keep logs and credentials outside Git. If a forwarded pod is replaced, check status and restart the managed session once the rollout is ready.

Run local diagnostic tests with `& ../.work/team312/Scripts/python.exe -B integration/checkout/test_diagnostics.py`. The recovery test suite includes two independently approved attempts on one synthetic order. After a lost reply the second action and a new preview must both return 409. Run the recovery build with `--test` as above. For a disconnected bridge rebuild use `bash integration/checkout/check.sh --offline` in WSL with a previously successful local `exibit-bridge:tests` image and current `exibit-recovery:tests`. Only the Python dependencies are reused. The current code runs in a network-isolated container.

## Restart the local demo

Use this manual alternative only when the managed session is stopped.

Skip processes already running. Open separate terminals in the repo root. In WSL run the following long-running forwards, one per terminal. Add `$HOME/.local/bin` to PATH for kubectl. Never publish these ports to a shared network.

```bash
bash infra/monitoring/lab/forward.sh
kubectl --context kind-exibit-lab -n boutique port-forward --address=127.0.0.1 deployment/exibit-observer 8766:8766
kubectl --context kind-exibit-lab -n boutique port-forward --address=127.0.0.1 deployment/exibit-recovery 8765:8765
```

In PowerShell, start each long-running command separately. Wait for API readiness before starting watch.

```powershell
& ../.work/team312/Scripts/python.exe -B integration/checkout/local.py api
npm.cmd --prefix frontend run start -- --hostname 127.0.0.1
& ../.work/team312/Scripts/python.exe -B integration/checkout/local.py watch
```

The watch process reads the append-only lab journal in SQLite read-only mode via WSL kubectl, posts events through the authenticated backend intake and mirrors the last 100 Alertmanager receipts every ten seconds. It advances an in-memory row cursor only after acknowledgement. It checks the last row's digest in the same SQLite snapshot, replaying from the beginning if the marker is absent or changed. Restart watch after restoring either database. Replays use the original idempotency keys. Run `& ../.work/team312/Scripts/python.exe -B integration/checkout/test_sync.py` for the cursor tests.

Use `sync` instead of `watch` for one full pass. The trusted operator host leaves the cluster sender's independent acknowledgement table unchanged. A later shared HTTPS deployment will receive its own backlog and must deduplicate by event ID. See [sender handoff](../../faults/guard/HANDOFF.md).

In another PowerShell terminal, check the dashboard connections and copy the operator code for the sign-in screen, where the name is `operator`. Clear the clipboard after pasting. Do not send the code in chat.

```powershell
& ../.work/team312/Scripts/python.exe -B integration/checkout/local.py check
(Get-Content ../.work/local-integration/access.json -Raw | ConvertFrom-Json).operator | Set-Clipboard
```

Use Ctrl+C in the launch terminals to stop the local app and forwards. Keep the Docker node and its persistent storage intact.

## Gemini and testing

Put the provider settings in the private `../.work/local-integration/.env` and restart the API. Use an enabled Gemini model and real project quota limits. Set GEMINI_API_KEY, GEMINI_MODEL, GEMINI_RPM and GEMINI_DAILY. The launcher maps the API key to GOOGLE_API_KEY for ADK. The Member 3 quota ledger controls that package only. The original incident orchestrator has its own calls. No provider call is needed for the isolated tests. Never commit credentials or blind test answers.

```powershell
$py=(Resolve-Path ../.work/team312/Scripts/python.exe).Path
Push-Location backend
& $py -m pytest tests -q
Pop-Location
Push-Location member3
& $py -m pytest intelligence/tests -q
Pop-Location
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run lint
npm.cmd --prefix frontend run typecheck
wsl.exe -d Ubuntu-24.04 -- bash integration/checkout/check.sh
```

The last check uses the prebuilt recovery test image with an ephemeral journal, temporary test signing identity, fixture payment receipts, substituted cluster readiness and the real shipping binary on container loopback. Both FastAPI apps run through test clients. It covers rejected pre-approval execution, wrong revision, signed approval, double submission, delayed events, verification and a conflicting replay. It cannot modify the running lab.

The local browser proxy only exposes the new order and service routes. `POST /api/v1/transactions/events` is server-only. Legacy `/api` routes keep their existing paths. Inspect the local [OpenAPI schema](http://127.0.0.1:8000/openapi.json) for the exact contract. For another computer use a protected tunnel, independent credentials and an approved network configuration. Do not copy the private state directory.
