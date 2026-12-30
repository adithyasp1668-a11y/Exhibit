"""Usage statistics and local settings. This CLI never calls Gemini."""

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import median
from uuid import uuid4

from intelligence import quota

from .phase4 import collect


def metrics(entries):
    findings = [e["finding"] for e in entries if e["finding"]]
    usage = [f["usage"] for f in findings]
    counts = Counter(f["model_status"] for f in findings)
    if len(entries) > len(findings):
        counts["missing_finding"] = len(entries) - len(findings)
    result = dict(
        attempts=len(entries),
        statuses=dict(counts),
        calls=sum(u["calls"] for u in usage),
        retries=sum(u["retries"] for u in usage),
        cost=None,
    )
    durations = [u["elapsed_ms"] for u in usage]
    result["median_ms"] = median(durations) if durations else None
    for key in ("input_tokens", "output_tokens"):
        values = [u[key] for u in usage if u[key] is not None]
        result[key] = sum(values) if values else None
        result["unknown_" + key] = len(entries) - len(values)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument(
        "--set",
        nargs=2,
        type=int,
        metavar=("RPM", "DAY"),
        help="Rolling request caps per minute and 24 hours",
    )
    actions.add_argument(
        "--demo-minutes",
        type=int,
        help="Release 25 percent reserve temporarily. Zero restores normal mode.",
    )
    actions.add_argument("--status", action="store_true")
    args = parser.parse_args()
    if args.set:
        quota.configure(*args.set)
    if args.demo_minutes is not None:
        quota.demo(args.demo_minutes)
    s = quota.status()
    print("Local ledger only. No Gemini calls.")
    if not s["daily"]:
        print("Tracking only. Request caps are not configured.")
    else:
        print(
            "Remaining per minute:",
            s["minute_left"],
            "| remaining in current 24h budget:",
            s["day_left"],
            "| demo allocation:",
            s["reserve"],
        )
    print(
        "Requests since installation in last 24h:",
        s["day_used"],
        "| demo seconds:",
        s["demo_seconds"],
        "| cooldown seconds:",
        s["cooldown_seconds"],
    )
    if args.set or args.status or args.demo_minutes is not None:
        return
    cases, skipped = collect(Path("runs"))
    groups = {}
    for case in cases:
        model = (case["finding"] or {}).get("model_id", "unknown")
        key = " / ".join([model, case["arm"], case["kind"]])
        groups.setdefault(key, []).append(case)
    total = metrics(cases)
    output = dict(
        local=s,
        history=total,
        skipped=len(skipped),
        groups={k: metrics(v) for k, v in groups.items()},
    )
    print("Historical attempts:", len(cases), "| skipped:", len(skipped))
    print(
        "Recorded calls:",
        total["calls"],
        "| retries:",
        total["retries"],
        "| median elapsed ms:",
        total["median_ms"],
    )
    print("Model status counts:", total["statuses"])
    for key in ["input_tokens", "output_tokens"]:
        print(
            key, "reported:", total[key], "| unknown attempts:", total["unknown_" + key]
        )
    print("Cost unknown. Historical calls are separate from the local ledger.")
    path = Path("runs") / ("usage-" + str(uuid4()) + ".json")
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(output, indent=2))
    print("Report:", path)


if __name__ == "__main__":
    try:
        main()
    except (quota.BudgetError, ValueError) as error:
        raise SystemExit(str(error)) from None
