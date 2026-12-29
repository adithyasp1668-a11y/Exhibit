from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import List, Optional, Set, Tuple

from .schemas import AdversarialCheck, Cause, Claim, GeminiDiagnosisOut, GeminiTimelineOut, TimelineEntry, ToolLogEntry
from .tools.prometheus import NO_ANOMALY, canonical_metric

UNAVAILABLE_SOURCE_CAP = 0.65


def _verified(cited: List[str], known: Set[str]) -> List[str]:
    out: List[str] = []
    for ex in cited:
        if ex in known and ex not in out:
            out.append(ex)
    return out


def evidence_gap(text: str, ids: List[str], steps: List[ToolLogEntry]) -> Optional[str]:
    """Reject checkable mismatches. Passing these checks does not prove causality."""
    records = {ex: t.summary for t in steps if t.kind == "tool" and t.status == "ok" for ex in t.exhibits}
    refs = re.findall(r"\b(?:MET|TRACE|LOG|CHG|EVT|CODE)-\d+\b", text, re.I)
    if not ids or any(i not in records for i in ids) or any(i not in ids for i in refs):
        return "Missing or mismatched citation"
    if re.search(r"\b(never|not|no|without|unrelated|ruled out)\b|n['’]t\b", text, re.I):
        return "Negative claim needs human review"
    def values(s):
        return {re.sub(r"\s+", "", v.lower()) for v in re.findall(
            r"\b\d+(?:\.\d+)?\s*(?:ms\b|s\b|%|MiB\b|GiB\b|MB\b|rps\b)", s, re.I)}
    if values(text) - values(" ".join(records[i] for i in ids)):
        return "Measurement missing from cited evidence"
    return None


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


def link_timeline(items: List[GeminiTimelineOut], known_exhibits: Set[str], source: str = "gemini") -> List[TimelineEntry]:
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
            out.append(TimelineEntry(time=when.isoformat(), text=item.text.strip(), exhibits=exhibits, source=source))
    return out


# The metric that should look abnormal on a service if it really has this kind of fault.
SIGNATURE_METRIC = {"latency": "p95_latency", "oom": "memory", "cpu_saturation": "cpu", "pod_crash": "restarts"}


def run_adversarial_check(
    causes: List[Cause],
    tool_log: List[ToolLogEntry],
    alert_service: str,
) -> AdversarialCheck:
    """Look for reasons to doubt the top cause in the evidence already collected.

    "passed" means nothing collected speaks against it. It does not mean the cause is right.
    """
    if not causes:
        return AdversarialCheck(status="warning", note="No root causes were produced.")

    top = causes[0]
    doubts: List[str] = []

    if not any(c.status == "supported" for c in top.claims):
        doubts.append(f"The top cause ({top.service}) cites no verified exhibit, so treat it as a hypothesis.")

    signature = SIGNATURE_METRIC.get(top.cause_type)
    readings = [
        t
        for t in tool_log
        if t.tool == "get_metrics"
        and t.exhibits
        and t.args.get("service") == top.service
        and signature is not None
        and canonical_metric(str(t.args.get("metric"))) == signature
    ]
    if readings and all(NO_ANOMALY in t.summary for t in readings):
        cited = ", ".join(ex for t in readings for ex in t.exhibits)
        doubts.append(f"{top.service} is blamed for {top.cause_type}, but its own {signature} metric looks normal ({cited}).")

    down = list(dict.fromkeys(t.tool for t in tool_log if t.status == "unavailable"))
    if down:
        doubts.append(f"No data came back from {', '.join(down)}, so a cause elsewhere cannot be ruled out.")

    queried_downstream = {
        str(entry.args.get("service"))
        for entry in tool_log
        if entry.args.get("service") and entry.args.get("service") != alert_service
    }
    if top.service == alert_service and top.cause_type == "latency" and queried_downstream:
        doubts.append(
            f"The top cause blames the alerting service '{alert_service}' for latency while downstream "
            f"services ({', '.join(sorted(queried_downstream)[:3])}) were also inspected. Check the trace spans."
        )

    if doubts:
        return AdversarialCheck(status="warning", note=" ".join(doubts))
    return AdversarialCheck(status="passed", note=f"Nothing in the collected evidence speaks against {top.service} ({top.cause_type}).")
