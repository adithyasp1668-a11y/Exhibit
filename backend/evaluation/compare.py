"""Compare three recorded methods on identical packets without rerunning models."""

import argparse
from pathlib import Path
from statistics import median
from uuid import uuid4
from intelligence.dna import verdict
from intelligence.models import Proposal
from .phase3 import TARGETS
from .phase7 import grade
from .phase7b import load, save, check, read_pair, digest
from .phase7c import recorded


def holmes(entry, rows, limits):
    status = entry["status"]
    if status not in {"ok", "timeout", "error", "invalid_output"}:
        raise ValueError("Invalid Holmes status")
    answer = Proposal.model_validate(entry["answer"]) if status == "ok" else None
    if answer and (answer.checks or answer.unknown == bool(answer.candidates)):
        raise ValueError("Inconsistent response")
    lead = answer.candidates[0] if answer and answer.candidates else None
    usage = entry.get("usage", {})
    by_id = {r.evidence_id: r for r in rows}
    supported = (
        all(
            i in by_id and verdict(lead, by_id[i], limits) == "supports"
            for i in lead.citations
        )
        if lead
        else None
    )
    return dict(
        status=status,
        decision=f"{lead.service} / {lead.fault_type}"
        if lead
        else "Abstained"
        if answer
        else "No decision",
        supported=supported,
        wall_ms=entry["elapsed_ms"],
        input_tokens=usage.get("input_tokens"),
        output_tokens=usage.get("output_tokens"),
        calls=usage.get("steps"),
        retries=usage.get("rate_limit_retries"),
    )


def summarize(records):
    faults = [r for r in records if r["expected"] != "Abstain"]
    known = [
        r
        for r in records
        if r["input_tokens"] is not None and r["output_tokens"] is not None
    ]
    for r in known:
        if any(
            type(r[k]) != int or r[k] < 0 for k in ("input_tokens", "output_tokens")
        ):
            raise ValueError("Invalid usage")
    return dict(
        attempts=len(records),
        faults=len(faults),
        top1=sum(r["decision"] == r["expected"] for r in faults),
        checks=sum(r["passed"] for r in records),
        incorrect_diagnoses=sum(r["incorrect"] for r in records),
        fault_abstentions=sum(r["decision"] == "Abstained" for r in faults),
        unsupported=sum(r["supported"] is False for r in records),
        errors=sum(r["status"] != "ok" for r in records),
        median_wall_ms=median(r["wall_ms"] for r in records),
        known_tokens=sum(r["input_tokens"] + r["output_tokens"] for r in known)
        if known
        else None,
        unknown_usage=len(records) - len(known),
        one_call_recorded=sum(r["calls"] == 1 for r in records),
    )


def compare(root):
    plan, items, _, responses, images, _ = recorded(root)
    if set(responses) != set(items):
        raise ValueError("Complete all Holmes attempts first")
    truth = load(root / "operator.json")
    labels = truth["labels"]
    if (
        truth["failed"]
        or set(labels) != set(items)
        or sorted(labels.values()) != sorted(TARGETS)
    ):
        raise ValueError("Scenario coverage mismatch")
    arms = {"baseline": [], "exibit": [], "holmes": []}
    for key, (folder, data) in items.items():
        rows = check(data)
        name = labels[key]
        target = TARGETS[name]
        expected = " / ".join(target) if target else "Abstain"
        entries = {"holmes": holmes(responses[key], rows, data["limits"])}
        for r in read_pair(folder, data):
            result = grade(
                dict(
                    run=key,
                    arm=r["arm"],
                    kind="saved",
                    finding=r.get("finding"),
                    limits=data["limits"],
                ),
                name,
                rows,
            )
            entries[r["arm"]] = dict(
                wall_ms=r["elapsed_ms"],
                **{
                    k: result[k]
                    for k in (
                        "status",
                        "decision",
                        "supported",
                        "input_tokens",
                        "output_tokens",
                        "calls",
                        "retries",
                    )
                },
            )
        for method, r in entries.items():
            decided = r["status"] == "ok" and r["decision"] != "Abstained"
            correct = (
                r["decision"] == expected if target else r["decision"] == "Abstained"
            )
            arms[method].append(
                dict(
                    **r,
                    run=key,
                    case=name,
                    expected=expected,
                    incorrect=decided and not correct,
                    passed=r["status"] == "ok"
                    and correct
                    and (not target or r["supported"] is True),
                )
            )
    return dict(
        model=plan["model"],
        plan=digest(root / "plan.json"),
        holmes_image=next(iter(images)),
        conditions="Same frozen packets, single-turn budget. Holmes runs later with its own prompt and cold Docker startup. Token conventions can differ. Existing results only.",
        summary={k: summarize(v) for k, v in arms.items()},
        attempts=arms,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    root = parser.parse_args().batch
    report = compare(root)
    out = root / ("three-way-" + uuid4().hex + ".json")
    save(out, report)
    for name, metrics in report["summary"].items():
        print(name, metrics)
    print(report["conditions"], out)
