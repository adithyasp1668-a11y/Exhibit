# Member 3 • Verified recurrence

The existing investigator still accepts one Job and returns the same Report.
Member 2's app.v2.memory.Memory.hooks supplies the callbacks described in docs/contracts/final-integration.md.
Set EXHIBIT_V2_MEMORY=v2_investigation.memory to enable them. See VERIFICATION.md.

## Member 2 integration

The backend calls v2_investigation.integration.investigate(job, memory_lookup=lookup,
policy_allows=allows, audit=observe). Prefer bounded synchronous callbacks backed by
prefetched trusted data. Do not perform blocking network requests in these callbacks.

* lookup(signature) returns a sequence of memory.Resolution objects from the authorized
  workspace and environment. Use the stored original signature, never copy it from the
  incoming request. Return all exact candidates so ambiguity is visible.
  Only construct a positive record from independently verified successful recovery,
  including applicable business checks, an approved PORT transition (setting, old integer,
  new integer), UTC verification time and a safe incident ID. Bind it to the original
  failed revision. Never accept verification fields from a customer payload or model.
* allows(signature, transition) must explicitly return True for the current scope,
  permitted service, revision, action and current preconditions. It confers no approval.
* observe(review) receives the signature, fresh supporting IDs, result reason, optional
  prior reference and review.prevention. Store the candidate separately from verification.
  A first observation must never count as a resolution. Only promote prevention advice
  after verification. Member 4 owns enforcement. Ineligible evidence bypasses these hooks.
  Hook failure falls back to fresh investigation. A skipped call has zero provider attempts.
  For other cases correlate the provider ledger with actual dispatch telemetry. A null
  report model alone cannot distinguish a failed request from a skipped request.

## Scope and safeguards

Version 1 targets CustomWorks connection refusal with an independently bound listener
and intended port. Require EXHIBIT_V2_PORT_BINDING in the existing format
workspace/environment/service/dependency/probe/LISTENER_PORT/target/EXPECTED_PORT
using actual connector identities. The running PORT must agree with LISTENER_PORT.
The signature includes the binding, revision, workflow and step, request kind, normalized
failure and both ports. Use stable workflow and step identifiers. Raw text, trace IDs,
timestamps and customer data are excluded. Current evidence expires after five minutes
or earlier if marked stale. A conservative 30-day history limit and exact revision
match favor fresh investigation over uncertain reuse. No cross-release reuse.
V1 history similarity remains advisory. Other fault types retain existing investigation.

## Provider audit

The active V2 explanation selector uses Gemini through google-genai. OpenAI exists in
V1 only. The V2 selector checks model, workspace/environment scope, key, remaining
deadline, incident claim and quota before generation. One SDK attempt, 12-second HTTP
timeout and an outer limit of min(15 seconds, remaining deadline minus one second)
apply. Only an allowed explanation, diagnostic check, cause and exact citation aliases
are accepted. Transport connect and read timeouts now have distinct safe labels.
An outer timeout or HTTP 408/504 can still report timeout. Existing historical data
does not establish which layer timed out. Reproduce with authorized synthetic evidence
and record elapsed time and safe status only. Never log keys or SDK response bodies.

Run from backend with python -m pytest -q v2_investigation/tests/test_integration.py.
The tests use synthetic records and substitute provider calls. They cannot certify
live provider access, durable persistence or physical recovery.
