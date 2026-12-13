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
- [ ] 5.2b · Verify real cluster records and missing-source behavior when telemetry is available.
- [x] 5.3 · Check real Gemini answers against cited records, including unsupported and contradictory questions. Record misses.
- [ ] 5.4 · Rehearse the full live investigation and evidence workflow at demo resolution and on mobile.
- [ ] 6 · Validate Gemini tools, structured output, model fallback, context, confidence and adversarial checks. Fix concurrent case selection, persistence and stream recovery.
- [ ] 7 · Fault Lab with 12 scenarios, cleanup and blind reveal. Add unseen, misleading, healthy, conflicting and incomplete cases.
- [ ] 8 · Review decisions, correction, dry run, approve or block, recovery metrics, audit endpoint and case export.
- [ ] 9 · Repeat matched trials, compare raw-log and equal-input Gemini, consider rule baseline. Include misses, replay, cost, human effort and scale.
- [ ] 10 · Exercise outages, timeouts, retries, interrupted streams, isolation, redaction and permission boundaries.
- [ ] 11 · Run component, API and end-to-end tests covering success, correction, rejection, blocked changes, recovery and failure.
- [ ] 12 · Polish accessibility, layouts and performance. Verify clean setup, README, reproducibility, original contributions, licences and limitations.

## Proposed targets

On repeated standard cases aim for top-1 ≥90%, top-3 ≥95%, citation coverage ≥95%, reviewed semantic support ≥90%, median diagnosis ≤10 s, mean tokens ≤10,000 and estimated mean cost ≤$0.01. Require zero unauthorized changes and invalid displayed references, and all defined failure checks passing. These are team goals, not organiser thresholds or measured results.
