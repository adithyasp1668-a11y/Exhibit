"""Build a blind evidence archive locally without running a checkout."""
import argparse
import json
import re
import secrets
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile, ZIP_DEFLATED

from run import HERE, CASES, ablate, check, freeze_f09, validate, save


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def snapshot(path):
    source = load(path)
    check(source["window_expired"] is True, "F08 did not expire")
    events = source["events"]
    check([e["event_type"] for e in events] == ["CHECKOUT_STARTED", "CART_VALIDATED",
          "PAYMENT_SUCCEEDED", "SHIPPING_STARTED", "SHIPPING_REJECTED"]
          and events[-1]["dispatch_state"] == "rejected_before_dispatch", "incomplete original proof")
    data = freeze_f09(path)
    data["spans"] = []
    for op in ("GetQuote", "Charge", "ShipOrder"):
        call = source["calls"][op]
        check(call["client_error"] is (op == "ShipOrder"), "unexpected original RPC outcome")
        data["spans"].append(dict(operation=op, start_us=int(call["start_us"]), error=call["client_error"]))
    return data


def public(data):
    # Whitelist fields, operations and values, including nested fields. No original IDs.
    allowed = {"grpc_status", "logs", "spans", "readiness", "alert", "events", "endpoint_checks"}
    row = {k:v for k,v in data.items() if k in allowed}
    for span in row.get("spans", []):
        span.pop("span_id", None)
        check(set(span) <= {"operation","start_us","duration_us","error"} and
              span["operation"] in {"PlaceOrder","GetCart","GetProduct","Convert","GetQuote","Charge",
                                    "ShipOrder","EmptyCart","SendOrderConfirmation"} and
              type(span["start_us"]) is int and type(span.get("duration_us",0)) is int
              and type(span["error"]) is bool, "invalid span")
    check(row.get("grpc_status") in (None,"OK","INTERNAL","UNAVAILABLE","DEADLINE_EXCEEDED"),
          "unexpected RPC status")
    for item in row.get("logs", []):
        if isinstance(item, list):
            check(len(item) == 3 and item[0] in ("PaymentReceipt","PlaceOrder","ShipOrder","GetQuote")
                  and item[1] in ("received","acknowledged","observed","started","completed")
                  and item[2] in ("error","info"), "unexpected log fields")
        else:
            check(item in ("PlaceOrder","PaymentReceipt","ConfirmationSent"), "unexpected log")
    for key, names in (("readiness", {"cartservice","currencyservice","paymentservice","shippingservice",
                       "emailservice","productcatalogservice","recommendationservice","jaeger","alerts"}),
                       ("endpoint_checks", {"CART","CURRENCY","PAYMENT","SHIPPING","EMAIL","PRODUCT_CATALOG"})):
        for name, flag in row.get(key, {}).items():
            check(name in names and type(flag) is bool, "invalid dependency check")
    for event in row.get("events", []):
        check(event == {"type":"rollout", "service":"recommendationservice",
                        "observed_us":int(event["observed_us"])}, "invalid change event")
    alert = row.get("alert")
    if isinstance(alert, list):
        for item in alert:
            check(set(item) == {"received","status"} and item["status"] in ("firing","resolved")
                  and re.fullmatch(r"[0-9T:.+Z-]+", item["received"]), "unexpected alert field")
    elif alert is not None:
        check(alert == dict(alertname="CheckoutHighLatency", service="checkoutservice", severity="warning"),
              "unexpected alert labels")
    return row


def pack(root, prior):
    check(not root.is_relative_to(HERE.parents[1]), "keep evidence outside Git")
    index = load(root/"private/index.json")
    rows = {"F08":snapshot(prior)}
    for case in [*CASES,"F09","F10","baseline","postcheck"]:
        opaque = index[case]
        check(re.fullmatch("[a-f0-9]{32}", opaque), "invalid case reference")
        meta = load(root/"private"/(opaque+".json"))
        data = load(root/"blind"/(opaque+".json"))
        check(meta["case"] == case, "mismatched operator record")
        if case not in ("F09","F10"):
            validate(case, data)
            check(meta["restored"] and all(meta["restored"].values()), "unhealthy after case")
        if case in ("baseline","postcheck"):
            continue
        rows[case] = data
    check(rows["F09"] == ablate(rows["F08"], "spans"), "trace ablation mismatch")
    check(rows["F10"] == ablate(rows["F06"], "logs"), "log ablation mismatch")
    cases = list(rows)
    secrets.SystemRandom().shuffle(cases)
    key = {uuid4().hex:case for case in cases}
    payload = {oid:public(rows[case]) for oid,case in key.items()}
    check(len(payload) == 12, "incomplete run")
    out = root/("export-"+uuid4().hex[:8])
    out.mkdir(mode=0o700)
    save(out/"operator-only.json", key)
    with ZipFile(out/"member3.zip","x",compression=ZIP_DEFLATED) as z:
        for oid, row in payload.items():
            z.writestr(oid+".json", json.dumps({"run_id":oid,"evidence":row}, sort_keys=True))
    with ZipFile(out/"member3.zip") as z:
        check(z.testzip() is None and len(z.namelist()) == 12, "invalid export")
        for name in z.namelist():
            doc = json.loads(z.read(name))
            check(doc["run_id"]+".json" == name and payload[doc["run_id"]] == doc["evidence"],
                  "archive verification failed")
    print("Verified 12 blind snapshots. Share only", out/"member3.zip")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("prior", type=Path)
    args = parser.parse_args()
    pack(args.run.resolve(), args.prior)
