# Recovery sandbox · Member 4

This profile can retry a single synthetic shipment. It has no method to charge, replay checkout, empty a cart or send email. A confirmed result means the sandbox shipment was recorded and its response matched the durable tracking reference. Member 2 still owns user review, case closure and exposure calculations.

## Reproduce the isolated tests

Use Ubuntu from the Exhibit root with Docker Desktop, kind-exibit-lab and the pinned Online Boutique v0.10.8 Git clone. Adjust the clone path. These commands build locally and validate the optional deployment without applying it.

```bash
bash infra/monitoring/lab/instrumentation/deploy.sh ../boutique --build-only
bash faults/guard/recovery/build.sh ../boutique --test
bash faults/guard/recovery/install.sh --check
```

The test container uses `--network none`, an ephemeral SQLite journal, fixture payment receipts, temporary signing keys and a test replacement for the cluster readiness check. It runs the actual instrumented Go shipping server and calls its ShipOrder gRPC method on container loopback. A successful test is evidence for the sandbox only. The live journal is never mounted. Tests include concurrent submissions, replay, incorrect signatures, revision changes, lost replies and missing inputs.

## Eligibility and outcome

The operator must first approve a new instrumented lab order and the specific pre-dispatch experiment. Earlier orders lacking retained shipping inputs stay blocked. Never synthesize a missing order payload from a matching amount or a later shopping cart.

The guard recognizes the exact one-item synthetic address fixture used in verify_traces.py. Only a versioned product code is retained privately on rejection. Approval parameters cannot change the item, quantity, address or gRPC destination. The journal must show five unique, contiguous events ending in SHIPPING_REJECTED, one consistent receipt and amount, no shipment, no earlier claim and an expired fault window. An unknown payment or shipping outcome blocks automatic recovery.

Preview and execution independently require a matching shipping image, ready deployment generation, two recent availability readings at least ten seconds apart, evidence of a recent successful ShipOrder client call and no applicable active alerts. Member 2 must also check the current human review, current evidence and service verification before authorizing execution.

One transaction permanently claims one operation before dispatch. The shipping service verifies a fresh trace, retained fixture and live claim, then records the tracking reference before returning. A matching reply appends a lab confirmation. New events continue the sequence with the original receipt, a new trace ID and retry_of pointing at the rejected event. A lost response or expired in-flight claim requires manual reconciliation. Query the original action. Never resubmit under a different ID or clear the claim.

## Member 3 read-only observations

The optional observer runs as a separate process and Kubernetes service account. It has no mounted journal, payment references, execution token or approval keys. Its role can read the checkout deployment and list namespace events. The HTTP handler limits event queries to the named lab deployment, omits raw messages, and compares six checkout endpoints without returning their values.

After building the image, use `python3 -B faults/guard/recovery/check_observer.py` to test the transforms against current Kubernetes and local Prometheus data in an offline container. Run `bash faults/guard/recovery/observer.sh --check` to validate the manifest. Neither command deploys the API.

After rollout approval, provision a distinct random OBSERVE_TOKEN of at least 32 characters in the `exibit-observer-access` Secret in boutique. Run `bash faults/guard/recovery/observer.sh --install` and privately forward `kubectl --context kind-exibit-lab -n boutique port-forward --address=127.0.0.1 deployment/exibit-observer 8766:8766`. Use a private authenticated tunnel for another host. Do not give Member 3 the Member 2 credentials or kubeconfig.

Send a bearer-authenticated GET to `http://127.0.0.1:8766/lab/v1/observations` with query parameters service, kind, window_start and window_end. Use UTC ISO timestamps with offsets and a window up to 15 minutes long within the last six hours. Send the token only through a server-side tool. The response includes environment_id, service, kind, source, queried_at and items.

| Kind | Interpretation |
| --- | --- |
| readiness | Original replica availability samples with their scrape timestamps |
| restarts | Cumulative restart counts per series within this response. Compare samples within each series. |
| events | Last reported time of each matching Deployment event with a bounded reason and warning flag |
| config_diff | Current checkoutservice template compared to the pinned endpoints. A window ending more than 20 seconds ago returns no current snapshot. |

Empty results do not prove health. Event retention may be shorter than the requested window. Unknown services and oversized windows are rejected. A failed source returns HTTP 503.

## Member 2 integration

The adapter listens on pod loopback port 8765. Use separate random bearer credentials of at least 32 characters for read and execute. The following paths are relative to `/lab/v1`.

| Route | Identity | Purpose |
| --- | --- | --- |
| GET /health | Read | Current shipping readiness and bound deployment revision |
| GET /orders/{transaction_id} | Read | Receipt, dispatch state, shipment count, tracking, confirmation and journal revision |
| POST /preview | Execute | Exact one-order plan, eligibility checks, scope, expiry and preview reference |
| POST /execute | Execute plus signed approval | Claim one attempt, run it and return HTTP 202 with operation status |
| GET /operations/{action_id} | Read | Retrieve the durable result using the original action ID |

Use a UUID action_id, kind `retry_shipping`, environment_id `exibit-lab`, target with that environment_id, namespace `boutique` and service `shippingservice`. Parameters must contain transaction_id, receipt_ref, rejected_event_id and integer order_revision. Read the revision from the order. Use the rejection event ID from the same original transaction.

The proposed wire format for the team agreement uses an Ed25519 public key in PEM format. Member 2 retains the private key exclusively on its server. After exact human approval, sign the normalized preview request plus preview_ref, target_revision, plan_version (integer 1), approved_at, expires_at and actor_id (UUID). Use lowercase hyphenated UUID strings and offset-aware ISO timestamps. Encode the object as UTF-8 JSON with sorted keys, ASCII escaping and no whitespace, equivalent to `adapter.canonical`. Add the standard Base64 signature as approval_assertion. Never send the private key. The signed expiry must fall within the 180-second preview. An exact replay returns the same operation. Changed evidence, a second action for the same transaction or a stale preview fails closed.

The payment_calls field counts durable successful payment events in this single-attempt lab. Unknown results require independent reconciliation. Compare the original and retry traces for any unexpected charge spans before closing the case. The signed wire format and keys must be coordinated with Member 2 before the shared rehearsal.

## Optional integration rollout

Deploy only with approval for the recovery-capable instrumentation and adapter. A live shipping retry requires a separate order-specific human approval. Keep the adapter out of ordinary agent tools.

1. Build and test as above, then roll out the matching instrumentation using the [operator guide](../README.md). Confirm the journal is ready. Do not reset the persistent claim.
2. Provision `exibit-recovery-access` in namespace `boutique` with LAB_READ_TOKEN, LAB_EXEC_TOKEN and APPROVAL_VERIFY_KEY through the team's private secret channel. The adapter receives only a verification key. Avoid putting credentials into Git, chat or command history.
3. Run `bash faults/guard/recovery/install.sh --install`. This checks the fixed cluster, required Secret, journal support and matching shipping build before loading the local image. Its service account can only read the named shipping deployment. The manifest creates no public Service.
4. Forward privately with `kubectl --context kind-exibit-lab -n boutique port-forward --address=127.0.0.1 deployment/exibit-recovery 8765:8765`. Set LAB_ADAPTER_URL on the authenticated consuming server. Use a private protected tunnel across machines.
5. Run an explicitly approved fresh rehearsal with Member 2. Verify the transaction intake and acknowledgement history, signed action, one shipping result, unchanged payment receipt, linked retry trace and outstanding exposure independently. Automatic expiry is not a manual service repair.
