# M3 investigation plugin for M2 review

Base 7384762d111a6a8b2837b893784730deeaaa86ed. No backend edits or new HTTP fields. The original app.v2.investigator:member3 runs local rules and omits configuration, event context and provider metadata. Its Probe types have no port checks. The earlier M3 model call only checks readiness. This plugin reuses that backend function for deterministic causes, then adds context and an optional Gemini selection. It does not call the earlier provider path.

## Opt-in wiring

M2 must review and configure the host. Include both backend and member3 on PYTHONPATH. In the existing isolated backend environment select EXHIBIT_V2_INVESTIGATOR=v2_investigation.integration:investigate. Keep EXHIBIT_V2=1 isolated. Reset the investigator to app.v2.investigator:member3 to revert. No credentials are needed for local rules.

Only after explicit external processing authorization, the host may set EXHIBIT_V2_GEMINI_SCOPE to the exact workspace/environment string, EXHIBIT_V2_GEMINI_MODEL to an approved Gemini ID and GOOGLE_API_KEY via its secret store. Never derive settings from a request. Do not enable in an environment with uncontrolled access or a read-only quota store. The plugin uses google-genai, one attempt, no tools. It sends only check categories, per-request aliases and safe choices. Gemini selects a mechanism and follow-up from validated options. No generated free text reaches the report. The model field is set only on a validated answer. Gaps carry fallback status and event context. Local SQLite suppresses repeated calls per workspace, environment and incident, including failed attempts. M2 must retain the single-job claim across hosts.

## M4 evidence binding

Use fresh authenticated observations with a 40-character running Git SHA and a failed call probe naming dependency and trace. A catalogue metric alone cannot establish a cause. The optional host-only EXHIBIT_V2_PORT_BINDING is eight slash-separated components in this order:

    workspace/environment/caller/dependency/runtime_source/current_key/intended_source/intended_key

M2 and M4 must agree that each named key exclusively represents that dependency on the caller. Both sources must be distinct authenticated sources supplying deployment readings for the same caller and SHA. Keys must be uppercase and end in PORT. No default port. Disagreement within a source suppresses the comparison. A difference is a configuration observation, not proof of causation. No plan or action is submitted. Event counts cover only supplied incident events and cannot prove payments, unique affected orders, monetary loss or recovery.

## Verification

From member3 with backend and member3 dependencies installed, run python -m pytest -q intelligence/tests v2_investigation/tests. From backend run python -m pytest -q tests/test_v2_incidents.py. Tests use isolated observations and provider doubles. No live Gemini or customer deployment claim.
