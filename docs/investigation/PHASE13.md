# Member 3 · Frozen evidence handoff

Use Python 3.12. From backend after setup, run

    $py = ".\.venv\Scripts\python.exe"
    $batch = (Resolve-Path (Read-Host "Path to the completed Phase 7B batch")).Path
    & $py -m pytest -q intelligence/tests/test_phase13.py
    & $py -m evaluation.phase13 "$batch"

The audit validates the original seven EXHIBIT findings, rechecks evidence references, writes four schemas and a private audit.json in a new phase13-* directory. The final expired or zero-budget job checks progress and unavailable handling. It makes no new predictions. Keep the original files and all runs private.

## Integration interface

Use backend as the import root. Install intelligence/requirements.txt in the host virtual environment. Provide GOOGLE_API_KEY and GEMINI_MODEL through the host secret configuration. The adapter does not load .env itself. Keep the app root writable for runs/quota.sqlite3. Set local caps from verified provider allowance with intelligence.quota.configure(rpm, daily) once during setup. This sets aside a quarter of the daily request allowance and only counts this local ledger. The provider dashboard remains authoritative.

    from intelligence.handoff import investigate

    async def handle(job, evidence, send_progress, alerts, limits_ms):
        finding = await investigate(job, evidence, send_progress,
                                    alerts=alerts, limits=limits_ms)
        return finding.model_dump(mode="json")

Use this explicit import. The older top-level import remains for Solo compatibility. The runtime includes intelligence/schemas/ for the proposed contract. The team must confirm compatibility with its canonical API. No separate server is needed.

Pass one immutable case snapshot with an exact evidence ID set, one incident and version, and a five-minute UTC window. Use millisecond ISO UTC timestamps with Z. Alert inputs are scoped service names. Limits map service names to positive latency thresholds in milliseconds. Use at most three calls, a deadline no more than 45 seconds away and an async callback that accepts one dictionary and returns promptly. The model can only receive normalized observations. The host must validate source provenance, authorize access and redact evidence before calling. Do not pass operator labels, credentials or execution access. The caller owns cancellation, job uniqueness, persistence and event delivery. No DB transaction should span the await.

Progress events contain step, status, observed_at and evidence_ids. The host binds these to the job and version. Validation errors must stop processing. Treat callback exceptions as integration failures. Do not replay a job automatically. Discard late results for a superseded evidence version.

- provisional means a supported lead awaits human review.
- inconclusive means the provider responded successfully without a supported lead.
- unavailable includes invalid output, missing configuration, exhausted quota, timeout or provider failure. Inspect model_status.

None authorizes action or case closure. This adapter is scoped to frozen evidence. Live collection, server-side delivery, independent holdout testing and verification of business recovery are separate acceptance checks.
