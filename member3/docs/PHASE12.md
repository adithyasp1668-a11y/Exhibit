# Phase 12 · Member 3 telemetry coverage

Run in member3. No new dependencies. This package adds a standalone read-only contract check alongside the investigation adapters. It does not deploy or change any services.

## Work independently

    $py = ".\.venv\Scripts\python.exe"
    & $py -m pytest -q intelligence/tests
    & $py -m evaluation.phase12 status

Status only checks settings. Missing settings are expected before integration. Tests use isolated lab services and controlled HTTP responses. Do not send .env, tokens or raw telemetry to chat.

## Coordinate with Member 4

Ask for approved private forwards on YOUR laptop, a separate read-only adapter token via a secure channel, and one completed checkout trace ID with its UTC timestamp. A localhost URL on another laptop cannot be reached directly. Do not expose cluster ports publicly. Confirm the actual local ports and the destination of the adapter forward before setting credentials.

Example settings for .env once the forwards exist

    PROMETHEUS_URL=http://127.0.0.1:9090
    LOKI_URL=http://127.0.0.1:3100
    JAEGER_URL=http://127.0.0.1:16686
    LAB_ADAPTER_URL=http://127.0.0.1:8765

Set LAB_READ_TOKEN privately. Never use an execution credential. Retain your existing Gemini settings. Rerun status. Only loopback HTTP(S) origins with an explicit port are accepted. Configured indicates syntax only.

## Check real evidence

Use a successful checkout in the previous five minutes with completed ingestion. Use a 32-character lowercase hexadecimal trace ID.

    $trace = Read-Host "Checkout trace ID"
    & $py -m evaluation.phase12 collect --trace "$trace"

For an older capture, set the end of the five-minute interval to a time shortly after checkout, including UTC milliseconds.

    $end = Read-Host "UTC end in YYYY-MM-DDTHH:mm:ss.sssZ format"
    & $py -m evaluation.phase12 collect --trace "$trace" --end "$end"

The command uses GET only. No model calls. The private runs/phase12-*/coverage.json contains normalized values, timestamps and trace/span IDs. Share only the terminal summary. Partial results are saved even when coverage is incomplete and the command exits with code 1.

## Interpret 22 coverage checks

For checkoutservice, paymentservice and shippingservice in boutique, check two aggregate Prometheus queries (request increase and p95 ms), structured Loki records scoped to the trace, and four adapter observations (readiness, events, restarts and config_diff). One Jaeger query checks server-span ancestry from PlaceOrder to Charge and GetQuote or ShipOrder, including intermediate client spans. The lab adapter must return integer values, UTC timestamps, matching kind and service. Loki records need operation, severity, outcome and transaction_id. Jaeger needs the JSON /api/traces endpoint. Confirm mapping and OpenTelemetry export with Member 4.

Observed means a measurement exists. It does not assert health. Metrics are aggregate. A stopped checkout can legitimately lack downstream spans. Empty may mean no events, no matching trace or missing instrumentation. Partial indicates incomplete ancestry. Stale uses a 60-second threshold relative to the selected end. Unreachable suggests a forward or timeout problem. For http_error verify permissions and API paths. Invalid_response means the format or scope needs inspection. Never invent missing observations. Only complete source coverage returns zero from collect.

Still needed for team signoff: real lab verification including restart and replica semantics, actual adapter mappings, source freshness, production investigation callback integration with Member 2, and blinded benchmark runs. This check does not test live fault injection, transaction recovery or AI accuracy.
