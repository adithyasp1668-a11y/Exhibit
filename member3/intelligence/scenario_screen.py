"""Separate local HTTP measurement adapter for Phase 11. No scenario identifiers."""

from types import SimpleNamespace

from .dna import RULES, verdict

SOURCES = {
    "probe": {"journal_ready"},
    "log": {"request_failed", "rejected_before_dispatch"},
    "trace": {"request_failed", "journal_completed_duration"},
    "configuration": {"journal_endpoint_mismatch"},
    "release": {"release_change"},
}


def evaluate(packet):
    signals = {}
    seen = set()
    for row in packet["rows"]:
        q = row["query"]
        v = row["value"]
        if row["id"] in seen or q not in SOURCES.get(row["source"], set()):
            raise ValueError("Duplicate or invalid observation")
        seen.add(row["id"])
        if q == "journal_completed_duration":
            if type(v) not in (int, float) or not 0 <= v < 1e7:
                raise ValueError("Duration")
        elif type(v) != int or v not in (0, 1):
            raise ValueError("Boolean")
        if q == "release_change":
            continue
        service = row["service"]
        target = RULES[q][2]
        if not target:
            continue
        r = SimpleNamespace(query=q, service=service, value=v, status="ok")
        h = SimpleNamespace(service=service, fault_type=target)
        mark = verdict(h, r, {service: 150})
        signals.setdefault((service, target), {}).setdefault(mark, []).append(row["id"])
    candidates = [(key, m) for key, m in signals.items() if m.get("supports")]
    if len(candidates) != 1 or candidates[0][1].get("contradicts"):
        return dict(lead=None, citations=[])
    key, marks = candidates[0]
    return dict(lead=list(key), citations=marks["supports"])
