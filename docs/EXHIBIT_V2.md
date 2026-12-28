# Exhibit V2 — Integrating a new product

**Plan for tomorrow · 29 December 2026 · Proposed work**

The first milestone is a working demonstration that a second product can use Exhibit without changes to the investigation or recovery code. Keep V1 available for the hackathon demo. Start a separate Git branch named `v2/integrations` and use a disposable database and synthetic events.

## Tomorrow’s demo

Replay a checkout where payment succeeded and shipping was explicitly rejected. Then import a subscription workflow where payment succeeded and account activation failed. Show both incomplete transactions in Exhibit, each with its own event history, failed step and evidence. Add the second workflow using only a configuration file and event fixtures.

The first day covers detection and inspection. Recovery remains disabled for V2 until a customer adapter can independently verify the business outcome. A missing confirmation alone cannot establish that an operation failed.

## Build in this order

- [ ] **1. Define the contract.** Add versioned workflow definitions and events under `backend/app/v2/`. Start with ordered steps. Reject duplicate step names, unknown operations and unsupported versions. Pin each transaction to its original workflow version.
- [ ] **2. Ingest events.** Add an authenticated `POST /api/v2/events` endpoint. Derive workspace and source from the integration credential. Persist events separately from the V1 checkout ledger. Deduplicate by workspace, source and event ID. Accept identical replays and reject conflicting payloads with HTTP 409.
- [ ] **3. Derive transaction state.** Group events by workspace, workflow and transaction ID. Use sequence numbers to rebuild history when events arrive late. Flag gaps or conflicting outcomes for review. Preserve successful steps and distinguish a definitive rejection from a timeout.
- [ ] **4. Expose a read-only view.** Add `GET /api/v2/transactions` and a detail endpoint scoped to the signed-in workspace. Display the ordered timeline, evidence references and reason for the current state. Keep this view behind a V2 feature flag. Leave V1 approval and execution routes untouched.
- [ ] **5. Prove portability.** Add two workflow files and a fixture replay command under `examples/v2/`. Document setup, expected output and cleanup. Run the same tests against both workflows, then run V1 regression checks.

## Example contract

Proposed workflow file for a subscription product

```yaml
id: subscription
version: 1
steps: [payment, activation]
```

Example second event, following a successful payment

```json
{
  "event_id": "evt-002",
  "transaction_id": "sub-104",
  "workflow": "subscription",
  "workflow_version": 1,
  "sequence": 2,
  "operation": "activation",
  "status": "rejected",
  "occurred_at": "2026-12-29T09:15:00Z",
  "evidence_ref": "fixture://activation/evt-002"
}
```

Use opaque references to evidence. Exclude credentials, payment details and customer personal data. Treat references as identifiers and never fetch arbitrary URLs from incoming events.

## Acceptance tests

| Input or action | Expected result |
|---|---|
| Payment succeeded, shipping rejected | Checkout shows incomplete with payment preserved |
| Payment succeeded, activation rejected | Subscription shows incomplete without a new code branch |
| Every configured step succeeded | Transaction shows complete |
| Timeout or missing sequence | Outcome stays uncertain and recovery is unavailable |
| Event 2 arrives before event 1 | History converges to the same state as ordered delivery |
| Same event delivered twice | One stored event and one timeline entry |
| Same event ID with changed content | HTTP 409 and original evidence preserved |
| Another workspace uses the same transaction ID | Independent records with no cross-workspace reads |
| New workflow version imported | Existing transactions retain their original definitions |
| V2 flag disabled | V1 checkout, review and recovery behavior remains unchanged |

Run `make test`, `npm --prefix frontend test`, `npm --prefix frontend run typecheck` and `npm --prefix frontend run build`. Record results and save a short walkthrough of both fixtures. If time runs short, finish the API and replay tests first and leave the UI explicitly open.

## After tomorrow

1. **Connect existing systems.** Add a read-only customer-hosted connector for OpenTelemetry and Prometheus. Map trace IDs to transaction evidence and pass scoped evidence to Gemini. Support webhooks before adding Node.js and Python SDKs.
2. **Make recovery reusable.** Extract the shipping sandbox behind a common adapter with preview, approval, execution and independent outcome verification. Require a fresh state check, a durable idempotency key and an audit record. On uncertain execution, reconcile before any further attempt. Prove the contract with a second sandbox adapter for subscription activation.
3. **Enable self-service setup.** Add workspace roles, credential rotation, workflow import, connection diagnostics and a guided test incident. Verify isolation before onboarding external customers.
4. **Measure onboarding.** Have a developer integrate a third sample application using the guide alone. Record setup time, required application changes, missed events and any Exhibit core edits.

## Existing code to consult

- [Checkout ledger](../backend/app/purchases.py) and [ledger tests](../backend/tests/test_checkout_ledger.py)
- [Approval and execution](../backend/app/action_api.py) and [shipping verification](../backend/app/shipping.py)
- [Recovery UI](../frontend/src/components/live/order-recovery.tsx) and [sandbox prerequisites](../faults/guard/recovery/README.md)

V1’s shipping adapter is lab-specific. The V2 demo establishes configurable event tracking only. Each real customer still needs an authorized event source and an operation-specific recovery contract.
