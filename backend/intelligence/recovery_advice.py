"""Conservative read-only interpretation of one original Solo checkout."""

from uuid import UUID

from .dna import validate
from .models import Evidence, InvestigationInput

EVENTS = {
    "QUOTE_CREATED": ("shippingservice", "GetQuote", 200),
    "PAYMENT_SUCCEEDED": ("paymentservice", "Charge", 201),
    "NOT_READY": ("paymentservice", "Charge", 503),
    "SHIPPING_REJECTED": ("shippingservice", "ShipOrder", 422),
    "SHIPPING_SUCCEEDED": ("shippingservice", "ShipOrder", 201),
    "CHECKOUT_FAILED": ("checkoutservice", "PlaceOrder", 502),
    "ENDPOINT_MISMATCH": ("checkoutservice", "PlaceOrder", 502),
    "ORDER_CONFIRMED": ("checkoutservice", "PlaceOrder", 201),
}
POLICY = {
    "incomplete": (
        "high",
        "Verify the original receipt, rejection, current dispatch state and order revision with M2. Check that the shipment issue is resolved before requesting a dry run. Require separate approval for restoration and any shipment retry.",
    ),
    "manual_review": (
        "critical",
        "Reconcile current payment, dispatch and confirmation records. Missing or conflicting evidence blocks a retry.",
    ),
    "confirmed": (
        "low",
        "The journal records a receipt, shipment and confirmation. No transaction intervention indicated. Investigate any latency separately.",
    ),
    "no_receipt_observed": (
        "review",
        "The sandbox stopped before a receipt was recorded. Check the service issue and confirm the payment state before any follow-up.",
    ),
}


def advise(data, events):
    job = InvestigationInput.model_validate(data["job"])
    rows = [Evidence.model_validate(x) for x in data["rows"]]
    validate(job, rows)
    if not events or set(job.evidence_ids) != {r.evidence_id for r in rows}:
        raise ValueError("Incomplete scope")
    tx = str(UUID(events[0]["transaction_id"]))
    trace = events[0]["trace_id"]
    unique = {}
    for e in events:
        if e["transaction_id"] != tx or e["trace_id"] != trace:
            raise ValueError("Mixed scope")
        key = str(UUID(e["event_id"]))
        if unique.setdefault(key, e) != e:
            raise ValueError("Conflicting event ID")
    events = list(unique.values())
    state = "manual_review"
    refs = []

    def result():
        risk, text = POLICY[state]
        return dict(
            incident_id=job.incident_id,
            evidence_version=job.evidence_version,
            transaction_id=tx,
            trace_id=trace,
            state=state,
            risk=risk,
            advice=text,
            evidence_ids=refs,
            amount_minor=None,
            currency=None,
            execution_authorized=False,
            repeat_payment_allowed=False,
            human_approval_required_for_changes=True,
        )

    if len({e["span_id"] for e in events}) != len(events):
        return result()
    root = events[-1]
    if root["parent_span_id"] is not None:
        return result()
    for e in events:
        name = e["event"]
        if EVENTS.get(name) != (e["service"], e["operation"], e["http_status"]):
            return result()
        if e is not root and e["parent_span_id"] != root["span_id"]:
            return result()
        if name in ("PAYMENT_SUCCEEDED", "SHIPPING_SUCCEEDED", "ORDER_CONFIRMED"):
            if not e.get("reference"):
                return result()
        elif e.get("reference") is not None:
            return result()
        expected = (
            "rejected_before_dispatch"
            if name == "SHIPPING_REJECTED"
            else "request_failed"
        )
        scoped = [
            r
            for r in rows
            if r.source == "journal"
            and r.source_ref == e["event_id"]
            and r.trace_id == trace
            and r.span_id == e["span_id"]
            and r.service == e["service"]
            and r.query in ("request_failed", "rejected_before_dispatch")
        ]
        if len(scoped) != 1:
            return result()
        r = scoped[0]
        if (r.status, r.observed_at, r.query, r.value, r.excerpt) != (
            "ok",
            e["started_at"],
            expected,
            int(e["http_status"] >= 400),
            e["operation"] + " HTTP " + str(e["http_status"]),
        ):
            return result()
        refs.append(r.evidence_id)
    if {
        r.evidence_id
        for r in rows
        if r.query in ("request_failed", "rejected_before_dispatch")
    } != set(refs):
        return result()
    sequence = [e["event"] for e in events]
    if sequence == [
        "QUOTE_CREATED",
        "PAYMENT_SUCCEEDED",
        "SHIPPING_REJECTED",
        "CHECKOUT_FAILED",
    ]:
        state = "incomplete"
    elif sequence == [
        "QUOTE_CREATED",
        "PAYMENT_SUCCEEDED",
        "SHIPPING_SUCCEEDED",
        "ORDER_CONFIRMED",
    ]:
        state = "confirmed"
    elif sequence in (
        ["QUOTE_CREATED", "NOT_READY", "CHECKOUT_FAILED"],
        ["QUOTE_CREATED", "ENDPOINT_MISMATCH"],
    ):
        state = "no_receipt_observed"
    return result()
