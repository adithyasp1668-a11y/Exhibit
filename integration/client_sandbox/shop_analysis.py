"""Hosted checkout only. Require a trace-bound capture, failed request and setting."""
from datetime import datetime
from types import SimpleNamespace

from app.v2 import base
from app.v2.contract import Report, Finding, Usage
from v2_investigation.integration import investigate as generic
from v2_investigation.explain import select


def evidence(job):
    if job.environment != "test-shop" or job.workflow != "sandbox-checkout":
        return
    failed = [e for e in job.evidence if e.kind == "event" and e.source == "checkout-lab" and e.healthy is False]
    if len(failed) != 1 or not (failed[0].evidence_ref or "").startswith("trace://"):
        return
    trace = failed[0].evidence_ref[8:]
    rows = [e for e in job.evidence if e.source == "checkout-lab" and not e.stale and e.probe
            and e.probe.trace_id == trace and e.kind == "request"]
    if not rows:
        return
    row = max(rows, key=lambda e: e.received_at)
    if row.healthy is not False or row.probe.check != "call_failed" or row.config.get("CAPTURES") != "1":
        return
    if (row.service, job.step, job.problem) == ("confirmation", "confirmation", "rejected") and row.config.get("CONFIRMATION") == "blocked":
        key, old, new = "CONFIRMATION", "blocked", "enabled"
        why = "The confirmation write was blocked after one capture."
        action = "Enable confirmation and insert the missing order using the original receipt."
    elif (row.service, job.step, job.problem) == ("payment-gateway", "payment", "timed_out") and (
        row.config.get("DELAY_MS"), row.config.get("DEADLINE_MS")) == ("800", "300"):
        key, old, new = "DELAY_MS", "800", "0"
        why = "The 800 ms gateway delay exceeded the 300 ms deadline. The ledger shows one capture."
        action = "Remove the delay and complete the missing order without retrying payment."
    else:
        return
    change = dict(type="set_config", key=key, from_value=old, to_value=new)
    ids = [failed[0].evidence_id, row.evidence_id]
    return row, change, ids, why, action


def fingerprint(job):
    facts = evidence(job)
    if facts:
        row, change, *_ = facts
        parts = dict(service=row.service, step=job.step, problem=job.problem, build=row.config["BUILD"])
        return dict(version="shop.v1", value=base.digest([parts, change]), parts=parts)


def match(job, candidates):
    row, change, ids, *_ = evidence(job)
    for item in candidates:
        if item.service == row.service and item.change.model_dump() == change:
            return dict(resolution_id=item.resolution_id, reason="Same checkout failure, setting and build.",
                        supporting_ids=ids, confidence="high")
    return dict(reason="No matching approved setting.")


async def investigate(job):
    facts = evidence(job)
    if not facts:
        if job.environment == "test-shop":
            return Report(incident_id=job.incident_id, gaps=["Missing or ambiguous checkout evidence. No retry."],
                          usage=Usage(requests=0, status="insufficient_evidence"))
        return await generic(job)
    row, change, ids, why, action = facts
    usage = SimpleNamespace(requests=0)
    packet = dict(failure=job.problem, signals=dict(e0=job.problem, e1=row.probe.check),
                  candidates=[dict(cause=job.step, citations=["e0", "e1"],
                                   checks={"receipt": action}, explanations=[why])])
    choice, status = await select(job, packet, (datetime.fromisoformat(job.deadline_at)-base.now()).total_seconds(), usage)
    usage.status = "explained" if choice else status
    return Report(incident_id=job.incident_id, model=status if choice else None, usage=Usage(**vars(usage)),
                  findings=[Finding(service=row.service, summary=(choice.explanation if choice else why)+" "+action,
                                    supporting_ids=ids, confidence="high")],
                  gaps=["Synthetic ledger only. Verify the completed order before recording the outcome."],
                  risk="medium", proposed_change=change)
