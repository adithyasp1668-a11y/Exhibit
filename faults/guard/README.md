# One-order shipping experiment

Member 4 operator guide for the single-node Ubuntu lab. Run from the Exhibit Git root. Keep the operator CLI, journal access, run IDs, labels for scoring and private evidence outside the diagnostic agent's tools. The existing whole-service chaos scenarios cannot test a failure between payment and shipment because GetQuote runs before the charge.

## Scope and approval

Only the dedicated synthetic USD shopper participates. Each preview reserves one fresh transaction UUID and one W3C trace ID for 180 seconds. A healthy purchase on the same deployment revisions in the last 30 minutes is required before F08. One execution consumes the preview. Rejection applies to one matching ShipOrder call for 30–300 seconds from approval. It cannot block GetQuote. Expiry is part of the approved plan. No payment, shipment or checkout is retried.

The operator is a trusted local user with kubectl access to kind-exibit-lab. The CLI records the local username and explicitly checks the expected duration and deployment generations. This is an operator rehearsal tool. It does not implement the signed Member 2 action API. Do not expose kubectl, this CLI or the private volume to a browser or model. A human must authorize each rollout and each individual live purchase before execution.

## Setup and preflight

Follow [the monitoring setup](../../infra/monitoring/lab/README.md) and use the pinned v0.10.8 source clone. The instrumentation deploy script builds both images, tests the guard, installs the journal, then rolls checkout and shipping. For a build without rollout add `--build-only` after the clone path. The shared volume requires a single node and a working local storage class. No additional host Python packages are needed.

```bash
(cd faults/guard && python3 -B -m unittest -v test_journal.py)
bash infra/monitoring/lab/instrumentation/deploy.sh ../boutique
# Keep the monitoring port forwards open in a separate terminal.
python3 -B faults/guard/operator_cli.py preflight
```

Preflight reads readiness, the instrumented mounts and the endpoints on 8080, 9090, 9093, 16686 and 3100. An unavailable signal or changed deployment stops execution. Run the following commands individually. Copy the exact id from each preview into the corresponding variable. Each execute command places one order using the demo card.

```bash
python3 -B faults/guard/operator_cli.py preview healthy
# Only after approval of this control purchase
python3 -B faults/guard/operator_cli.py execute "$HEALTHY_ID" --approve-healthy
python3 -B faults/guard/verify_run.py "$HEALTHY_ID"

python3 -B faults/guard/operator_cli.py preview F08 --seconds 60
# Only after approval of this order, rejection and timed expiry
python3 -B faults/guard/operator_cli.py execute "$RUN_ID" --approve-f08-with-expiry 60
python3 -B faults/guard/operator_cli.py inspect "$RUN_ID"
# After expiry and alert resolution, usually within two minutes
python3 -B faults/guard/verify_run.py "$RUN_ID"
```

The storefront returns HTTP 500 on this failure. Only the shipping entry point can record SHIPPING_REJECTED. A timeout, an absent tracking number or an alert alone is insufficient. If evidence is missing, stop and inspect the same ID. Do not run the purchase again. Repeat only the read-only verification if telemetry is still arriving.

## Evidence and boundaries

The guard reserves a transaction before checkout. The lab shopper's synthetic session carries the UUID to PlaceOrder. Checkout passes x-exibit-transaction-id on outbound RPCs. The journal records ordered events over two distinct Unix sockets. The sockets are mounted read-only in checkout and shipping, and neither service mounts the SQLite files. No journal service or external port is created. Ordinary shoppers do not contact the guard. The lab currently records only the designated synthetic purchases.

The checkout code persists the demo payment UUID before requesting shipping. Shipping asks the guard before generating a tracking ID. A committed rejection or a dispatch claim consumes that transition. An unknown result must go to manual review. The approved window is checked on the dispatch path even when the background expiry audit has not run. The guard never marks an order recovered on expiry.

The verifier joins Jaeger and Loki by trace and transaction, and checks alert receipts separately by time window. The receipts prove the alert fired and resolved during the window. Only journal evidence establishes the order outcome. Store verifier output outside Git before the in-memory traces expire. Share only the sanitized events with Member 2. The event list contains synthetic references and excludes customer details. Deleting the kind cluster destroys the lab journal.

## Transaction delivery

The [Member 2 handoff](HANDOFF.md) covers the authenticated event contract, lab-only verification and delivery status. The sender reads the same persistent events as the operator. It waits for an approved destination and never retries a purchase. An explicit payment validation failure produces PAYMENT_FAILED. A transport error leaves a separate local payment_unknown state for review. If the payment service responds but the journal write fails, stop and reconcile before any further action.

The [recovery sandbox](recovery/README.md) adds a signed shipping-only API and private input retention for new eligible purchases. The separate integration rollout and Member 2's acknowledgement and signing paths still require a joint rehearsal.
