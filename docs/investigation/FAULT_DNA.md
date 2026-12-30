# Member 3 investigation review

Run these commands inside backend with the project Python environment. Use a completed Phase 7B batch with all seven Phase 7C responses. Keep the original LF line endings because the batch records exact source digests.

```powershell
& $py -m evaluation.phase14
& $py -m pytest -q intelligence/tests
& $py -m evaluation.phase13 "$batch"
& $py -m evaluation.history "$batch"
& $py -m evaluation.compare "$batch"
```

The three report commands create new files inside the batch. They require no Gemini key or Docker. Keep reports local. If the revision or packet verification fails, preserve the files and use the checkout that recorded the batch. Never edit the saved hashes to make a comparison pass.

## Reading a finding

The existing intelligence.handoff.investigate callback returns the same schemas. Read lead_id by ID, never by index. The first hypothesis can be unconfirmed. Review order favors uncontested direct support, then unverified candidates, then contradicted ones. Within groups, fewer contradicting sources and more supporting sources rank higher. Equal weights preserve proposal order. Multiple rows from one source count once per side. Rationale shows up to three predicates per side. See matrix for every observation and missing_checks for gaps. A missing latency_threshold requires operator configuration. No new model calls, automated recovery or follow-up queries are triggered by ranking.

## Looking for earlier incidents

evaluation.history compares each capture with earlier observations. Append additional saved batch directories to search a larger archive. For programmatic use, call intelligence.history.signature(job, rows, limits, parents) and matches(current, archive). Pass Phase 9 journal parent links for observed dependencies. Omit parents for telemetry without that information. Persist signatures under the host's incident access policy if integrating later. The current CLI reads local files only.

Scores average Jaccard overlap on observed caller-to-callee edges (20%), service/error queries (30%) and uncontested direct service/fault patterns (50%). Dimensions absent from both are excluded. Reused traces, the same incident, overlapping observation times and dependency-only matches are excluded. Weak matches can share just a downstream error. Review shared features and pattern differences. No match is a valid result. History never supplies a missing diagnosis.

## Three-way report

baseline means single-prompt Gemini, exibit means Gemini with Fault DNA and holmes means tool-free HolmesGPT. Top-1 counts correct service and fault on the five fault cases. Checks also require supporting citations on faults and abstention on controls. Incorrect diagnoses count wrong leads, including leads on controls. Errors and fault abstentions are separate. Unsupported leads may also be wrong. Median wall time includes failed attempts and container startup for Holmes. The common packet and model constrain comparison, but the prompts, execution order and timing overhead differ.

Historical comparisons describe saved decisions. Phase 13 replays the updated handoff separately. A single batch cannot demonstrate production accuracy. Reported token sums use complete input/output pairs only. Gemini and Holmes SDKs may count reasoning differently. Missing usage stays unknown. One recorded model turn is not proof of a single billable network request. For new batches rebuild the worker before the first Holmes attempt. Do not switch images midway.

```powershell
docker build -t exibit-holmes:0.50.0 .\evaluation\holmes_worker
& $py -m evaluation.phase7c probe
```

See PHASE7B.md and PHASE7C.md for collecting new runs. These use provider quota. The offline commands above do not.
