# Phase 7B · Fresh paired trials

Run from backend. It keeps fresh batches outside runs so the historical report remains unchanged.

    & $py -m pytest -q intelligence/tests
    & $py -m evaluation.phase7b prepare --approve-local
    $batch = (Get-ChildItem .\benchmarks -Directory -Filter 'batch-*' | Sort-Object CreationTime -Descending | Select-Object -First 1).FullName
    & $py -m evaluation.phase7b status "$batch"

Prepare authorizes seven disposable loopback checkouts. No money, cluster changes or Gemini calls. Confirm seven valid cases and keep the printed plan digest separately. Invalid runs remain recorded. Use the exact printed batch path when returning to an older batch. Avoid running multiple instances on one batch. Keep the same model and code throughout.

## Decide when to spend quota
Check model-specific project limits and usage in Google AI Studio before starting. The local ledger cannot see other devices or guarantee capacity. Keep 25 percent for your demo. Each pair needs up to two requests. A complete batch needs up to 14 total. The default command below processes only the next unfinished pair. Run it again when enough requests are available. Completed pairs are never overwritten. If the local guard pauses before a pair, wait for headroom. A provider error within a pair counts as a miss. A partial or altered pair blocks scoring. Preserve incomplete batches and report interruptions.

    & $py -m evaluation.phase7b run "$batch"
    & $py -m evaluation.phase7b status "$batch"

When all seven pairs are saved, run the following offline command. It prints the path to index.html, beside metrics.json and attempts.csv.

    & $py -m evaluation.phase7b score "$batch"

Both arms use identical normalized observations and the same Gemini model and prompt, with one generation per arm. EXHIBIT adds deterministic checks. Different model samples can still affect results. The operator chooses experimental conditions and freezes local labels before predictions. The predictor receives only input.json. Labels and captures are on the same computer, so this is logical separation for local development. Use M4's independent operator environment and M2's externally retained digests for official blind scoring. Do not mix these repeated scenario types with independent production estimates.

## Optional HolmesGPT run
For the Docker runner see PHASE7C.md. The following manual alternative uses a separate result importer. Give a separate operator only the seven opaque files in packets, never the batch directory. Disable additional tools or record any access differences. Use consistent model, time limit and budget where possible. For each file ask HolmesGPT to rank up to three service/fault candidates using only the provided evidence. Require exact UUID citations. Use unavailable, latency, bad_endpoint or operation_rejected. Return JSON with unknown (boolean), candidates (array of service, fault_type and citations objects) and checks (empty array). Use unknown true when evidence is insufficient. Preserve failures and original output. Record the SHA256 digest of each packet from Get-FileHash in lowercase. Freeze answers before reading results.

Create an external JSON file containing nonempty strings version, model, access, budget and differences plus responses keyed by each packet filename without .json. Each response needs packet_digest, status (ok, error, timeout or invalid_output), optional elapsed_ms and, for ok, answer holding the structured response. Include all seven IDs. Score separately after both primary arms finish.

    & $py -m evaluation.holmes_review "$batch" .\answers.json

Do not claim HolmesGPT results without an actual independent run. The importer checks packet digests and response coverage. It cannot verify the external operator's model or tool settings.
