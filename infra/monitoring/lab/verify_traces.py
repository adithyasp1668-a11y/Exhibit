"""Check real Jaeger client/server relationships for a successful Boutique checkout."""
import argparse
import json
import re
import secrets
import time
from http.cookiejar import CookieJar
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, Request, build_opener, urlopen

from verify_logs import checked_fields, query

JAEGER = "http://127.0.0.1:16686"
SHOP = "http://127.0.0.1:8080"
RPCS = {
    "Charge": "paymentservice",
    "GetQuote": "shippingservice",
    "ShipOrder": "shippingservice",
    "Convert": "currencyservice",
    "SendOrderConfirmation": "emailservice",
}


def checkout(*, lab_id=None, trace_id=None):
    shop = build_opener(HTTPCookieProcessor(CookieJar()))
    if lab_id:
        shop.addheaders.append(("Cookie", f"shop_session-id=exibit-{lab_id}; shop_currency=USD"))
    with shop.open(SHOP, timeout=15) as response:
        sku = re.search(r'/product/([A-Z0-9]+)', response.read().decode())
    if not sku:
        raise SystemExit("No product found on the local Boutique homepage")
    with shop.open(SHOP + "/cart", urlencode({"product_id": sku[1], "quantity": 1}).encode(),
                   timeout=20) as response:
        response.read()
    # Only the local demo payment service receives these synthetic test values.
    form = dict(email="lab@example.com", street_address="1 Test Street", zip_code="94043",
                city="Mountain View", state="CA", country="United States",
                credit_card_number="4111111111111111", credit_card_expiration_month="12",
                credit_card_expiration_year=time.gmtime().tm_year + 3, credit_card_cvv="123")
    trace_id = trace_id or secrets.token_hex(16)
    headers = {"traceparent": f"00-{trace_id}-{secrets.token_hex(8)}-01"}
    request = Request(SHOP + "/cart/checkout", urlencode(form).encode(), headers)
    with shop.open(request, timeout=25) as response:
        if b"Your order is complete" not in response.read():
            raise SystemExit("Checkout confirmation missing. No retry attempted.")
    print(f"Checkout confirmed. Trace {trace_id}", flush=True)
    return trace_id


def fetch(path):
    with urlopen(JAEGER + "/api/" + path, timeout=8) as response:
        return json.load(response)["data"]


def check_edges(trace):
    """Require both ends of each RPC under the same PlaceOrder server span."""
    spans = {span["spanID"]: span for span in trace["spans"]}
    names = {sid: trace["processes"][s["processID"]]["serviceName"] for sid, s in spans.items()}
    parents = {}
    for sid, span in spans.items():
        for ref in span.get("references") or []:
            if ref["refType"] == "CHILD_OF" and ref["traceID"] == trace["traceID"]:
                parents[sid] = ref["spanID"]

    def matches(sid, service, kind, operation):
        if names.get(sid) != service:
            return False
        s = spans[sid]
        tags = {tag["key"]: tag["value"] for tag in s.get("tags") or []}
        return (s["operationName"].endswith("/" + operation)
                and tags.get("span.kind") == kind and not tags.get("error"))

    def paired(sid, caller, target, operation):
        return (matches(sid, target, "server", operation)
                and matches(parents.get(sid), caller, "client", operation))

    for order in spans:
        if not paired(order, "frontend", "checkoutservice", "PlaceOrder"):
            continue
        missing = [op for op, target in RPCS.items()
                   if not any(parents.get(parents.get(sid)) == order
                              and paired(sid, "checkoutservice", target, op) for sid in spans)]
        if not missing:
            return len(spans), sorted(set(names.values()))
    return None


def matching_logs(trace_id):
    needed = {("checkoutservice", "PlaceOrder", "started"),
              ("checkoutservice", "PaymentReceipt", "acknowledged"),
              ("shippingservice", "ShipOrder", "completed")}
    selector = '{namespace="boutique",environment_id="exibit-lab"} |= "trace_id=' + trace_id + '"'
    for stream in query(selector):
        for _, line, *_ in stream["values"]:
            fields = checked_fields(line)
            if fields.get("trace_id") == trace_id:
                needed.discard((stream["stream"]["app"], fields["operation"], fields["outcome"]))
    return not needed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--checkout", action="store_true", help="Submit one local test order")
    mode.add_argument("--trace-id", help="Inspect a specific existing trace")
    args = parser.parse_args()
    if args.trace_id and not re.fullmatch("[0-9a-f]{32}", args.trace_id):
        parser.error("Expected 32 lowercase hex digits")
    fetch("services")
    tid = checkout() if args.checkout else args.trace_id
    deadline = time.monotonic() + 45
    reason = "No complete checkout found. Check traffic and the instrumentation rollout."
    while True:
        end = time.time_ns() // 1000
        params = urlencode(dict(service="checkoutservice", start=end-300_000_000, end=end, limit=20))
        recent = fetch("traces?" + params) if not args.trace_id else []
        candidates = [tid] if tid else [t["traceID"] for t in recent if check_edges(t)]
        for candidate in candidates:
            try:
                data = fetch("traces/" + candidate)
            except HTTPError as err:
                if err.code != 404:
                    raise
                continue
            if not data or data[0]["traceID"] != candidate:
                continue
            result = check_edges(data[0])
            if not result:
                reason = "Trace incomplete. Check the parent IDs and RPCs in " + JAEGER + "/trace/" + candidate
                continue
            if args.checkout and not matching_logs(candidate):
                reason = "Trace linked but missing correlated checkout or shipping logs"
                continue
            print(f"PASS {result[0]} spans across {len(result[1])} services: {', '.join(result[1])}")
            print("PASS frontend -> checkoutservice -> " + ", ".join(RPCS))
            if args.checkout:
                print("PASS matching Loki events for PlaceOrder, PaymentReceipt and ShipOrder")
            print(JAEGER + "/trace/" + candidate)
            return
        if time.monotonic() >= deadline:
            raise SystemExit("FAIL " + reason)
        time.sleep(3)


if __name__ == "__main__":
    main()
