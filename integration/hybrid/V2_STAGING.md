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
The CLI invokes the backend investigation worker after the real settle interval.
It stops when evidence is insufficient. Expect one supported finding, a plan,
waiting after one healthy read, verified after two, zero orders and cleanup.
The incident's failed synthetic read remains historical. This does not prove
customer transaction recovery, UI wiring or production readiness.

## Shared local backend and website

Use an isolated V2 database for each rehearsal. A stale open incident can group
multiple runs. Keep the original website, orders and production data separate.
Start the existing backend from the repository root with backend and repository
root on PYTHONPATH so that the integration module can load. Configure these
settings privately, never in version control.

- Enable EXHIBIT_V2=1, disable EXHIBIT_AUTOPILOT and keep the V2 background workers enabled.
- Add customworks/probe@staging with a new random source token to EXHIBIT_V2_SOURCES.
  Give two reviewers access to workspace customworks through EXHIBIT_V2_MEMBERS
  and the normal reviewer authentication settings.
- Include workflows/customworks.yaml from this directory in EXHIBIT_V2_WORKFLOWS.
  Use its absolute parent directory for a dedicated lab.
- Set EXHIBIT_V2_POLICY to the absolute path of customworks-policy.yaml here,
  or include this exact entry in the backend policy list. Use a separate
  EXHIBIT_V2_EXECUTOR_TOKEN of at least 32 random characters.
- Set EXHIBIT_V2_INVESTIGATOR=integration.hybrid.cw_evidence:investigate for
  the lab. That wrapper delegates other cases to the existing rule adapter.
  The ordinary rule adapter alone does not bind these two port observations.
- Configure APPROVAL_SIGNING_KEY_FILE on the backend only. Export its Ed25519
  public key as PEM SubjectPublicKeyInfo for the connector. Keep the private key
  and reviewer credentials out of the connector process.
- In a separate terminal supply CUSTOMWORKS_V2_TOKEN (source) and
  EXHIBIT_V2_EXECUTOR_TOKEN (executor). Neither is a dashboard API key.
  Run on the same machine as the backend with port 8770 free. Use a private
  journal path outside the repository. Replace the paths below.

```powershell
python -B -m integration.hybrid.cw_connect --repo /mnt/d/CoderedFinal/CustomWorks --public-key ../.work/approval-public.pem --journal ../.work/cw-journal.sqlite --backend-port 8000 --minutes 10
```

After explicit confirmation the worker starts the isolated project and stages
the failing configuration. Every ten seconds it checks the real local catalogue
and publishes observations and rolling synthetic metrics. Only the first
refusal emits the synthetic-catalogue event. An inconclusive read stops the
session. The dashboard should never assign revenue loss to this probe.

Review the incident through /api/v2/incidents. The three linked records are
the listener serving the product, Docker's health target and a refused request.
Check all three evidence IDs. Propose service customworks-api, base_revision
786936802a0679edf91e07fd4284ded8ed9892d5, change
`{"type":"set_config","key":"PORT","from_value":"4001","to_value":"4000"}`.
Use the existing plan API for preview, separate reviewer approval and execution.
Only a valid signed plan can apply the correction. The preview checks the
healthy startup control, current failed base and GitHub CI. It does not launch
an additional copy. The connector cannot approve a plan.

Leave the worker running through two fresh successful reads and backend
verification. The session expires after the configured minutes and destroys
the disposable stack. A lost response requires lookup by plan ID. Never resend
an uncertain action. The journal preserves unknown outcomes. A verified plan
does not settle an earlier transaction or close the incident by itself.

## Checks without Docker or GitHub

```powershell
python -B -m pytest integration/hybrid -q
```

The suite uses a test worker for side effects and actual V2 ingestion,
investigation, signing, review and HTTP plan exchange. It tests authorization,
scope, CI rejection, conflicting evidence replays, duplicate operations,
lost responses, restart handling and two-read verification.
