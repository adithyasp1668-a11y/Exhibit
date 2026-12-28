# CustomWorks monitoring and staging delivery

For the incident, signed approval and deployment flow, use the [V2 staging runbook](V2_STAGING.md).
The standalone monitor below is separate and does not open workflow incidents.

Member 4 owns these tools. Use them from the Exhibit root. No change to the customer repository, backend, UI, CI workflows or running Boutique deployment is needed for the local tests. The two stages require distinct privileges.

## Continuous catalogue checks

The WSL producer exports a pinned source archive into a fresh temporary directory, installs the lockfile without npm scripts and starts the existing read-only Compose catalogue with synthetic PostgreSQL data. Only the catalogue GET is measured. The database rejects order inserts. The producer emits one JSON object per check and keeps a rolling 60-second window. The last check indicates immediate status. p95 is nearest-rank synthetic read latency. Error percentage covers failed requests and incorrect catalogue contents. An unavailable Docker probe yields null metrics. Real customer request rate remains null.

**Local rehearsal.** Obtain approval before starting any lab. This PowerShell command uses the team's Python environment and one disposable V2 database. Check that the producer reports zero orders and cleanup, that the verifier received the requested sample count and that both passed.

```powershell
wsl.exe -d Ubuntu-24.04 --exec bash -lc 'python3 -B -m integration.hybrid.watch probe --repo ../CustomWorks --count 13' |
  ../.work/team312/Scripts/python.exe -B -m integration.hybrid.watch verify --count 13
```

Omit both count options for continuous operation until stopped. Use --interval 5 to 30 seconds on the producer. The first sample includes application startup overhead. Stop gracefully with Ctrl+C. If interrupted, inspect the exact temporary project ID printed by the producer before authorizing cleanup. The containers are intentionally short-lived for the rehearsal.

**Authorized dashboard connection.** Replace verify with publish only after M2 registers a dedicated source per environment and provides an HTTPS Exhibit origin. Configure EXHIBIT_URL and CUSTOMWORKS_V2_TOKEN privately on the receiving process. Use separate credentials from Boutique because a snapshot replaces the previous one for that source. Run the producer and sink under a supervisor for ongoing use. Check the service customworks-catalog-probe under the correct workspace. The service identifies a synthetic check and does not report actual user throughput.

The sink sends only sampled_at and the fixed service's numeric fields and availability to POST /api/v2/service-snapshots. For each completed probe it then sends a request to POST /api/v2/observations with the pinned app SHA, evidence ID, timestamp, health and trace ID carried by the synthetic request. Use a server-registered source credential. An unavailable monitor sends only a snapshot. These writes are separate, so an observation failure can leave a stored snapshot. Observations alone do not create workflow incidents. Failures stop the sink. Investigate credential rejection, clock skew and relay outages before restarting. No automatic replay or raw HTTP body forwarding.

## Local Git rehearsal

Run in Ubuntu WSL with a trusted local clone containing the repaired application commit 72d248b434734420a1c0be85112a625a8c1aab4a. Fetch the exhibit-ci-fixes branch first. The original monitoring harness retains its own earlier fixture pin. This requires fresh operator approval. It uses a temporary Git index and Compose project. It does not push or merge.

```bash
python3 -B -m integration.hybrid.staging ../CustomWorks
```

The test checks a healthy read, changes only the temporary listener to 4001, confirms 4001 works and 4000 fails, then creates a one-file Git correction. The runner reads the fixed manifest from the new commit, replaces only the test API, checks its running revision label and validates the expected product on 4000. It verifies zero orders and removes the temporary resources. The configuration commit and application commit have different meanings. The running application always comes from the pinned customer archive.

## GitHub handoff

The remote integration targets only arnavpaniya/CustomWorks and the dedicated exhibit-ci-fixes branch. Keep main separate. Staging pushes may trigger provider previews. Confirm the allowed target and provide a scoped, short-lived GitHub credential locally via EXHIBIT_GITHUB_TOKEN. Read access needs repository contents, actions and pull requests. Opening PRs also needs contents and pull request write access. No automatic merge, workflow modification or production credentials.

The sole supported staging configuration is exhibit-staging/catalogue.json, in the exact format below with a final newline. The example is healthy and intentionally produces no fix.

```json
{
  "app_revision": "72d248b434734420a1c0be85112a625a8c1aab4a",
  "port": 4000
}
```

Only a verified staging mismatch of 4001 against the 4000 catalogue contract is eligible. Do not introduce a defect to the shared repository to exercise this path. Confirm the affected request and correct target independently. Set REVIEWED_PR_NUMBER to the approved PR number before deploying. Run the following commands individually from WSL only after the prerequisites are met.

```bash
python3 -B -m integration.hybrid.github_fix preview
python3 -B -m integration.hybrid.github_fix open --repo ../CustomWorks
python3 -B -m integration.hybrid.github_fix status --pr "$REVIEWED_PR_NUMBER"
python3 -B -m integration.hybrid.github_fix deploy --pr "$REVIEWED_PR_NUMBER" --repo ../CustomWorks
```

1. Preview reads staging by immutable revision and prints the single allowed difference. Missing files, unexpected content and healthy settings stop the proposal.
2. Open requires local test permission and plan-specific authorization. It checks the pinned application in Docker, rechecks the base and creates a deterministic fix branch and PR to staging. No retries after uncertain writes. Inspect GitHub for the exact branch and PR before doing anything else.
3. Deploy requires the open PR, one changed file, matching repository, current base, expected manifest and a successful security.yml PR run linked to the same head and base. A human must approve the full head SHA. The tool checks it again after preparing Compose and deploys only the approved configuration into disposable staging. Approval expires after 180 seconds. A changed head requires another review.
4. With separate permission, append --rehearse-base to the deploy command to verify a healthy read, reproduce the base port mismatch inside the temporary project and recheck CI before applying the correction. The staging deployment verifies the running label and catalogue content then removes itself. The PR remains under owner control. There is no live-service deployment, unattended merge, persistent reviewer ledger or automatic GitHub webhook listener. The read-only status command returns exit code 1 while blocked and 0 when eligible for review. It never grants approval.

## Live GitHub rehearsal, 28 December 2026 UTC

[PR #45](https://github.com/arnavpaniya/CustomWorks/pull/45) changed only the isolated manifest from 4001 to 4000 against exhibit-staging. The pinned local catalogue preflight passed with zero orders. [Security checks](https://github.com/arnavpaniya/CustomWorks/actions/runs/52352331666) reported failures on client and admin lint and all three production dependency audits. The gate blocked deployment of head 170783bd82192c13ae6f2561535bf3fd68a4b272. No merge or production change occurred. The earlier local Git exercise was separate. Recheck the live PR status before any later decision. Never bypass failed checks.

### Verified follow-up on the isolated repair branch

[CustomWorks PR #46](https://github.com/arnavpaniya/CustomWorks/pull/46) targets exhibit-ci-fixes. [All eight CI jobs](https://github.com/arnavpaniya/CustomWorks/actions/runs/52357501893) passed. The approved disposable rehearsal used the repaired app 72d248b and configuration 7869368. The baseline read returned HTTP 200. At port 4001 the API served the test product while the required port 4000 failed. After a second CI check, configuration bcc3747 restored HTTP 200 on 4000. The temporary database had zero orders, the project was removed and main stayed at 99544ee. No PR was merged. The deployment command is a local operator action and does not deploy a live website.

## Regression check

```powershell
../.work/team312/Scripts/python.exe -B -m pytest backend/tests/test_v2.py integration/hybrid -q
```

The CLI commands are operator tools. Never attach Docker, GitHub or host credentials to an AI model. Keep public GitHub writes separate from the V2 source credential.
