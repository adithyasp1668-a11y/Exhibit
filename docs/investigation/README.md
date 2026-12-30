# Exhibit investigation package

A payment can succeed while shipment and checkout fail. This module asks which service failed, which observations support that diagnosis and what an operator must verify before considering a recovery. The AI has no execution authority.

The code is in `backend/intelligence/`, its benchmarks are in `backend/evaluation/` and the V2 rules are in `backend/v2_investigation/`. It needs Python 3.12. Run commands from `backend/`. The backend uses it for order investigations; other incidents use the main orchestrator.

## Offline verification on Windows

```powershell
cd backend
py -3.12 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r intelligence/requirements.txt
& $py -m pytest -q intelligence/tests
& $py -m evaluation.phase14
& $py -m evaluation.phase12 status
```

On Linux or macOS use `python3.12 -m venv .venv` and `.venv/bin/python` in place of `& $py`. Tests use isolated fixtures and temporary loopback HTTP services. Phase 14 compares the four published JSON schemas with the runtime models. Phase 12 status displays configuration availability only.

## Investigation flow

```mermaid
flowchart TD
    A[Scoped evidence snapshot] --> B[Validate incident, version, units and time]
    B --> C[Gemini via Google ADK]
    C --> D[Up to three hypotheses or unknown]
    D --> E[Fault DNA evidence matrix]
    E --> F[Provisional, inconclusive or unavailable]
    F --> G[Human review]
    A --> H[Local journal and NetworkX path review]
    H --> I[Transaction reconciliation checklist]
    F --> I
    I --> G
```

- `intelligence/handoff.py` accepts a frozen five-minute input, evidence and an async progress callback. It checks citation scope and returns the team-facing Finding. See [the Python interface](PHASE13.md).
- `engine.py` constructs a restricted observation payload. Gemini proposes service/fault pairs and evidence IDs. The model never receives a recovery executor. Invalid responses remain errors.
- `dna.py` classifies each observation as supporting, contradicting, neutral or unknown. A pair is separated only when a single observation supports one and contradicts the other. With at most three candidates, subset enumeration finds a minimum set covering the distinguishable pairs. The engine abstains when unresolved alternatives remain. Dropping critical records or sources tests sensitivity.
- `reliability.py` adds an optional pre-screen for frozen snapshots. Historical benchmark scores stay unchanged. `trace_paths.py` follows same-trace parent links. Failed callers and latency context are reported separately.
- `recovery_review.py` joins local findings and journal evidence. Receipt followed by explicit pre-dispatch rejection can prompt a shipment review. An absent receipt requires verification. A confirmed slow order needs investigation without repeat fulfillment. Check the current order revision, dispatch state and idempotency before any preview. Require separate approvals for restoration and retry. Never repeat a charge.
- `sources.py` contains the scoped source adapters. `telemetry12.py` separately checks source coverage. Keep credentials and evidence private. See [telemetry prerequisites](PHASE12.md).

## Integration decision for the team

At the reviewed main revision `c29f0e4`, the host defines `Cause` and `Claim` in `backend/app/schemas.py`. Member 3 returns a separate Finding. Preserve evidence UUIDs through an explicit mapping to saved exhibit IDs. Do not invent a numeric confidence or turn a provisional finding into approval. Agree how the host will display uncertainty before wiring this into the live UI. The backend owns job deduplication, access control, stale result rejection, event delivery and authorization. Validate SDK dependencies in a separate environment before combining them.

## Evaluation and demonstration

Read [measured results and limitations](BENCHMARK.md) and [the demo script and judge questions](DEMO.md). For repeat experiments see [paired Gemini trials](PHASE7B.md), [HolmesGPT](PHASE7C.md) and [independent scoring](../../backend/evaluation/README.md). Use a private environment with GOOGLE_API_KEY and GEMINI_MODEL for provider calls. Only share aggregate results. Keep all environment files, reports, raw observations, tokens and ledgers out of Git.
