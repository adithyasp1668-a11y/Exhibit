"""Check recent sanitized Boutique events without printing raw application logs."""
import argparse
import json
import re
import time
from urllib.parse import urlencode
from urllib.request import urlopen
from uuid import UUID

LOKI = "http://127.0.0.1:3100"
EXPECTED = {
    "frontend": {"CheckoutHTTP"},
    "checkoutservice": {"PlaceOrder", "PaymentReceipt"},
    "shippingservice": {"ShipOrder"},
    "paymentservice": {"Charge"},
}
FIELDS = {
    "operation": r"HTTP|CheckoutHTTP|PlaceOrder|PaymentReceipt|ShipOrder|GetQuote|Charge|Application",
    "outcome": r"started|observed|completed|acknowledged|processed|invoked|received",
    "severity": r"info|warn|error",
    "http_status": r"[1-5][0-9]{2}",
    "duration_ms": r"[0-9]{1,7}",
    "trace_id": r"[0-9a-f]{32}",
    "request_id": r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}",
}
FIELDS["transaction_id"] = FIELDS["request_id"]


def query(selector):
    end = time.time_ns()
    params = urlencode({
        "query": selector,
        "start": end - 300 * 10**9,
        "end": end,
        "limit": 1000,
        "direction": "backward",
    })
    with urlopen(f"{LOKI}/loki/api/v1/query_range?{params}", timeout=10) as response:
        result = json.load(response)
    if result["status"] != "success":
        raise SystemExit("Loki query failed")
    return result["data"]["result"]


def checked_fields(line):
    fields = {}
    for item in line.split(" "):
        key, _, value = item.partition("=")
        if key in fields or key not in FIELDS or not re.fullmatch(FIELDS[key], value):
            raise SystemExit("Unexpected log field or format. Inspect the Alloy allowlist.")
        fields[key] = value
    if not {"operation", "outcome", "severity"} <= fields.keys():
        raise SystemExit("Event is missing required fields")
    return fields


def verify(app, expected, request_id=None):
    selector = f'{{app="{app}"}}'
    if request_id:
        selector += f' |= "request_id={request_id}"'
    seen = set()
    count = 0
    for stream in query(selector):
        labels = stream["stream"]
        if (labels.get("namespace"), labels.get("environment_id"), labels.get("service")) != (
            "boutique", "exibit-lab", app
        ):
            raise SystemExit(f"Incorrect source labels for {app}")
        for _, line, *_ in stream["values"]:
            fields = checked_fields(line)
            if labels.get("severity") != fields["severity"]:
                raise SystemExit(f"Incorrect severity label for {app}")
            if request_id and (fields.get("request_id") != str(request_id)
                               or fields.get("http_status") != "200"):
                raise SystemExit("Expected a successful checkout for this request ID")
            seen.add(fields["operation"])
            count += 1
    if expected - seen:
        raise SystemExit(f"{app}: missing {sorted(expected - seen)}. Check recent checkout traffic.")
    print(f"PASS {app}: {count} sanitized entries, operations {sorted(seen)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request-id", type=UUID, help="Frontend request ID of a recent successful order")
    args = parser.parse_args()
    with urlopen(LOKI + "/ready", timeout=5) as response:
        if response.read().strip() != b"ready":
            raise SystemExit("Loki is starting")
    for service, operations in EXPECTED.items():
        verify(service, operations)
    if args.request_id:
        verify("frontend", {"CheckoutHTTP"}, args.request_id)
