"""Read-only, time-local proof of a guarded checkout. Run while Jaeger retains the trace."""
import argparse
from datetime import datetime
import json
from urllib.parse import urlencode
from urllib.request import urlopen
from uuid import UUID

from operator_cli import journal
from verify_logs import checked_fields
from verify_traces import fetch


def read(url):
    with urlopen(url, timeout=10) as response:
        return json.load(response)


def require(ok, message):
    if not ok:
        raise SystemExit("Unverified: " + message)


def verify(key):
    order = journal("inspect", key)
    failed = order["scenario"] == "F08"
    trace = order["trace"]
    events = order["events"]
    expected = ["CHECKOUT_STARTED", "CART_VALIDATED", "PAYMENT_SUCCEEDED", "SHIPPING_STARTED"]
    expected += ["SHIPPING_REJECTED"] if failed else ["SHIPPING_SUCCEEDED", "ORDER_CONFIRMED"]
    require([e["event_type"] for e in events] == expected, "event sequence")
    require(all(e["trace_id"] == trace and e["transaction_id"] == key and e["sequence"] == i
                for i, e in enumerate(events, 1)), "order identity")
    require(order["receipt"] and all(e["receipt_ref"] == order["receipt"] for e in events[2:]),
            "one consistent payment receipt")
    require(bool(order["tracking"]) != failed, "shipment state")
    require(not failed or events[-1]["dispatch_state"] == "rejected_before_dispatch", "rejection proof")
    data = fetch("traces/" + trace)[0]
    spans = {s["spanID"]: s for s in data["spans"]}

    def tag(s, name):
        return next((t["value"] for t in s.get("tags", []) if t["key"] == name), None)

    def service(s):
        return data["processes"][s["processID"]]["serviceName"]

    def parent(span):
        refs = [r["spanID"] for r in span["references"] if r["refType"] == "CHILD_OF"
                and r["traceID"] == trace]
        require(len(refs) == 1 and refs[0] in spans, "connected RPC")
        return spans[refs[0]]

    calls = {}
    parents = set()
    for op, target in (("GetQuote", "shippingservice"), ("Charge", "paymentservice"),
                       ("ShipOrder", "shippingservice")):
        found = [s for s in spans.values() if s["operationName"].endswith("/" + op)
                 and tag(s, "span.kind") == "server" and service(s) == target]
        require(len(found) == 1, "one server span for " + op)
        client = parent(found[0])
        root = parent(client)
        require(service(client) == service(root) == "checkoutservice"
                and client["operationName"].endswith("/" + op)
                and tag(client, "span.kind") == "client"
                and root["operationName"].endswith("/PlaceOrder"), "linked " + op)
        parents.add(root["spanID"])
        error = bool(tag(client, "error"))
        require(error == (failed and op == "ShipOrder"), "expected client outcome for " + op)
        calls[op] = {"service": target, "client_error": error, "server_span": found[0]["spanID"],
                     "start_us": client["startTime"]}
    require(len(parents) == 1 and calls["GetQuote"]["start_us"] <= calls["Charge"]["start_us"]
            <= calls["ShipOrder"]["start_us"], "ordered checkout RPCs")

    start = datetime.fromisoformat(events[0]["observed_at"]).timestamp()
    q = urlencode({"query": '{namespace="boutique"} |= "transaction_id=' + key + '"',
                   "start": int((start - 5)*1e9), "end": int((start + 60)*1e9)})
    logs = read("http://127.0.0.1:3100/loki/api/v1/query_range?" + q)["data"]["result"]
    seen = set()
    for stream in logs:
        for _, line, *_ in stream["values"]:
            fields = checked_fields(line)
            if fields.get("transaction_id") == key and fields.get("trace_id") == trace:
                seen.add((fields["operation"], fields["outcome"], fields["severity"]))
    require(("PaymentReceipt", "acknowledged", "info") in seen, "payment log")
    require(("ShipOrder", "observed", "error") in seen if failed else
            ("ShipOrder", "completed", "info") in seen, "shipping log")
    proof = {"transaction_id": key, "trace_id": trace, "calls": calls, "events": events,
             "logs": sorted(seen), "window_expired": order["expired"] if failed else None}
    if failed:
        # Metric alerts are time-window evidence, never proof of order identity.
        receipts = read("http://127.0.0.1:18000/deliveries")
        hits = [r for r in receipts if r["labels"]["alertname"] == "CheckoutShippingFailure"
                and r["labels"]["service"] == "checkoutservice"
                and start <= datetime.fromisoformat(r["started"]).timestamp() <= start+90]
        require({r["status"] for r in hits} == {"firing", "resolved"}
                and len({(r["fingerprint"], r["started"]) for r in hits}) == 1,
                "one observed and cleared shipping alert in the window")
        require(order["expired"] and not order["active"], "timed expiry")
        proof["alert_window"] = [{k: r[k] for k in ("fingerprint", "started", "status", "received")}
                                 for r in hits]
    return proof


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("transaction_id", type=UUID)
    print(json.dumps(verify(str(parser.parse_args().transaction_id)), indent=2))
