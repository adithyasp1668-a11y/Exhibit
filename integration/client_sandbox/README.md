# Client sandbox handoff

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
order repair. Do not present memory reuse, user permissions, full workflow
recovery or a new dashboard button as verified by these tests.
