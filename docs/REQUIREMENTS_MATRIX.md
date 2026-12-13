# Requirements and verification

## Local handoff · 14 December 2026

Start with the [two-laptop guide](LOCAL_DEMO.md) and [roadmap](MASTER_ROADMAP.md). The earlier entries below describe specific revisions. The homepage offers a sample walkthrough. The incident inbox includes Fault Lab and service health. The backend serializes investigation starts, bounds model evidence, supports blind exercises, flags duplicate traces and provides reviewer-requested simulator recovery observations. The evaluation screen separates historical replay from current paired results. Repeated model benchmarks, timed user comparisons and deployment validation remain open.

## Current local verification through phase 7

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

## Phase 0–7 recheck

2026-12-13 · main 9cd8796 · [Per-phase evidence and commands](DEVELOPMENT_STATUS.md#2026-12-13-recheck-through-phase-7). Original scope remains incomplete. Phase 2 was removed, 3.3 measures incident workload, and phases 5–7 retain open checks. Phase 4 is implemented locally. The table below this recheck retains historical verification notes.

| Team target | Evidence and verdict |
|---|---|
| Top-1 ≥90%, top-3 ≥95% | Unmeasured across repeated standard cases. [S01](LIVE_CHECK.md) had a correct first choice with full data and a miss without Jaeger. |
| Citation coverage ≥95%, human-reviewed semantic support ≥90% | Neither aggregate is established. Seven opened exhibits on one case do not measure the share of supported claims. The negation example in [evidence tests](../frontend/src/lib/evidence.test.mjs) needs review. |
| Median ≤10 s, mean ≤10,000 tokens, mean estimated cost ≤$0.01 | [Phase 5.3](DEVELOPMENT_STATUS.md#phase-53--exhibit-v053-copilot) recorded 12.2 s, 9,399 tokens and $0.005532 for one simulated S01 with real Gemini. No qualifying aggregate. |
| Zero unauthorized changes, zero invalid displayed references, all failure checks pass | Local suites passed. Cluster permissions, complete display coverage and the full failure matrix remain unverified. |

## Requirement history

[Official PS 02](https://www.codered26.xyz/tracks/track-1/problems/ps-2) · Record the run, commit and evidence link when verifying. Checks include team-selected extensions. Suggested coverage is illustrative.

| Area | Phases | Acceptance evidence | Status |
|---|---|---|---|
| Bounded investigation | 0,4 | Define the on-call user and bottleneck. Reproduce an alert on a team-owned microservices app and document the original contribution. | Pending |
| Gemini in product | 4,6 | Capture genuine model calls and tool results. Document models per feature, current quotas, context size and retries. | Partial · Phase 5.3 measured gemini-3.5-flash-lite, four investigation requests, peak context 2,386 tokens and zero retries. |
| Evidence | 5 | Trace claims to exact lines, spans, windows, events or changes. Sample semantic support separately from ID validity. | Partial · evidence.test.mjs checks citation membership, unrelated terms, measurement gaps and a negation miss. Phase 5.1 browser tests cover fixture interactions at four widths. Phase 5.2a checked synthetic adapter outputs and grouped Loki counts. Phase 5.4 opened all 7 saved exhibits for INC-20261213-BDFEBB on desktop and mobile. Real cluster review pending. |
| Uncertainty | 4,5 | Show alternatives, contradictions, unavailable sources and unknowns. Separate hypotheses from reviewer confirmation. | Partial · Phase 4.4 findings tests cover recorded warnings, missing checks, unavailable tools and review states. Populated UI verification pending. |
| User control | 3,8 | Submit, follow, inspect, accept, correct and reject. Verify persisted reasons and actor identity. | Phase 11 · isolated Chrome and API review flow, reopened test DB and audit verified. |
| Change control | 7,8,10 | Require explicit authorization for changes, test dry run, block and approval paths and verify recovery independently. | Isolated simulated S10 · three consecutive model readings below 5% after 33.2 s. External monitoring remains unverified. |
| Reproducible faults | 7,9 | Publish injection and cleanup steps, known causes and coverage. Verify blind mode cannot expose answers to Gemini. | Partial · scenario_check.py checked 12 simulated injections and clear flags plus visible alert fields. |
| Comparable baseline | 9 | Name the raw-log baseline and limitation. Add matched telemetry, faults, budget and model comparison. Publish scripts and every result. | Partial · offline_compare.py on one saved S01 yielded a tie with the metric rule. Paid benchmarks excluded by request. |
| Accuracy and effort | 9 | Score service plus cause, top-1 and top-3, time to correct diagnosis, failures, tokens, context, retries and dated estimated costs. | Pending |
| Resilience | 6,10 | Exercise missing data, 429s, transient outages and invalid responses. Check bounded retries, backoff and clear failure UI. | Partial · Phase 4.6 recovery.test.mjs covers client stream outages, retry bounds, partial results and navigation. Mobile recovery-browser.cjs exercised a dropped stream with intercepted HTTP. |
| Privacy and permissions | 10 | Verify read-only defaults, least privilege, redaction and credential isolation. Use permitted data with documented provenance. | Partial · 22 targeted tests at 88422fa. Cluster account separation unverified. |
| Operational value | 9 | Measure manual versus assisted effort, collect feedback or disclose assumptions, estimate integration and scaling costs and plan larger test. | Pending |
| Reviewable deliverables | 11,12 | Verify clean setup, README, app, scenarios, baseline, results, limitations, licensing and known misses. Label simulation and recordings. | Local clean tracked-file copy built and 103 backend tests passed. See LOCAL_DEMO.md. Benchmark and real cluster limits remain. |
| Working flow | 11 | Verify actual Gemini, cited evidence, human approval and degraded operation end to end. Presentation planning deferred. | Partial · live Gemini S01 case, isolated S10 approval and simulated outage tests were separate runs. |

The historical sample benchmark was removed. No current paired benchmark results are bundled. The raw-log comparator lacks equivalent telemetry. Citation coverage does not establish semantic correctness.

### CustomWorks prerequisites · 2026-12-14

| Check | Evidence | Remaining scope |
| --- | --- | --- |
| Isolated application | [Compose smoke check](../integration/customworks/README.md) passed against a38bf7a with HTTP 200 and all five product fields verified. | Real backend with synthetic catalogue only. Exhibit ingestion and diagnosis pending. |
| Scheduled work | Fixed the missing orders fixture. Direct reconciliation succeeded with zero orders, then catalogue returned HTTP 200. | Automatic scheduling over an extended run remains unverified. |
| Gemini availability | SDK model metadata lists generateContent on gemini-3.5-flash-lite. | $0 metadata-only limit. Quota, latency, cost and accuracy untested. |
| Review | eval/test_claim_review.py passed including empty, incomplete and missing evidence checks. | Owner review pending real claims. No independent score. |
| Local cluster ingestion | Six Prometheus readings, Loki route logs, Jaeger parent and child, Kubernetes events and changes via Exhibit. Three targets up. Reader denied deployment edits and secret reads. | Read-only catalogue test. No live inference or automated incident delivery. |
| Offline demo | Chrome verified both sample cases and reviewer sign-in. S01 diagnosed and S10 tested separately with pending approval and zero model requests. | Dummy data, rule-based results and illustrative scores only. |

### Phase 6 local follow-up

The earlier concurrency and budget findings were reproduced, then addressed locally. Eight simultaneous starts on a single case now yield one start and seven conflicts. The evidence budget counts the pretty-printed diagnosis evidence array at an estimated four characters per token, rounded up. It excludes model notes, system instructions, transport overhead, control responses and Copilot. It is not a provider token guarantee.

### Phase 7 local follow-up

The offline exercise adds five variant cases and delayed answer reveal. The backend prompt test inspects all 12 standard opening messages for scenario IDs, a private fingerprint marker and an answer-key marker. It does not establish absence of indirect clues, later model leakage or held-out model accuracy. The removed Fault Lab UI remains absent.
