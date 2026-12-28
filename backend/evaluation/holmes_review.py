"""Offline scoring of independently recorded HolmesGPT responses."""

import sys
from pathlib import Path
from uuid import uuid4

from intelligence.dna import verdict
from intelligence.models import Proposal

from .phase7b import check, digest, inputs, load, read_pair, save


def review(root, path):
    from .phase3 import TARGETS

    plan, items = inputs(root)
    raw = load(path)
    for field in ("version", "model", "access", "budget", "differences"):
        if not isinstance(raw.get(field), str) or not raw[field].strip():
            raise ValueError("Missing comparator metadata: " + field)
    if set(raw["responses"]) != set(items):
        raise ValueError("Record all attempts, including failures")
    if any(read_pair(folder, data) is None for folder, data in items.values()):
        raise ValueError("Complete both primary arms first")
    if digest(root / "operator.json") != plan["operator_digest"]:
        raise ValueError("Changed labels")
    labels = load(root / "operator.json")["labels"]
    records = []
    for key, (_, data) in items.items():
        entry = raw["responses"][key]
        if entry["packet_digest"] != plan["inputs"][key]["packet"]:
            raise ValueError("Packet mismatch")
        status = entry["status"]
        if status not in ("ok", "error", "timeout", "invalid_output"):
            raise ValueError("Unknown status")
        target = TARGETS[labels[key]]
        rows = {r.evidence_id: r for r in check(data)}
        p = Proposal.model_validate(entry["answer"]) if status == "ok" else None
        h = p.candidates[0] if p and p.candidates and not p.unknown else None
        supported = bool(
            h
            and all(
                i in rows and verdict(h, rows[i], data["limits"]) == "supports"
                for i in h.citations
            )
        )
        hit = bool(h and (h.service, h.fault_type) == target)
        passed = hit and supported if target else bool(p and p.unknown)
        records.append(
            dict(
                run=key,
                status=status,
                case=labels[key],
                top1=hit if target else None,
                passed=passed,
                supported=supported if h else None,
                elapsed_ms=entry.get("elapsed_ms"),
            )
        )
    out = root / ("external-" + uuid4().hex + ".json")
    save(
        out,
        dict(
            comparator="HolmesGPT",
            source_digest=digest(path),
            metadata={
                k: raw[k]
                for k in ("version", "model", "access", "budget", "differences")
            },
            trials=records,
        ),
    )
    print(
        "Separate external checks:",
        sum(r["passed"] for r in records),
        "/ 7. Report:",
        out,
    )
    return out


if __name__ == "__main__":
    review(Path(sys.argv[1]), Path(sys.argv[2]))
