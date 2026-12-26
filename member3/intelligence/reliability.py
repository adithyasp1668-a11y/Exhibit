"""Optional read-only filter for frozen evidence. No truth labels or executor."""

from . import engine
from .dna import RULES, validate, verdict
from .models import Hypothesis


def screen(job, rows, limits):
    validate(job, rows)
    if set(job.evidence_ids) != {r.evidence_id for r in rows}:
        raise ValueError("Unscoped snapshot")
    if any(
        s not in {r.service for r in rows}
        or type(t) not in (float, int)
        or not 0 < t < 1e7
        for s, t in limits.items()
    ):
        raise ValueError("Invalid threshold")
    signals = []
    for service, fault in sorted(
        {(r.service, RULES[r.query][2]) for r in rows if RULES[r.query][2]}
    ):
        h = Hypothesis(
            hypothesis_id="candidate",
            service=service,
            fault_type=fault,
            rationale="Predicate check",
            supporting_ids=[],
            contradicting_ids=[],
            uncertainty="Pending",
        )
        marks = {r.evidence_id: verdict(h, r, limits) for r in rows}
        supports = [i for i, v in marks.items() if v == "supports"]
        conflicts = [i for i, v in marks.items() if v == "contradicts"]
        if supports:
            signals.append(
                dict(
                    service=service,
                    fault_type=fault,
                    supports=supports,
                    conflicts=conflicts,
                )
            )
    symptoms = [
        r.evidence_id
        for r in rows
        if r.status == "ok"
        and r.query
        in {"request_failed", "rpc_error", "log_error", "errors", "restarts"}
        and r.value > 0
    ]
    gaps = [
        r.evidence_id
        for r in rows
        if r.status != "ok" or (r.unit == "ms" and r.service not in limits)
    ]
    reason = "insufficient_evidence"
    if any(s["conflicts"] for s in signals):
        reason = "conflicting_evidence"
    elif len(signals) > 1:
        reason = "multiple_explanations"
    elif signals:
        reason = "eligible"
    elif symptoms:
        reason = "symptoms_only"
    elif rows and not gaps:
        reason = "no_direct_fault"
    return dict(reason=reason, signals=signals, symptoms=symptoms, gaps=gaps)


async def investigate_frozen(job, rows, progress, *, limits=None, alerts=()):
    """A separate decision envelope. Only the embedded finding uses the M2 schema."""
    limits = limits or {}
    report = screen(job, rows, limits)
    await progress(
        dict(
            step="evidence_screen",
            status="completed",
            observed_at=engine.stamp(),
            evidence_ids=list(job.evidence_ids),
        )
    )
    result = dict(
        screen=report, decision="abstain", model_status="skipped", finding=None
    )
    if report["reason"] != "eligible":
        return result
    finding = await engine.investigate(
        job, rows, progress, limits=limits, alerts=alerts
    )
    result.update(
        model_status=finding.model_status, finding=finding.model_dump(mode="json")
    )
    if finding.model_status != "ok":
        result["decision"] = "error"
    elif finding.lead_id:
        signal = report["signals"][0]
        lead = next(
            (h for h in finding.hypotheses if h.hypothesis_id == finding.lead_id), None
        )
        if (
            lead
            and (lead.service, lead.fault_type)
            == (signal["service"], signal["fault_type"])
            and lead.supporting_ids
            and set(lead.supporting_ids) <= set(signal["supports"])
            and not lead.contradicting_ids
        ):
            result["decision"] = "supported"
        else:
            result.update(decision="review", finding=None)
    return result
