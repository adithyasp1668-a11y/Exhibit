"""Evidence-based review order at the public handoff. Never elect a new lead."""

from .dna import RULES, analyze


def ranked_fields(f, rows, limits):
    if not f.hypotheses:
        return {}
    if len(f.hypotheses) > 3:
        raise ValueError("Too many hypotheses")
    lead, _, matrix, checks = analyze(f.hypotheses, rows, limits)
    if f.lead_id and f.lead_id != lead:
        raise ValueError("Unresolved competing causes")
    lookup = {r.evidence_id: r for r in rows}
    gaps = list(f.missing_checks)
    requested = list(checks)
    ranked = []
    for h in f.hypotheses:
        cells = [c for c in matrix if c.hypothesis_id == h.hypothesis_id]
        yes = [c for c in cells if c.verdict == "supports"]
        no = [c for c in cells if c.verdict == "contradicts"]
        sources = {lookup[c.evidence_id].source for c in yes}
        conflicts = {lookup[c.evidence_id].source for c in no}

        def describe(group):
            return (
                ", ".join(
                    f"{lookup[c.evidence_id].source} {c.predicate}" for c in group[:3]
                )
                or "none"
            )

        reasons = []
        if no:
            reasons.append(
                "Resolve conflicting observations before accepting this cause"
            )
        if not yes:
            reasons.append("No direct support")
            if h.fault_type == "latency" and h.service not in limits:
                gaps.append(h.service + "/latency_threshold")
                reasons.append("Missing service latency threshold")
            for query, (_, _, target, _, _) in RULES.items():
                if (
                    target != h.fault_type
                    or query.startswith("journal_")
                    or query == "rejected_before_dispatch"
                ):
                    continue
                if target == "operation_rejected" and h.service != "shippingservice":
                    continue
                if not any(
                    r.service == h.service and r.query == query and r.status == "ok"
                    for r in rows
                ):
                    requested.append(h.service + "/" + query)
        if yes and not no:
            reasons.append(
                "Operator review required"
                if f.lead_id == h.hypothesis_id
                else "No unique verified lead"
            )
        # Stable sort preserves proposal order for equivalent evidence.
        key = (2 if no else 0 if yes else 1, len(conflicts), -len(sources))
        ranked.append(
            (
                key,
                h.model_copy(
                    update=dict(
                        supporting_ids=[c.evidence_id for c in yes],
                        contradicting_ids=[c.evidence_id for c in no],
                        rationale=f"Support (source count {len(sources)}) — {describe(yes)}. Contradictions — {describe(no)}.",
                        uncertainty=". ".join(reasons),
                    )
                ),
            )
        )
    return dict(
        hypotheses=[h for _, h in sorted(ranked, key=lambda pair: pair[0])],
        matrix=matrix,
        contradictions=[c for c in matrix if c.verdict == "contradicts"],
        missing_checks=list(dict.fromkeys(gaps + requested)),
        next_check=f.next_check or next(iter(requested), None),
    )
