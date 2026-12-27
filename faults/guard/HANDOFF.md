# Member 4 to Member 2 · Customer checkout events

**Receiver needed** on the backend branch. Implement the team v1 endpoint below for customer purchases. Keep the existing command history under `/api/transactions` intact. It tracks recovery actions and has a different identity and lifecycle.

## HTTP agreement

- Accept one JSON event per `POST /api/v1/transactions/events` with the dedicated `Authorization: Bearer <EVENT_TOKEN>` and `Idempotency-Key` equal to event_id. Scope this credential to the lab sender. Never reuse the alert or reviewer token.
- Commit the event and its deduplication record before returning HTTP 202. Return JSON with `event_id` set to the exact submitted UUID and `duplicate` set to boolean false. Return 202 with duplicate true for a previously committed identical replay.
- Return 409 and quarantine a conflicting body for the same event ID or the same transaction and sequence. Preserve the original record. Reject missing credentials, overbroad fields and invalid payloads. Keep an order with gaps or conflicting outcomes in manual review.
- The contract lives in the team integration document, sections 10 and 13. Sender validation is in [delivery.py](delivery.py). This handoff concerns synthetic USD orders before recovery.

| Field | Content |
| --- | --- |
| schema_version, environment_id | Strings `1.0` and `exibit-lab` |
| transaction_id, event_id | Distinct UUIDs for the order and each immutable event |
| trace_id | 32 lowercase hexadecimal characters for correlation to Jaeger and Loki |
| sequence, observed_at | Integer starting at one within an order and a UTC timestamp with offset |
| event_type, service, operation | The observed step, reporting process and RPC. For example checkoutservice records a Charge receipt. |
| amount_minor, currency | Integer cents once the cart total is known, otherwise null. Currency is USD. |
| receipt_ref, tracking_ref | Opaque sandbox references, initially null. A successful charge requires a receipt. |
| dispatch_state | not_started, rejected_before_dispatch, dispatched, acknowledged or unknown |
| reason_code, retry_of | Null when unused. Current reasons are PAYMENT_DECLINED and PRE_DISPATCH_REJECTION. Recovery events reference the original rejection event ID. |

## How to interpret the stream

A successful purchase progresses through CHECKOUT_STARTED, CART_VALIDATED, PAYMENT_SUCCEEDED, SHIPPING_STARTED, SHIPPING_SUCCEEDED and ORDER_CONFIRMED. A confirmed validation decline ends with PAYMENT_FAILED instead of PAYMENT_SUCCEEDED. A payment transport failure is locally held for manual review. The shared vocabulary lacks a payment-unknown event, so an unfinished checkout is insufficient proof that funds did or did not move.

For an incomplete order, require a payment receipt, amount, contiguous history and an explicit SHIPPING_REJECTED event with rejected_before_dispatch. SHIPPING_OUTCOME_UNKNOWN requires investigation. Never charge again. A cleared alert does not resolve an order. Join incidents through a failed operation's trace ID. Do not attach every purchase in an alert time window.

## Local verification without contacting the team backend

For the [recovery sandbox](recovery/README.md), accept subsequent events from lab-adapter and shippingservice. These use a fresh trace, the original transaction and receipt, and consecutive sequence numbers starting at six. The retry can end with SHIPPING_OUTCOME_UNKNOWN. Require an independently verified order before closing the case.

Run from the Exhibit root. The first command runs isolated tests. The second runs in the updated sender container and reads the journal in read-only mode. Its SQLite receiver and delivery state are temporary. Neither command places orders or sends data to a teammate.

```bash
(cd faults/guard && python3 -B -m unittest -v test_journal.py test_delivery.py)
kubectl --context kind-exibit-lab -n boutique exec -i deploy/exibit-journal -c sender -- python -B - --journal < faults/guard/verify_delivery.py
```

Alternatively run `python3 -B faults/guard/verify_delivery.py --evidence <healthy.json> <rejected.json>` with local evidence files from verify_run.py. Only the events array is loaded. The test drops a response after committing the first event, restarts the sender logic, checks exact payload equality and probes authentication and conflicting replay. The receiver is a test fixture. Its acknowledgements never count toward shared delivery.

## Connecting the actual backend

1. Member 2 provides the intake route on an authenticated private connection. Agree on the HTTPS origin and a dedicated high-entropy bearer token through a secret channel. Do not send tokens through chat, Git or browser code.
2. Member 4 checks that the intended lab database can accept the existing backlog. The operator deploys the instrumented profile described in [README.md](README.md) with approval. The sender remains idle when the optional destination Secret is absent.
3. With authorization to transmit, provision the Kubernetes Secret `exibit-event-destination` in namespace `boutique` with keys `API_INTERNAL_URL` and `EVENT_TOKEN`. Use a trusted HTTPS origin without a path. Numeric HTTP loopback is reserved for same-pod tests. A laptop's localhost is not reachable as localhost inside the pod. Mount only those keys. The sender reads the projected files and starts automatically. A different origin has a separate acknowledgement history and will receive the backlog.
4. Inspect counts without revealing credentials or private operator state.

```bash
kubectl --context kind-exibit-lab -n boutique exec deploy/exibit-journal -c sender -- python -B /app/delivery.py status
```

Compare the event IDs and counts with Member 2's committed rows. Verify that replay creates no extra rows and both orders have the expected final event. Keep real acknowledgement evidence separate from test output.

## Failure behavior

The journal on the PVC is the source queue. A separate SQLite table records attempts, short leases, retry deadlines and acknowledgements by destination, order and sequence. HTTP runs outside the write transaction. Retries use the original event ID and back off up to five minutes. A sender crash can cause a replay after a 30-second lease. Network errors, auth failures, invalid responses and absent routes cannot advance the sequence. A 400, 409, 413 or 422 or a failed local validation quarantines the event and holds the rest of that order. Unrelated orders can proceed. Reconcile conflicts with Member 2 before any manual repair. No queue operation calls Charge or ShipOrder.
