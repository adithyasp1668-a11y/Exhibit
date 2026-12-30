# Client sandbox handoff

## Dashboard adapter

This is an alternative to running cw_connect. Do not run both on the same
ports. From the repository root, use the backend Python environment and
prepare a fresh folder with `python run.py init ../sandbox-run`. In the
private backend.env set the following for this demo only:

    EXHIBIT_V2_SANDBOX=integration/client_sandbox/sandbox.yaml
    EXHIBIT_V2_WORKFLOWS=integration/client_sandbox/workflows
    EXHIBIT_ROLES=proposer:viewer,proposer:reviewer,proposer:operator,proposer:lab_operator,reviewer:reviewer,reviewer:operator

Set EXHIBIT_V2_SANDBOX_TOKEN to the same new random 32+ character secret
in the backend and adapter environments. Do not reuse any other token.
Keep the generated customworks/staging sources. Start the V2 website and
API using `python run.py --build --env ../sandbox-run/backend.env`.
In a separate shell, start the loopback adapter with a trusted local clone:

    python -m integration.client_sandbox.server --folder ../sandbox-run --repo /mnt/d/CoderedFinal/CustomWorks

Allow Docker to prepare the disposable catalogue. Visit /sandbox as
proposer. Select a scenario, enter a reason and duration, check the
authorization box, and start it once. Wait for cleanup before the next.
Use the three synthetic transactions first. The duplicate is prevented,
so no second successful payment event or incident should be fabricated.
For an optional local reconciliation, select the additional receipt check
before authorizing the experiment. The default remains observation only.
This option is restricted to the three checkout scenarios in customworks/staging.
The adapter sends the original events to the V2 intake, waits for acknowledgement,
checks cancellation and expiry, then uses only the current in-memory ledger.
It completes a missing confirmation after a verified capture or checks that
duplicate submission created only one order. It cannot retry a payment.
Read the before and after counts in experiment history after cleanup.
The V2 workflow retains the original failure for review. The experiment
does not settle a customer transaction or grant permission for a later action.

Use the port experiment last. Watch http://127.0.0.1:8781 and allow enough
time for two polls, then stop the experiment or let it expire.
Stopping destroys the lab copy. It does not prove recovery. Restart the
adapter to provision another copy. Stop with Ctrl+C when finished.

The adapter binds IPv4 loopback port 8780. For signed recovery append
`--enable-recovery` to the adapter command above. This starts the existing
executor on 127.0.0.1:8770 against the same disposable catalogue. Leave
cw_connect stopped. The executor is off by default.

1. Use a 300-second catalogue experiment. After two failed reads open
   /v2-incidents. Review the listener evidence and confirm only if the
   configured port is 4001 and the expected port is 4000.
2. As proposer, use base revision `786936802a0679edf91e07fd4284ded8ed9892d5`
   and propose 4001 to 4000. Preview checks the pinned staging PR #46
   and its CI via read-only GitHub requests. No merge is performed.
3. As reviewer, check the diff and tests, approve, then execute once.
   Allow more than 60 seconds remaining for each step. Stop or expiry
   blocks new repairs. If the outcome is unclear, inspect the audit trail
   and sandbox-operations.sqlite before taking any further action.
4. Verify two consecutive fresh healthy checks and the product on port
   8781, then close the incident and stop the sandbox for cleanup.
   Only this catalogue scenario supports signed execution.
The journal survives restarts. If cleanup fails or the process is killed,
inspect Docker and reconcile the journal before starting a fresh session.
The adapter enforces expiry independently of the backend while running.

Only run against a disposable staging workspace with explicit operator approval.
No production DB, payment gateway, public website or customer source credentials
are needed. No Exhibit CLI installation is involved.

## Catalogue and deployment prevention

Follow [V2 staging](../hybrid/V2_STAGING.md) and append `--storefront` to
the existing cw_connect invocation. After the healthy control the connector
prints http://127.0.0.1:8781. Open it before approving the port fault. The
read-only page repeatedly reads the fixture through the existing worker.
On failure it shows an unavailable catalogue. It never triggers experiments
or submits telemetry itself. The connector still monitors every ten seconds,
and the existing dashboard remains the only place to authorize a repair.

CONFIG_PORT_MISMATCH uses the existing one-shot worker and the separate
signed executor. The existing staging manifest allowlist is now also a
callable preflight gate. To demonstrate rejection without executing Docker:

```sh
python -c "from integration.hybrid.staging import manifest,validate_candidate; validate_candidate(manifest(4001))"
```

Expect a nonzero exit with a blocked candidate. Only the explicit lab
injection path can stage the known bad fixture. This is a static policy,
not a guard learned from incident memory or installed on GitHub.

## Hosted test shop

The Docker defaults plus EXHIBIT_V2=1 enable the test shop. Existing custom policy,
investigator, memory or signing-key settings take precedence over the bundled recovery setup.
The checkout source, executor and signing keys are temporary. A restart invalidates pending plans.
Only a synthetic checkout snapshot stays in memory for up to 15 minutes. No customer connection is needed.

1. As an operator with reviewer and lab_operator roles, start one confirmation failure or timeout.
   Duplicate checkout is a control. Two attempts should produce one payment and one order without an incident.
2. Open the linked incident. Wait for automatic investigation and check the trace, captured payment,
   ledger counts and failed request. The model can select only a supported explanation.
   Check analysis for the actual provider, fallback and request count.
3. Review the cause and give a reason. Propose the suggested change using the two selected records.
   Check that the isolated preview names this order and preserves the original receipt.
4. A different signed-in reviewer must approve the exact plan within ten minutes. Send it once as an
   authorized operator. Check verification after several seconds. The adapter rereads the synthetic
   ledger under the source credential. These are local order lookups, not independent payment provider checks.
5. Under Affected transactions, record the completed order after checking both reads. Close the
   incident with a reason. Repeat the same scenario only after closure and experiment cleanup.
   A verified memory match should show zero model requests and still requires new approval.

## Synthetic checkout

For a fresh local V2 backend include the absolute directory
`integration/client_sandbox/workflows` in EXHIBIT_V2_WORKFLOWS (or copy
sandbox.yaml into the existing external workflows directory). Configure a
dedicated source in the sandbox workspace and staging environment. Supply
its credential privately in EXHIBIT_SANDBOX_EVENT_TOKEN. Never use a
production token. Run one authorized experiment from the Exhibit root:

```sh
python -m integration.client_sandbox ORDER_CONFIRMATION_FAILURE --backend-port 8000
```

Use DUPLICATE_CHECKOUT or DEPENDENCY_TIMEOUT for the other cases.
The runner checks the local intake and prompts before creating one isolated
experiment. The account must already be connected to the correct backend.
No scenario names, solutions or raw card data are forwarded to EXHIBIT.
The fixture is destroyed after the run. The returned experiment ID maps to
the V2 transaction ID. If delivery is uncertain, inspect the transaction
before any further action.

| Experiment | Evidence expected |
| --- | --- |
| Confirmation failure | Payment succeeds, a database trigger rejects order creation. One incomplete workflow. |
| Duplicate | Two submissions share a key, one payment and one order persist. No failure incident expected. |
| Timeout | The gateway delays its reply past the client deadline. The client reports timed_out. The separate ledger check counts one capture. No retry. |

## Adapter boundary

The host must enforce staging, role, authorization, one dispatch per request,
session expiry and rate limits. For synthetic checkouts import
`integration.client_sandbox.checkout.run` with a single allowlisted scenario
and approved=True **only after authorization**. This flag is not authentication.
Use the existing source intake for the returned events. The function opens
a temporary local HTTP gateway and an in-memory SQLite ledger, then shuts
both down. It cannot call a real processor. The receipt check belongs to
the experiment runner, not to the investigation engine. Trace references
are correlation IDs, not exported Jaeger spans.

There are no new public EXHIBIT routes here. Member 2 owns that contract.
Use Boutique for the separately approved shipping-only recovery demonstration.
These three fixtures demonstrate detection and reconciliation, not general
order repair. These fixtures do not establish memory reuse or full workflow recovery.
