# CustomWorks V2 staging runbook

This connector supports one disposable Docker Compose project and one change.
It runs the pinned CustomWorks app 72d248b on a private network against synthetic
PostgreSQL data. The deployment SHA in V2 identifies the **configuration**,
not a different app build. The read-only GitHub checks require the exact open
[PR 46](https://github.com/arnavpaniya/CustomWorks/pull/46), base 7869368,
head bcc3747, the single approved manifest diff and successful Security CI.
Closing the PR or changing either revision blocks this scenario. No push, merge,
production credentials, real orders or model calls are needed.

## Standalone integration rehearsal

Use the repo root, Python 3.12 with backend requirements, Git, Docker Desktop
and Ubuntu-24.04 WSL integration. The local CustomWorks clone must contain
72d248b434734420a1c0be85112a625a8c1aab4a. Obtain approval before starting a fresh
fault. From PowerShell with the team's environment activated, run

```powershell
python -B -m integration.hybrid.cw_lab --repo /mnt/d/CoderedFinal/CustomWorks
```

This runs actual V2 routes in a FastAPI test client with an isolated DB,
temporary signing key, two disposable reviewer identities and an HTTP executor
on a random loopback port. One human controls both identities in this rehearsal.
The prompts stage one fault, confirm the evidence and authorize one repair.
The CLI invokes the backend investigation worker after the real settle interval,
with the plugin and the two sources that the shared backend uses too.
It stops when evidence is insufficient. Expect one supported finding, a plan,
waiting after one healthy read, verified after two, a closed incident, zero
orders and cleanup. This does not prove
customer transaction recovery, UI wiring or production readiness.

## Rehearsal with the backend and the website

Every start here needs fresh permission, because it causes one fault in a disposable Docker project. Keep the original
website, orders and production data separate. Backend, website and connector run on the same computer.

1. **Prepare.** Install as described in [Start Exhibit](../../docs/STARTUP.md). Docker Desktop runs, and ports 3000, 8000
   and 8770 are free. The CustomWorks clone contains 72d248b434734420a1c0be85112a625a8c1aab4a.

2. **New settings.** Each rehearsal gets its own folder with a database, codes and keys. An older open incident would
   otherwise take in the new failures.

   ```powershell
   .venv\Scripts\python.exe run.py init ..\exhibit-rehearsal
   ```

3. **Start the backend and the website.** Wait until the website's address is printed. `no executor yet` is normal here.

   ```powershell
   .venv\Scripts\python.exe run.py --build --env ..\exhibit-rehearsal\backend.env
   ```

4. **Start the connector** in a second terminal. It first checks both of its codes against the backend, and asks before
   it starts Docker and again before it causes the fault.

   ```powershell
   .venv\Scripts\python.exe -B -m integration.hybrid.cw_connect --env ..\exhibit-rehearsal\connector.env --public-key ..\exhibit-rehearsal\approval-public.pem --journal ..\exhibit-rehearsal\journal.sqlite --repo /mnt/d/CoderedFinal/CustomWorks --minutes 20
   ```

5. **Investigate.** Sign in as `proposer` at http://localhost:3000 with the code from `backend.env`. The second refused read
   opens one incident for `customworks-api`, without any order. About 15 seconds later it shows the finding `4001 differs
   from intended port 4000`, with three pieces of evidence: the refused read and the running port from `probe`, and the
   health target from `target`. Confirm the diagnosis.

6. **Propose.** Service `customworks-api`, base revision `786936802a0679edf91e07fd4284ded8ed9892d5`, setting `PORT` from
   `4001` to `4000`, and the three pieces of evidence. The preview checks the healthy start, the failing base and the CI of
   PR 46. It does not start another copy.

7. **Approve and send.** Sign in as `reviewer` in a private window. The proposer cannot approve. Approving sends nothing.
   Then execute the plan once.

8. **Prove and close.** Leave the connector running. Two healthy reads after the change make the plan `verified`. Then
   close the incident.

9. **Clean up.** The connector removes its Docker project when its time is over. Stop the website and backend with Ctrl+C.
   Keep the folder for its audit trail, or delete it with its codes.

A lost answer leaves the plan `unknown`. Look it up, never send it again. An inconclusive read ends the session.

**What the evidence proves.** The worker reads the product from the port that the container listens on, and reads the port
that Docker's health check aims at. It gives no reading when either is not as expected. `cw_connect` sends the first under
the source `probe` (`LISTENER_PORT`, and `PORT` for the plan) and the second under `target` (`EXPECTED_PORT`). The two
codes keep the values apart, so neither can stand in for the other. Both are still held by one connector on one computer.
They are two measurements, not two independent observers.

A verified plan does not settle an order. This rehearsal has none, so its business impact stays unknown.

## Check a physical recurrence

For this two-run test follow [Member 3's verification guide](../../backend/v2_investigation/VERIFICATION.md)
**before starting the backend**. Enable verified memory and configure the approved model in the private
environment. Use the shared backend for both runs. The standalone lab discards its database.

1. Complete the first recovery above. Record its incident ID and the resolution ID returned by
   `GET /api/v2/resolutions`. Let the connector clean up. Keep the backend and its database.
2. Wait 31 minutes after the last observation. With permission, repeat step 4 against the same
   workspace, configuration and connector identities. The connector still stages a real temporary fault.
   A two-minute monitoring interval (`--minutes 2`) is usually enough for the second investigation.
3. Open the new incident. Leave it unreviewed and do not create a plan. Copy its ID after investigation.
   Run the following from the repository root in the backend Python environment, substituting the three IDs.

```powershell
python -B -m integration.hybrid.check_recurrence --first FIRST_UUID --resolution RESOLUTION_UUID --repeat SECOND_UUID
```

Enter the disposable reviewer code at the hidden prompt. The checker makes three GET requests to the local
backend on port 8000. For an alternate rehearsal port, append `--backend-port 18200` or `--backend-port 18300`.
It never stages a fault, contacts Gemini or executes a plan. It checks the saved API records, including the
investigator's request count. It cannot verify provider billing.

Exit 0 means all checks passed. Exit 1 lists which claims failed. For example, one attempted Gemini
request that timed out can still lead to a verified repair and successful memory reuse. It fails the
accepted-answer check. Missing usage never counts as zero. Exit 2 means the records could not be
checked. Keep the audit history intact and let the second connector clean up.

## Checks without Docker or GitHub

```powershell
python -B -m pytest integration/hybrid -q
```

The suite uses a test worker for side effects and actual V2 ingestion,
investigation, signing, review and HTTP plan exchange. It tests authorization,
scope, CI rejection, conflicting evidence replays, duplicate operations,
lost responses, restart handling and two-read verification.
