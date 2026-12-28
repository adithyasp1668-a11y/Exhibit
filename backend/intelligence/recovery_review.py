"""Read-only operator recommendations based on a saved AI finding and Solo evidence."""

from .models import Finding
from .recovery_advice import advise

CHECKS = {
    "latency": "Compare completed server time with its threshold and inspect dependency spans. Do not retry a confirmed order.",
    "unavailable": "Inspect service readiness and failed requests. Reconcile the payment provider before considering follow-up.",
    "bad_endpoint": "Compare the checkout destination with the approved configuration. Require operator approval for any rollback.",
    "operation_rejected": "Check the shipping rejection reason and confirm that dispatch never started. An unchanged request may be rejected again.",
}
VERIFY = [
    "Check two fresh service readings at least one scrape interval apart, a successful affected operation and cleared alerts.",
    "Verify the order outcome separately, including payment and shipment counts, or document no impact. Keep unresolved cases open.",
]


def review(data, graph, raw, events):
    finding = Finding.model_validate(raw) if raw else None
    result = dict(
        run=data["run_id"],
        incident_id=data["job"]["incident_id"],
        evidence_version=data["job"]["evidence_version"],
        model_status=finding.model_status if finding else "missing",
        diagnosis=None,
        state="manual_review",
        review="reconcile",
        execution_authorized=False,
        repeat_payment_allowed=False,
        human_approval_required_for_changes=True,
        verification=VERIFY,
        advice="Reconcile payment, dispatch and order state. Block retries while evidence is incomplete.",
        evidence_ids=[],
    )
    if graph["reason"] not in {"eligible", "no_direct_fault"}:
        return result
    tx = advise(data, events)
    result.update(tx)
    if tx["state"] == "incomplete":
        result["advice"] = (
            "Reconcile receipt, rejection and current dispatch state with Member 2. No retry is authorized."
        )
    if tx["state"] == "manual_review":
        return result
    if graph["reason"] == "no_direct_fault":
        if tx["state"] == "confirmed":
            result["review"] = "confirmed"
        return result
    if (
        not finding
        or finding.model_status != "ok"
        or finding.outcome != "supported"
        or len(graph["paths"]) != 1
    ):
        return result
    path = graph["paths"][0]
    lead = next(
        (h for h in finding.hypotheses if h.hypothesis_id == finding.lead_id), None
    )
    if (
        not lead
        or lead.contradicting_ids
        or path["support"] not in lead.supporting_ids
        or (lead.service, lead.fault_type, tx["trace_id"])
        != (path["services"][0], path["fault_type"], path["trace_id"])
    ):
        return result
    result["diagnosis"] = dict(
        service=lead.service,
        fault=lead.fault_type,
        support=path["support"],
        path=path["services"],
        check=CHECKS[lead.fault_type],
    )
    if (
        tx["state"] == "incomplete"
        and lead.fault_type == "operation_rejected"
        and path["kind"] == "failed_chain"
        and path["support"] in tx["evidence_ids"]
        and path["services"] == ["shippingservice", "checkoutservice"]
    ):
        result.update(
            review="shipment_review",
            prerequisites=[
                "Member 2 must recheck the original receipt, pre-dispatch rejection, current order revision and absence of any shipment or pending dispatch.",
                "Resolve the rejection cause and verify restoration. Any restoration requires separate human approval.",
                "Only then consider a shipment-only dry run with idempotency checks. Require fresh human approval tied to the unchanged preview before any retry.",
                "Verify exactly one payment, one shipment and one order confirmation. Never repeat payment.",
            ],
        )
    elif tx["state"] == "confirmed" and lead.fault_type == "latency":
        result["review"] = "latency_only"
    elif tx["state"] == "no_receipt_observed":
        result["review"] = "verify_payment"
    return result
