# EXHIBIT · Phase 7C | HolmesGPT frozen evidence comparison

From PowerShell at backend in the repository, keep the original batch and original .env. Never share .env. No teammates or live cluster are required.

## 1. Verify offline

```powershell
$py = ".\.venv\Scripts\python.exe"
$batch = (Resolve-Path (Read-Host "Path to the completed Phase 7B batch")).Path
& $py -m pytest -q intelligence/tests
& $py -m evaluation.phase7c audit "$batch"
```

Expect seven verified pairs and initially zero HolmesGPT attempts. Audit verifies the existing engine revision, snapshots, packets, prediction seals and label file against the local plan. Compare the plan separately with your saved digest if you need independent integrity assurance.

## 2. Build once

Start Docker Desktop in Linux container mode. The first build downloads Python and HolmesGPT dependencies and may take several minutes and multiple GB. Use only the worker directory as build context.

```powershell
docker version
docker build -t exibit-holmes:0.50.0 .\evaluation\holmes_worker
& $py -m evaluation.phase7c probe
```

Wait for the ready message with zero tools. Probe has no network or credentials. Keep that image throughout this batch. The SDK version is pinned but indirect dependencies can change across builds.

## 3. Run when ready to use Gemini quota

Check available quota in Google AI Studio. Local tracking alone may have no caps. Each run reserves one local request per attempted packet. The container receives the Google API key via stdin and sends the normalized evidence to Gemini through HolmesGPT and LiteLLM. Only run trusted images on approved lab data. No recovery actions, host mounts, case labels or investigation tools. Network is enabled during inference.

```powershell
& $py -m evaluation.phase7c run "$batch"
& $py -m evaluation.phase7c audit "$batch"
```

If the first attempt reports ok, continue with the remaining six or run one at a time to manage quota.

```powershell
& $py -m evaluation.phase7c run "$batch" --count 6
```

A non-ok result pauses the loop and counts as a miss. Audit before continuing. Resume with run using the same batch. Saved attempts are skipped. No automatic reruns. An interrupted process can leave a .lock file to prevent accidental duplicate requests. Inspect the situation before proceeding. Do not run two copies. Errors are intentionally coarse to avoid saving provider secrets.

## 4. Score only after 7 of 7

```powershell
& $py -m evaluation.phase7c score "$batch"
```

The console prints case outcomes and the path to external-*.json. Responses are under holmes7c. Keep the original 7B report and its ambiguous-case failures intact. Only a valid unknown response with no candidates counts as abstention. Fault checks require a correct first candidate with supporting citations.

This is a later SDK replay on previously seen development cases. It measures tool-free reasoning under the HolmesGPT prompt with a single model turn and JSON validation. It cannot establish full HolmesGPT cluster performance. Container time includes startup and has a 90-second limit. Do not compare that time directly with 7B engine time. The local request ledger is an estimate, not provider billing.
