# Development status

## Local handoff · 14 December 2026

Start with the [two-laptop guide](LOCAL_DEMO.md) and [roadmap](MASTER_ROADMAP.md). The earlier entries below describe specific revisions. The homepage offers a sample walkthrough. The incident inbox includes Fault Lab and service health. The backend serializes investigation starts, bounds model evidence, supports blind exercises, flags duplicate traces and provides reviewer-requested simulator recovery observations. The evaluation screen separates historical replay from current paired results. Repeated model benchmarks, timed user comparisons and deployment validation remain open.

## Current local verification through phase 7

### 2026-12-14 · CustomWorks prerequisites

Follow-up found the API exited on its first five-minute reconciliation query because the fixture lacked orders. Added a permanently empty orders table and a database readiness query. Recreated the disposable database, invoked the actual reconciliation job directly (true), verified zero orders and repeated the catalogue check (HTTP 200). Both containers healthy after the check. No kind cluster exists in this Docker context.

Installed Colima, Docker, Compose, kind, kubectl and Helm. Verified the [isolated catalogue](../integration/customworks/README.md) on colima-exhibit with Compose. Both services healthy. GET /api/products/public returned HTTP 200 with only cw-demo, Exhibit test mug, price 250 and stock 12. CustomWorks a38bf7a was read via archive. No cluster or telemetry integration was tested.

Local ignored Gemini configuration changed from gemini-flash-latest (metadata 404) to gemini-3.5-flash-lite (metadata 200, SDK lists generateContent). Zero generation requests and $0 spent. Quota and inference remain unverified. Owner review selected. No saved claims available. The offline worksheet regression passed with python -m pytest -q eval/test_claim_review.py. No quality target was scored.

Working tree based on 675db7b. Steps below cover local functionality. Repeated quality targets, reviewed semantic accuracy and real application telemetry remain open.

### 2026-12-13 · Phase 2 follow-up

Restored the historical landing experience with two static examples isolated from the workspace. Lint passed. Local Chrome checked overflow at 320, 390, 768 and 1440 px, network selection, replay navigation, simulated review through approval and benchmark switching. No live action occurred.

### 2026-12-13 · Phase 3.3 follow-up

Added a 30-second refresh for six Prometheus readings on the selected or latest alert service. test_health passed for zero, stale and unavailable readings. Lint and 33 frontend tests passed. External telemetry still unverified.

### 2026-12-13 · Phase 4 follow-up

104 backend tests and 33 frontend tests passed, including simulator tool events, dependency links, findings, timeline and recovery. This checks the local flow only. The recorded Jaeger miss remains relevant.

### 2026-12-13 · Phase 5 follow-up

Six evidence frontend tests and six backend checks (milestones and test_backend) passed. Copilot withholds weak matches, reversed wording and missing measurements. Diagnosis checks downgrade suspect claims. These conservative rules can withhold valid negative findings and do not measure the ≥90% human-reviewed support goal.

### 2026-12-13 · Phase 6 follow-up

107 backend tests passed. Eight simultaneous starts on one SQLite case yielded one start and one audit event. Oversized compact results are omitted before storage or model delivery. This budget estimates unique tool payloads, not total billed tokens. Degraded evidence now marks findings inconclusive, disables proposals and scores as a miss. Live Gemini quality remains unmeasured.

### 2026-12-13 · Phase 7 follow-up

Local Fault Lab verified with 108 backend tests plus one offline comparison test. test_lab_flow exercised S01–S12, V01–V05 and random blind selection through the reviewer API, blocked early reveal, checked case identity and reset each run. A seeded ranking tested reveal, not Gemini accuracy. Answers live separately in SQLite. Chrome lab-browser.cjs checked fixture-based health, reveal and cleanup at 390 and 1440 px. Production build, lint and 33 frontend tests passed. No CustomWorks changes, real cluster trials or paid benchmarks. See LOCAL_DEMO.md for limits.

## Prior audit and implementation history

## 2026-12-13 recheck through phase 7

Reviewed main at 9cd8796 against the original phase definitions. See the [acceptance record](REQUIREMENTS_MATRIX.md#phase-07-recheck). The roadmap checkboxes include historical work.

| Step | Current evidence and remaining scope |
|---|---|
| 0 | Historical Windows setup, screenshots and [Gemini observations](LIVE_CHECK.md) are documented. Local backend and simulator checks repeated below. |
| 1 | Brand assets, layout, shared controls and reduced motion rules remain in frontend/src. Prior browser checks are historical. |
| 2 | Absent in this checkout. Commit ae2510b removed the landing components including the network, replay, review and benchmark. [Home](../frontend/src/app/page.js) redirects to the inbox. Direct access remains. |
| 3 | Workspace, reviewer status, filters, history, alert form and shortcuts remain. The [inbox](../frontend/src/app/(workspace)/incidents/page.js) counts incident workload. Live service health in 3.3 is unverified. |
| 4 | [Incident detail](../frontend/src/app/(workspace)/incidents/[id]/page.js) connects activity, topology, findings, uncertainty, timeline and stream recovery. Local tests cover logic. No new live browser run. |
| 5 | Viewer and citation checks present. [Evidence tests](../frontend/src/lib/evidence.test.mjs) explicitly accept a reversed claim without warning. [Proof linking](../backend/app/proof_linker.py) checks ID membership. Reviewed factual support remains open. |
| 6 | Partial. Distinct cases persist. [Start](../backend/app/cases.py#L166) reads then writes separately. Simultaneous starts on the same case are unverified. [Context accounting](../backend/app/orchestrator.py#L251) checks before fetching and adds the result at line 276, allowing overshoot. |
| 7 | Partial. All [12 scenarios](../faults/scenarios) inject and clear in process. Eight include unrelated changes. FaultLab.js was removed in ae2510b. Blind reveal and dedicated held-out, healthy, conflicting and incomplete variants remain open. Simulator cleanup checks active flags only. |

Checks from the repository root on this revision

- `backend/.venv/bin/python -m pytest -q backend/tests --tb=short` passed 103 with six warnings after allowing the local simulator to bind a port.
- `node --test frontend/src/lib/*.test.mjs` passed 33. `npm --prefix frontend run lint` passed.
- `backend/.venv/bin/python frontend/tests/case_isolation.py` passed 12 distinct concurrent cases and sequential duplicate rejection.
- `backend/.venv/bin/python frontend/tests/scenario_check.py` passed S01–S12, reset and invalid ID handling.

No new Gemini calls, cluster operations, browser checks or paired trials. No new roadmap checkboxes marked.

2026-12-13 · Local demo available. See [current setup and limits](LOCAL_DEMO.md). The entries below include historical features removed from the current branch. See [sample audit](baseline/README.md), [API checks](API_CONTRACTS.md) and [live Gemini results](LIVE_CHECK.md). Carry the Jaeger outage miss into phases 4, 6 and 9.

At /#walkthrough, six stages use the INC-2026-041 fixture. The five-second reading interval is independent of the original timings. No live AI, review submission or cluster change occurs. Production build and lint passed. Tested play, pause, resume, restart, stage selection, stopping at review and the sample case link. See [metric chart](brand/walkthrough.jpg) and [mobile rankings](brand/walkthrough-phone.jpg).

The [desktop network](brand/network.jpg) and [mobile network](brand/network-phone.jpg) display four spans from seeded TRACE-2. The schematic replay slows short calls for readability. Durations are sample values. Hover or focus to inspect, select to pin, or stop playback to retain the active service. Checked production build, lint, mouse, keyboard, stop, full playback and narrow layouts. No live cluster or model requests.

The landing page at / uses a labeled case from sample data. The inbox moved to /incidents. Original case URLs and /evaluation remain valid. /?new=1 redirects to /incidents?new=1. Direct sample-case links are limited to mock builds.

Production sample build and lint passed. Checked headline and viewport widths at 320, 390, 768, 820, 992 and 1440 px. Verified navigation to the inbox, new alert, sample case, benchmark and home. See [desktop](brand/landing.jpg) and [phone](brand/landing-phone.jpg).

Windows backend suite initially passed 98 of 101 tests. Explicit SQLite connection closure fixed two locked-file failures. An empty simulator URL in the cluster-mode test prevents dotenv reloading the local simulator setting. All 101 passed on rerun.

The [CODE RED FAQ](https://www.codered26.xyz/) permits development of the selected track from Round 1 onward and excludes pre-existing projects. Retain team history to establish project origin.

## Windows setup

From the repository root in Windows PowerShell with Node 24.14.0, npm 11.9.0 and Python 3.14.2, use a fresh sibling environment. Leave the tracked macOS backend/.venv intact.

~~~powershell
python -m venv ../.exhibit-win
../.exhibit-win/Scripts/python.exe -m pip install -r backend/requirements.txt
../.exhibit-win/Scripts/python.exe -m pip check
npm.cmd --prefix frontend ci --ignore-scripts --no-audit --no-fund
npm.cmd --prefix frontend run lint
~~~

ESLint peer warnings appeared during install. Lint passed. Docker, kind and kubectl were absent from the host PATH and are unnecessary for sample mode and the Python simulator.

Local overrides are ignored by Git and must be recreated separately after a fresh clone. In frontend/.env.local set NEXT_PUBLIC_MOCK=1 for samples or 0 for API mode and NEXT_PUBLIC_API_URL=http://127.0.0.1:8000. Restart Next after switching.

In root .env set EXHIBIT_SIMULATOR_URL, PROMETHEUS_URL, JAEGER_URL and LOKI_URL to http://127.0.0.1:9900. Set KUBECONFIG to the absolute simulator/kubeconfig.yaml path and EXHIBIT_DB_PATH to a separate backend/demo.db. Configure two distinct local EXHIBIT_REVIEWERS tokens privately. Keep GEMINI_API_KEY in the ignored local file for live testing. Shell variables can override dotenv, so check /api/config before exercising simulator controls.

## Local checkpoints

| Tag | Contents |
|---|---|
| exhibit-v0.0.0-baseline | Original main at 816733a |
| exhibit-v0.0.1-planning | Phase 0.1 tracking documents |
| exhibit-v0.0.2-environment | Windows setup instructions and verification notes |
| exhibit-v0.0.3-ui-baseline | Sample screenshots and redesign checks |
| exhibit-v0.0.4-backend | SQLite cleanup, test isolation, simulator check and API guide |
| exhibit-v0.0.5-gemini | Verified default model and recorded full and degraded investigations |
| exhibit-v0.1.1-brand | Exhibit symbol, wordmark, browser icons, Geist typography and responsive header |
| exhibit-v0.1.2-visual-system | Shared theme, responsive spacing, status colors and desktop previews |
| exhibit-v0.1.3-controls | Shared controls, evidence drawer and keyboard-friendly postmortem |
| exhibit-v0.1.4-motion | Page and overlay entrances, confidence bars and reduced-motion rules |
| exhibit-v0.2.1-landing | Landing hero, shared branding and workspace routes |
| exhibit-v0.2.2-network | Interactive sample spans and trace replay |
| exhibit-v0.2.3-walkthrough | Six-stage investigation walkthrough and review handoff |
| exhibit-v0.2.4-review | Local payment evidence review and simulated rollback approval |
| exhibit-v0.2.5-benchmark | Recorded S01 comparison with downloadable notes |
| exhibit-v0.2.6-landing | Responsive landing page and keyboard navigation |
| exhibit-v0.3.1-workspace | Collapsible sidebar, mobile dialog and shared breadcrumb |
| exhibit-v0.3.2-access | Environment and reviewer access panel with session rechecks |
| exhibit-v0.3.3-dashboard | Priority queues, inbox freshness and alert service counts |
| exhibit-v0.3.4-history | Filtered inbox and retained investigation events |
| exhibit-v0.3.5-alerts | Validated manual alerts and opt-in investigation |
| exhibit-v0.3.6-shortcuts | Workspace keyboard navigation and shortcut guide |
| exhibit-v0.4.1-activity | Streamed tool results, retry delays and stable evidence labels |
| exhibit-v0.4.2-topology | Explore callers, dependencies and trace evidence |
| exhibit-v0.4.3-findings | Ranked causes, claim context and citation provenance |

Develop on codex/exhibit-development. Before each step verify the previous tag and working tree. Stage only intended files, review diffs, run relevant checks, update this log, commit and create a unique local tag. Never move an existing tag. Review the full diff and verify recovery before any authorized push. Do not publish automatically.

## Recover without overwriting current work

From the repository root, choose an unused folder and branch name. For example:

~~~powershell
git worktree add -b recovery/baseline ../Exhibit-recovery exhibit-v0.0.0-baseline
git -C ../Exhibit-recovery status -sb
~~~

Use the desired tag in place of the baseline. Keep the original checkout until recovery is verified. For shared history, use a reviewed revert commit. Tags protect committed files only. Local databases, credentials and untracked data need separate backups before migrations. Local tags do not protect against disk loss.

Verification on Windows passed for pip check and imports of google.genai, simulator.app and app.main with a separate check database. The API configuration returned simulated mode with reviewers configured. No live model requests were made.

Phase 2.4 uses INC-2026-040 fixtures in browser memory only. Lint and production build passed. Browser checks covered accept, correct, reject, block, simulated dry run, approve and reset, with width checks at 320 and 1280 px.

Phase 2.5 displays a fixed snapshot of LIVE_CHECK.md. Keep Benchmark.js and public/gemini-s01.md in sync when refreshing measurements. Lint, production build and browser checks of four metrics and evidence passed. No horizontal overflow at 320, 390 or 1280 px.

Phase 2.6 passed frontend lint and production build. Browser checks covered navigation height and page width at 320, 390, 768, 815, 1024 and 1440 px, review focus on Enter and the return link.

Phase 3.1 passed lint and production build. Sample browser checks covered desktop collapse, mobile menu Escape and focus return, evaluation navigation and the incident breadcrumb.

Phase 3.2 passed build and lint. Sample browser checks covered desktop and mobile entry and dismissal. Stubbed config and identity checks covered verified, rejected, unavailable, offline and unconfigured states. Live sign-in remains untested. Quick simulation is available only in sample or simulator mode.

Phase 3.3 passed production build, lint and node --test frontend/src/lib/queues.test.mjs. Sample browser checks covered desktop and phone, queue counts and service breakdown. Services count outstanding incident work, not live uptime. Critical cases can overlap the other queues.

Phase 3.4 passed build, lint and four queue tests. Sample browser checks covered combined search, severity, alert service, inclusive UTC dates, invalid ranges, history, case return, clear and phone width. Filters survive workspace navigation until reload. History counts retained timeline, review and action records separately, so a decision can appear in multiple records. Reruns can replace older findings.

Phase 3.5 passed build, lint and seven alert and queue tests. Sample browser checks covered invalid services, generated and custom names, create-only and mobile opt-in investigation startup. No live submission or remediation was tested.

Phase 3.6 passed build, lint and nine frontend tests. Sample browser checks covered all eight shortcuts, typing, Escape, disabled shortcuts, dialog isolation and the mobile header. Open the keyboard icon or press ? for the guide. Single-key shortcuts can be disabled in this browser.

Phase 4.1 passed 101 backend tests, 11 frontend tests, lint and production build. Browser simulation verified streaming, completion and stable citation labels. Watching time begins at subscription. Final run time comes from case metrics. Retry events use the same live and replay serializer. No new live Gemini request was made.

Phase 4.2 passed 103 backend tests, 14 frontend tests, lint and production build. Sample browser checks covered 041 navigation and evidence, plus 038 missing telemetry on mobile. Each Jaeger result retains up to 40 directed links from either the 24-hour dependency query or explicit cross-service CHILD_OF references. Old logs without structured links remain readable. A call does not prove failure propagation. No live cluster was tested.

Phase 4.3 passed 16 frontend tests, lint and production build. Sample 041 browser checks covered cause switching, clearing uncited findings, rank 1 review targeting and mobile trace timing. A citation shows the referenced exhibit. Semantic support still requires review.

## Phase 4.4 · exhibit-v0.4.4-uncertainty

Ranked causes show case gaps, unavailable tools and the 65% telemetry cap beside the selected score. Only the leading cause shows the recorded adversarial note. Alternatives have no separate check in the API. Review decisions remain independent. Removed stale mock imports from activity and topology to restore production builds.

2026-12-13 · 19 frontend tests and 103 backend tests passed. Production build and lint passed. Local API health returned ok and /incidents returned HTTP 200. Empty local inbox, so populated browser review and fresh Gemini verification remain outstanding.

## Phase 4.5 · exhibit-v0.4.5-timeline

The incident timeline combines retained system entries with current Gemini events, reviews and action logs. Filters isolate cited events or decisions. Opening an exhibit keeps the event text and UTC timestamp in the viewer. Only system and Gemini origins are explicit in the timeline API. More specific labels and duplicate matching use current server message formats. Old Gemini events cannot be reconstructed after a rerun.

2026-12-13 · 22 frontend tests passed, including UTC ordering, missing times, action and review duplicates, and rerun history. Lint and production build passed. Local inbox HTTP 200 with zero incidents. Populated browser interaction remains unverified.

## Phase 4.6 · exhibit-v0.4.6-recovery

Reconnects use case reads and stream replay. A 45-second status check handles silent streams. Automatic recovery waits 1, 2 and 4 seconds before pausing for manual status checks. Only explicit starts and one-time new alert autorun issue start requests. Failed cases retain access to saved exhibits until a new run. Changing case unmounts the watcher and invalidates pending reads.

2026-12-13 · 27 frontend tests passed, including five recovery tests using controlled streams and timers. Strict lint and production build passed. Local inbox HTTP 200 with zero cases. Live stream interruption and backend restart remain unverified. A server stuck in investigating requires backend recovery.

## Phase 5 · exhibit-v0.5.0-evidence

The viewer links records to tool steps and query windows. Inspect samples by index with the metric slider. Log search works on saved grouped patterns only. Span bars use recorded offsets. Missing records and mismatched IDs show a retry option.

Copilot uses the existing summary-based API. The UI requires citations linked to successful tool steps. It flags weak term overlap and measurements missing from summaries. These checks can miss reversed meaning or flag valid conversions. Review the cited data manually. No backend changes.

2026-12-13 · All 32 frontend tests, strict lint and production build passed. React static rendering with synthetic records checked metric, log, trace, event and change views. Local inbox HTTP 200 with zero incidents. Live Gemini answers, semantic quality and populated browser interaction remain unverified.

## Phase 5.1 · exhibit-v0.5.1-viewer

2026-12-13 · Chrome against the local production build at widths 320, 390, 768 and 1440 px. Browser responses were synthetic and isolated from the database. Checked keyboard metric selection, search, trace offset, event retry after 404, change comparison, mobile Escape, withheld answer and Copilot citation selection. Switching within a citation group now retains context and leaving it clears context. No uncaught page errors or horizontal overflow detected in the tested views. 33 frontend tests, strict lint and production build passed.

Repeat with Chrome installed, a production preview at 127.0.0.1:3000 and playwright-core available to Node. Run node frontend/tests/evidence-browser.cjs from the repository root. QA_SHOTS optionally points to an existing screenshot folder. This check does not contact Gemini or validate real telemetry. Phase 5 remains open.

## Phase 5.2a · exhibit-v0.5.2-telemetry

2026-12-13 · Local API online, zero incidents. Configured sources pointed to the offline simulator. No real cluster verification. An isolated simulator on a temporary port produced synthetic S01 metrics and traces, S04 events and S10 changes and logs. These records span separate scenarios and must never be used as one diagnosis. The final run produced 25 samples, 12 spans, 8 events, 1 diff and 2 log groups. The saved redacted message and pod counts matched 22 input rows. Counts vary by run. No notification, Gemini call or database write.

Run python frontend/tests/telemetry_check.py <output.json> from the repo with backend dependencies. Set QA_ADAPTERS to the absolute output path and run the Phase 5.1 browser test. Chrome passed at 320, 390, 768 and 1440 px using the adapter query window and summaries in a browser-only test case. Case claims and Copilot responses are still fixtures. The log viewer now explains grouping and possible truncation and trace rows show self time where available.

## Phase 5.2b · exhibit-v0.5.2b-outages

The configured simulator was offline. No local kubectl, kind, Docker command or default kubeconfig was available. Real cluster checks remain open. An isolated simulator reported unavailable for all five adapters during a simultaneous Prometheus, Jaeger, Loki and Kubernetes outage. No exhibits were returned. All simulated sources were restored. Log pattern counts vary with the query window, so the browser assertion now reads the saved count.

## Phase 5.3 · exhibit-v0.5.3-copilot

Local case INC-20261213-BDFEBB at c6c72d3, 13 December 2026. The running API used real gemini-3.5-flash-lite with synthetic S01 telemetry. The injection response identified the case. The top diagnosis matched productcatalogservice latency at 85% model confidence. 12.2 seconds, 9 tools, 4 requests, 9,399 tokens, estimated $0.005532 excluding follow-ups. Simulator fault cleared. No remediation.

Three live follow-ups were manually compared with evidence. The peak answer matched MET-1 (826.01 ms, baseline 12.38 ms). The unsupported disk question returned no evidence and no citations. The frontend withholds uncited answers. The challenge about email correctly identified ListProducts and GetProduct above 840 ms (843.8 and 842.5 ms self time). TRACE-1 and TRACE-2 describe the same trace. CHG-1 shows LOG_LEVEL changed to debug. Calling this definitively unrelated overstates causality. All five citation occurrences resolved. One case cannot establish general accuracy.

## exhibit-v0.5.4-rehearsal

Real API case INC-20261213-BDFEBB, simulated telemetry, no browser interception. All seven records opened at 1440 and 390 px and the findings survived reload. Run node frontend/tests/live-case.cjs INCIDENT_ID with playwright-core and the local servers. Alert and investigation ran through the API. The UI portion began at saved findings. No review or mutation performed.

## exhibit-v0.6.0-isolation

44 investigation tests passed, including tool limits, malformed output repair, fallback, source confidence caps, interrupted runs and partial evidence. frontend/tests/case_isolation.py ran 12 distinct case starts with four threads and checked unique exhibit IDs, services, audit records and sequential duplicate rejection across SQLite reopen. This does not establish atomic simultaneous starts for one case. The service reads and writes separately. Token accounting checks the budget before adding each result and can exceed it by the last result. Backend owner follow-up remains open.

## exhibit-v0.7.0-scenarios

frontend/tests/scenario_check.py passed S01–S12 against the simulator in process. Each injected service matched its definition and active flags cleared. Labels, annotations and firing timestamps excluded the scenario ID and answer fields. Simulator fingerprints still contain scenario IDs and must stay out of prompts. Clearing ends faults, retaining history. This test does not demonstrate independent recovery, cluster cleanup or blind model accuracy. No removed simulator UI restored.

## exhibit-v0.8.0-audit

55 case tests passed. A failed repeat dry run disables approval across four Chrome fixture widths. Real API audit read and JSON downloads passed at 390 and 1440 px on INC-20261213-BDFEBB. Audit export includes event metadata without raw payloads. The report identifies telemetry provenance and warns that execution alone leaves recovery unknown. No action was authorized or performed on the saved case. Independent recovery timing remains open.

## exhibit-v0.9.0-comparison

The evaluation view checks aggregate trial counts before displaying comparisons, labels the difference in telemetry access, uses a 100% chart scale and reports baseline citation metrics as unmeasured. Counts cannot verify exact pairing. Browser fixtures at 390 and 1440 px passed incomplete and paired states and misses filtering. Live repeated paid trials and equal-input comparison remain open. No invented benchmark data are served.

## exhibit-v0.10.0-resilience

22 targeted backend tests passed across review permissions, redaction, quota and failures. Chrome recovery-browser.cjs intercepted a dropped stream, replay, failed run, partial evidence click and reload. Four case reads, two stream connections and zero investigation starts. Local test coverage cannot establish production account separation.

## exhibit-v0.11.0-review

frontend/tests/review_check.py served isolated FastAPI and S10 simulator instances. Three seeded diagnoses passed reason validation, rejection, correction, blocking, acceptance, dry run, cancel and explicit approval in Chrome. The test proxy supplied a disposable reviewer token. Reopened SQLite verified tester identity, decisions, action status and audit. The immediate simulated checkout error share was 96.1% after rollback. Three readings below 5% two seconds apart took 33.2 seconds from fault end. This is simulator-model recovery, not a cluster measurement. No changes to the saved Gemini case.

## exhibit-v0.9.1-offline

Phase 9 follow-up per budget decision. Run python -m eval.offline_compare CASE.json faults/scenarios/s01-catalog-delay.yaml with the saved S01 case export. First metric anomaly ranks the first three distinct anomalous metric service and fault pairs in collection order. Missing or unsupported metrics lead to abstention scored as a miss. This benefits from Exhibit tool selection and does not test collection quality. INC-20261213-BDFEBB had nine recorded tool rows. Both systems ranked productcatalogservice latency first. One tie, no evidence of superiority. Input SHA256 edbf6598374051289a869664ee8efbe7a6428679f21a1e187c6bacd1239dbecb. No additional model calls or paid trials.

## exhibit-v0.12.0-demo

Fresh tracked-file export on D drive with no local secrets or database. Clean npm ci with --ignore-scripts and production build passed with peer dependency warnings and parent QA lockfile root warning. A new Python virtual environment installed backend/requirements.txt and passed 103 tests. Working frontend passed 33 tests and strict lint. Nine axe-core WCAG 2.0/2.1 A and AA scans on inbox, case and evaluation at 390, 768 and 1440 px detected no violations or overflow after correcting citation names and command wrapping. Automated scans do not cover every interaction. Browser regressions passed for review eligibility, saved evidence, export, comparison and reconnection. See LOCAL_DEMO.md for setup. No paid benchmarks or real cluster changes.

### 2026-12-14 · Local cluster and separate offline rehearsal

kind v1.37.0 node Ready. Pinned catalogue served HTTP 200 and the API remained at zero restarts after seven minutes. All six monitoring containers Ready. Three scrape targets up. Exhibit returned six nonempty health metrics, Loki HTTP 200 logs, Jaeger probe → customworks spans, events and rollout query results. Verified reader list pods allowed, patch deployments and get secrets denied. 108 backend tests passed with model keys disabled. See integration/customworks/README.md.

Chrome verified two dummy cases, Asha Demo sign-in and checkout navigation. S01 used 10 tools. A separate S10 rehearsal used seven tools and generated a pending simulated rollback. Zero model requests. See LOCAL_DEMO.md. No live model scores.

## exhibit-v0.6.1-atomic-start

Eight competing connections previously all started one incident. The new test requires one admitted start, seven conflicts and one start audit row. The test and 55 case tests passed. The write lock ends before Gemini runs.

## exhibit-v0.6.2-evidence-budget

Two evidence budget regressions and all 44 investigation tests passed. Previously a 32-token estimated limit admitted a 688-token result. Now oversized data stays in the stored case but outside diagnosis input and its citation allowlist. Duplicate calls return a small control message and collection rounds are bounded. No paid calls.

## exhibit-v0.7.1-blind

107 backend tests passed, including 12 opening prompt checks, atomic starts and evidence limits. Three offline evaluation tests passed. The restarted API retained INC-20261213-BDFEBB and the desktop and mobile browser checks opened all seven exhibits, audit and exports. No new Gemini calls or paid trials. See LOCAL_DEMO.md for the blind CLI.
