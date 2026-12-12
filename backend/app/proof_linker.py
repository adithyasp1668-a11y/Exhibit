from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional, Set, Tuple

from .schemas import AdversarialCheck, Cause, Claim, GeminiDiagnosisOut, GeminiTimelineOut, TimelineEntry, ToolLogEntry

UNAVAILABLE_SOURCE_CAP = 0.65


def _verified(cited: List[str], known: Set[str]) -> List[str]:
    out: List[str] = []
    for ex in cited:
        if ex in known and ex not in out:
            out.append(ex)
    return out


def link_proofs(
    diagnosis: GeminiDiagnosisOut,
    known_exhibits: Set[str],
    unavailable_sources: List[str],
) -> Tuple[List[Cause], List[str]]:
    """
    Validate every exhibit ID cited by Gemini.
    - Drop citations that do not exist in `known_exhibits`.
    - Label claims with >=1 verified exhibit as 'supported', others as 'hypothesis'.
    - Cap confidence at 0.65 if any telemetry source was unavailable.
    """
    confidence_cap = UNAVAILABLE_SOURCE_CAP if unavailable_sources else 1.0
    linked_causes: List[Cause] = []

    for rank, c in enumerate(sorted(diagnosis.causes, key=lambda x: x.rank)[:3], start=1):
        linked_claims: List[Claim] = []
        for cl in c.claims:
            verified = _verified(cl.exhibits, known_exhibits)
            status = "supported" if verified else "hypothesis"
            linked_claims.append(
                Claim(text=cl.text, exhibits=verified, status=status)
            )
        conf = round(min(max(float(c.confidence), 0.0), confidence_cap), 2)
        linked_causes.append(
            Cause(
                rank=rank,
                service=c.service,
                cause_type=c.cause_type,
                summary=c.summary,
                confidence=conf,
                claims=linked_claims,
            )
        )

    unknowns = list(diagnosis.unknowns)
    for src in unavailable_sources:
        note = f"Telemetry source unavailable during investigation: {src}"
        if note not in unknowns:
            unknowns.append(note)

    return linked_causes, unknowns


def proof_gap(causes: List[Cause], threshold: float) -> Optional[str]:
    """Why the top cause is not proven yet, or None if it is good enough to show a reviewer."""
    if not causes:
        return "No cause was named."
    top = causes[0]
    if not any(c.status == "supported" for c in top.claims):
        return f"The top cause ({top.service}, {top.cause_type}) cites no verified exhibit."
    if top.confidence < threshold:
        return f"Confidence in {top.service} ({top.cause_type}) is {top.confidence:.2f}, below the {threshold:.2f} threshold."
    return None


def link_timeline(items: List[GeminiTimelineOut], known_exhibits: Set[str]) -> List[TimelineEntry]:
    """Keep timeline events that have a real time and at least one verified exhibit."""
    out: List[TimelineEntry] = []
    for item in items:
        exhibits = _verified(item.exhibits, known_exhibits)
        try:
            when = datetime.fromisoformat(item.time.strip().replace("Z", "+00:00"))
        except ValueError:
            continue
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        if exhibits and item.text.strip():
            out.append(TimelineEntry(time=when.isoformat(), text=item.text.strip(), exhibits=exhibits, source="gemini"))
    return out


def run_adversarial_check(
    causes: List[Cause],
    tool_log: List[ToolLogEntry],
    alert_service: str,
) -> AdversarialCheck:
    """Pressure-test the top cause against gathered evidence to catch upstream-cascade false positives."""
    if not causes:
        return AdversarialCheck(status="warning", note="No root causes were produced.")

    top = causes[0]
    supported_count = sum(1 for c in top.claims if c.status == "supported")
    if supported_count == 0:
        return AdversarialCheck(
            status="warning",
            note=f"Top cause ({top.service}) has 0 verified exhibits; treat as a hypothesis.",
        )

    queried_downstream = {
        str(entry.args.get("service"))
        for entry in tool_log
        if entry.args.get("service") and entry.args.get("service") != alert_service
    }
    if top.service == alert_service and top.cause_type == "latency" and queried_downstream:
        return AdversarialCheck(
            status="warning",
            note=(
                f"Top cause blames alerting service '{alert_service}' for latency while downstream "
                f"services ({', '.join(sorted(queried_downstream)[:3])}) were also inspected — check trace spans."
            ),
        )

    return AdversarialCheck(
        status="verified",
        note=f"Adversarial check passed: {top.service} ({top.cause_type}) is backed by {supported_count} verified exhibit(s).",
    )
