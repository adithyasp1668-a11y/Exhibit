"""Member 3 in-process interface for a frozen, case-scoped evidence snapshot."""

import os
from typing import Literal

from pydantic import model_validator

from . import failover
from .dna import validate, verdict
from .ranking import ranked_fields
from .models import (
    ID,
    Evidence,
    InvestigationInput,
    Record,
    Time,
    stamp,
)
from .models import Finding as SoloFinding


class Progress(Record):
    step: str
    status: str
    observed_at: Time
    evidence_ids: list[ID]


class Finding(SoloFinding):
    outcome: Literal["provisional", "inconclusive", "unavailable"]

    @model_validator(mode="after")
    def consistent(self):
        if (self.model_status != "ok") != (self.outcome == "unavailable") or (
            self.lead_id is not None
        ) != (self.outcome == "provisional"):
            raise ValueError("Inconsistent outcome")
        return self


def scope(job, rows):
    j = InvestigationInput.model_validate(
        job.model_dump() if isinstance(job, InvestigationInput) else job
    )
    items = [
        Evidence.model_validate(r.model_dump() if isinstance(r, Evidence) else r)
        for r in rows
    ]
    validate(j, items)
    if len(j.evidence_ids) != len(items) or set(j.evidence_ids) != {
        r.evidence_id for r in items
    }:
        raise ValueError("Expected exactly one frozen snapshot")
    return j, items


def translate(job, rows, raw, limits=None):
    j, items = scope(job, rows)
    f = SoloFinding.model_validate(
        raw.model_dump() if isinstance(raw, SoloFinding) else raw
    )
    if f.model_id != j.model_id or not 0 <= f.usage.calls <= j.max_calls:
        raise ValueError("Model or call budget mismatch")
    lookup = {r.evidence_id: r for r in items}
    hs = {h.hypothesis_id: h for h in f.hypotheses}
    if len(hs) != len(f.hypotheses):
        raise ValueError("Repeated hypothesis")
    refs = set(f.critical_ids)
    for h in hs.values():
        refs.update(h.supporting_ids + h.contradicting_ids)
    for cell in f.matrix + f.contradictions:
        if (
            cell.hypothesis_id not in hs
            or cell.evidence_id not in lookup
            or verdict(hs[cell.hypothesis_id], lookup[cell.evidence_id], limits or {})
            != cell.verdict
        ):
            raise ValueError("Matrix mismatch")
        refs.add(cell.evidence_id)
    for test in f.sensitivity:
        if test.omitted_evidence_id:
            refs.add(test.omitted_evidence_id)
        if test.lead_id is not None and test.lead_id not in hs:
            raise ValueError("Unknown alternative")
    if not refs <= lookup.keys():
        raise ValueError("Foreign citation")
    if (f.outcome == "supported") != (f.lead_id is not None):
        raise ValueError("Invalid lead")
    if f.lead_id is not None:
        h = hs.get(f.lead_id)
        if not h or not h.supporting_ids or h.contradicting_ids:
            raise ValueError("Unverified lead")
        marks = {r.evidence_id: verdict(h, r, limits or {}) for r in items}
        if "contradicts" in marks.values() or any(
            marks[i] != "supports" for i in h.supporting_ids
        ):
            raise ValueError("Unsupported lead")
    outcome = (
        "unavailable"
        if f.model_status != "ok"
        else "provisional"
        if f.lead_id
        else "inconclusive"
    )
    return Finding.model_validate(
        {**f.model_dump(), **ranked_fields(f, items, limits or {}), "outcome": outcome}
    )


async def investigate(job, rows, progress, *, alerts=(), limits=None):
    """Await progress(dict). The host binds events to its job and owns persistence."""
    j, items = scope(job, rows)
    allowed = set(j.evidence_ids)
    limits = dict(limits or {})
    alerts = tuple(alerts)

    async def emit(data):
        event = Progress.model_validate(data)
        if not set(event.evidence_ids) <= allowed:
            raise ValueError("Foreign progress citation")
        await progress(event.model_dump(mode="json"))

    async def report(status):
        await emit(
            dict(
                step="investigation",
                status=status,
                observed_at=stamp(),
                evidence_ids=[],
            )
        )

    await report("running")
    try:
        from . import engine

        selected = os.getenv("EXHIBIT_AI_PROVIDER", "gemini").strip().lower()
        known = selected in failover.DEFAULTS and j.model_id == failover.model(selected)
        providers = failover.order(selected) if known else [selected]
        spent = elapsed = 0
        for left, provider in reversed(list(enumerate(reversed(providers)))):
            attempt = j if provider == selected else j.model_copy(update={"model_id": failover.model(provider)})
            raw = await engine.investigate(
                attempt, items, emit, alerts=alerts, limits=limits, provider=provider, backup=left > 0
            )
            result = translate(attempt, items, raw, limits)
            # No calls means the local budget or deadline stopped it, which holds for every provider.
            if result.model_status not in ("quota_exhausted", "timeout", "unavailable") or not raw.usage.calls:
                break
            if left:
                spent += raw.usage.calls
                elapsed += raw.usage.elapsed_ms
        if spent:
            usage = result.usage
            result = result.model_copy(update={"usage": usage.model_copy(update={
                "calls": usage.calls + spent, "retries": usage.retries + spent,
                "elapsed_ms": usage.elapsed_ms + elapsed})})
    except Exception:
        await report("failed")
        raise
    await report(result.outcome)
    return result
