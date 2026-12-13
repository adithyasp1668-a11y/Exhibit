# Exhibit development plan

Work one numbered step at a time. Update DEVELOPMENT_STATUS and REQUIREMENTS_MATRIX with evidence before marking a step verified. Apply privacy, human approval and failure handling throughout. Keep presentation planning separate.

## 0 · Audit

- [x] 0.1 Preserve original checkout, isolate development, create tracking documents.
- [x] 0.2 Verify Windows tools and install isolated dependencies. Check event rules on prior work before product changes.
- [x] 0.3 Run frontend checks and capture existing screens in sample mode.
- [x] 0.4 Run backend tests, simulator and API checks. Record contracts, bugs and credential availability without printing secrets.
- [x] 0.5 Verify a real Gemini investigation against simulated telemetry. See [results and degraded-mode miss](LIVE_CHECK.md).

## Product milestones

- [x] 1.1 · Brand identity, wordmark, favicon and typefaces.
- [x] 1.2 · Shared colors, spacing, layout and typography scale.
- [x] 1.3 · Responsive components and accessible states.
- [x] 1.4 · Motion and reduced-motion rules.
- [x] 2.1 · Landing page navigation, hero, sample case and direct workspace access.
- [x] 2.2 · Interactive service network.
- [x] 2.3 · Animated sample investigation.
- [x] 2.4 · Evidence inspection and human approval sections.
- [x] 2.5 · Interactive benchmarks with sources and limitations.
- [x] 2.6 · Responsive refinement and final polish.
- [x] 3.1 · Workspace layout, sidebar and navigation.
- [x] 3.2 · Environment status and reviewer identity.
- [x] 3.3 · Incident dashboard and health metrics.
- [x] 3.4 · Search, filters and investigation history.
- [x] 3.5 · New alert creation and validation.
- [x] 3.6 · Keyboard shortcuts and interaction polish.
- [x] 4.1 · Stream tool activity, attempts, retries and timing.
- [x] 4.2 · Dynamic service dependency topology.
- [x] 4.3 · Ranked root causes and supporting evidence.
- [x] 4.4 · Confidence, uncertainty and alternative explanations.
- [x] 4.5 · Interactive incident timeline.
- [x] 4.6 · Retry handling and investigation recovery.
- [x] 5 · Implement evidence inspection and Copilot citation checks in the frontend.
- [x] 5.1 · Browser-check populated evidence interactions with isolated fixture responses on desktop, tablet and mobile.
- [x] 5.2a · Check adapter payloads, log grouping and viewer provenance with isolated synthetic telemetry.
- [x] 5.2b · Verify unavailable telemetry using the isolated simulator. Real cluster validation remains separate.
- [x] 5.3 · Compare real Gemini answers with saved records and record misses.
- [x] 5.4 · Run S01 via API and inspect its saved evidence in desktop and mobile Chrome.
- [x] 6 · Local regression coverage for same-case starts, SQLite persistence, bounded tool summaries, fallback, output repair and stream recovery.
- [x] 7.1 · Offline blind reveal and five challenge variants. All 12 standard simulator injection, cleanup and opening prompt checks passed.

- [x] 6.1 · Local verification of atomic starts, persistence, bounded collection, output validation, fallback, evidence checks and inconclusive outcomes. See [checks](DEVELOPMENT_STATUS.md#current-local-verification-through-phase-7).
- [ ] 6.2 · Measure live Gemini correctness and calibrated confidence on repeated trials. Validate total model token use and manually review semantic support.
- [x] 7.2 · Local Fault Lab, twelve standard exercises, five variants, blind start, gated reveal and simulator reset. See [scope](REQUIREMENTS_MATRIX.md#current-local-verification-through-phase-7).
- [x] 8.1 · Show review, correction, dry run, approval, blocking, audit and export. Check simulated recovery independently in the test harness.
- [x] 8.2 · Persist simulated post-action latency or error readings with traffic checks and a reviewer audit. Alert clearance remains separate.
- [x] 9.1 · Verify evaluation display and score saved S01 with the offline rule.
- [ ] 9.2 · Repeated Gemini comparisons deferred by the no-paid-trials decision. No aggregate accuracy claim.
- [x] 10 · Exercise outages, retry bounds, dropped streams, case isolation, redaction and reviewer controls locally.
- [x] 11 · Test actual Gemini and saved evidence on S01, then test isolated browser review and recovery on seeded S10.
- [x] 12 · Verify production build, accessibility, clean setup, reproducibility and current limitations.
- [ ] Deployment follow-up · Validate real cluster telemetry, least privilege and recovery on a team-owned target.

## Proposed targets

On repeated standard cases aim for top-1 ≥90%, top-3 ≥95%, citation coverage ≥95%, reviewed semantic support ≥90%, median diagnosis ≤10 s, mean tokens ≤10,000 and estimated mean cost ≤$0.01. Require zero unauthorized changes and invalid displayed references, and all defined failure checks passing. These are team goals, not organiser thresholds or measured results.
