# Requirements and verification

[Official PS 02](https://www.codered26.xyz/tracks/track-1/problems/ps-2) · Record the run, commit and evidence link when verifying. Checks include team-selected extensions. Suggested coverage is illustrative.

| Area | Phases | Acceptance evidence | Status |
|---|---|---|---|
| Bounded investigation | 0,4 | Define the on-call user and bottleneck. Reproduce an alert on a team-owned microservices app and document the original contribution. | Pending |
| Gemini in product | 4,6 | Capture genuine model calls and tool results. Document models per feature, current quotas, context size and retries. | Pending |
| Evidence | 5 | Trace claims to exact lines, spans, windows, events or changes. Sample semantic support separately from ID validity. | Partial · evidence.test.mjs checks citation membership, unrelated terms, measurement gaps and a negation miss. Phase 5.1 browser tests cover fixture interactions at four widths. Phase 5.2a checked synthetic adapter outputs and grouped Loki counts. Phase 5.4 opened all 7 saved exhibits for INC-20261213-BDFEBB on desktop and mobile. Real cluster review pending. |
| Uncertainty | 4,5 | Show alternatives, contradictions, unavailable sources and unknowns. Separate hypotheses from reviewer confirmation. | Partial · Phase 4.4 findings tests cover recorded warnings, missing checks, unavailable tools and review states. Populated UI verification pending. |
| User control | 3,8 | Submit, follow, inspect, accept, correct and reject. Verify persisted reasons and actor identity. | Pending |
| Change control | 7,8,10 | Require explicit authorization for changes, test dry run, block and approval paths and verify recovery independently. | Pending |
| Reproducible faults | 7,9 | Publish injection and cleanup steps, known causes and coverage. Verify blind mode cannot expose answers to Gemini. | Pending |
| Comparable baseline | 9 | Name the raw-log baseline and limitation. Add matched telemetry, faults, budget and model comparison. Publish scripts and every result. | Pending |
| Accuracy and effort | 9 | Score service plus cause, top-1 and top-3, time to correct diagnosis, failures, tokens, context, retries and dated estimated costs. | Pending |
| Resilience | 6,10 | Exercise missing data, 429s, transient outages and invalid responses. Check bounded retries, backoff and clear failure UI. | Partial · Phase 4.6 recovery.test.mjs covers client stream outages, retry bounds, partial results and navigation. Live verification pending. |
| Privacy and permissions | 10 | Verify read-only defaults, least privilege, redaction and credential isolation. Use permitted data with documented provenance. | Pending |
| Operational value | 9 | Measure manual versus assisted effort, collect feedback or disclose assumptions, estimate integration and scaling costs and plan larger test. | Pending |
| Reviewable deliverables | 11,12 | Verify clean setup, README, app, scenarios, baseline, results, limitations, licensing and known misses. Label simulation and recordings. | Pending |
| Working flow | 11 | Verify actual Gemini, cited evidence, human approval and degraded operation end to end. Presentation planning deferred. | Pending |

The [saved run](../eval/results/20261212-164455/summary.json) covers 12 simulated scenarios across four categories once each. The raw-log comparator lacks equivalent telemetry. Citation coverage does not establish semantic correctness.
