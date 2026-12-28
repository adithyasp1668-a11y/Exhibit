"""Advisory historical similarity. No outcomes, labels or model calls."""

from dataclasses import dataclass
from .reliability import screen
from .trace_paths import trace_paths


@dataclass(frozen=True)
class Signature:
    incident: str
    first: str
    last: str
    traces: frozenset[str]
    dependencies: frozenset[str]
    errors: frozenset[str]
    patterns: frozenset[str]


def signature(job, rows, limits, parents=None):
    report = screen(job, rows, limits)
    valid = [r for r in rows if r.status == "ok"]
    if not valid:
        return None
    edges = set()
    if parents is not None:
        nodes = trace_paths(job, rows, limits, parents)["nodes"]
        services = {(n["trace_id"], n["span_id"]): n["service"] for n in nodes}
        for n in nodes:
            if n["parent_span_id"]:
                caller = services[n["trace_id"], n["parent_span_id"]]
                edges.add(caller + " -> " + n["service"])
    errors = frozenset(
        r.service + "/" + r.query for r in valid if r.evidence_id in report["symptoms"]
    )
    patterns = frozenset(
        s["service"] + "/" + s["fault_type"]
        for s in report["signals"]
        if not s["conflicts"]
    )
    return Signature(
        job.incident_id,
        min(r.observed_at for r in valid),
        max(r.observed_at for r in valid),
        frozenset(r.trace_id for r in valid if r.trace_id),
        frozenset(edges),
        errors,
        patterns,
    )


def matches(current, archive, limit=3):
    """Weighted Jaccard over observed dimensions. Scores are not probabilities."""
    if current is None:
        return []
    results = {}
    for old in archive:
        if (
            old is None
            or old.incident == current.incident
            or old.last >= current.first
            or old.traces & current.traces
        ):
            continue
        shared = {}
        total = score = 0
        for field, weight in (("dependencies", 2), ("errors", 3), ("patterns", 5)):
            a, b = getattr(current, field), getattr(old, field)
            shared[field] = sorted(a & b)
            if a | b:
                total += weight
                score += weight * len(a & b) / len(a | b)
        if not shared["errors"] and not shared["patterns"]:
            continue
        record = dict(
            incident=old.incident,
            similarity=round(score / total, 4),
            shared=shared,
            pattern_differences=sorted(current.patterns ^ old.patterns),
        )
        if (
            old.incident not in results
            or results[old.incident]["similarity"] < record["similarity"]
        ):
            results[old.incident] = record
    return sorted(results.values(), key=lambda r: (-r["similarity"], r["incident"]))[
        :limit
    ]
