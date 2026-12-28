"""Operator-only scoring AFTER M2 seals all run files. No model or lab access."""

import hashlib
import json
import statistics
import sys
from pathlib import Path


def score(truth, files):
    results = {}
    seen = set()
    for file in files:
        raw = Path(file).read_bytes()
        lines = [json.loads(x) for x in raw.splitlines()]
        if (
            len(lines) != 2
            or len({(x["run_id"], x["model_id"], x["fingerprint"]) for x in lines}) != 1
            or {x["arm"] for x in lines} != {"exibit", "baseline"}
        ):
            raise ValueError("unmatched trial")
        for x in lines:
            k = x["run_id"]
            t = truth[k]
            if hashlib.sha256(raw).hexdigest() != t["digest"] or (k, x["arm"]) in seen:
                raise ValueError("seal or duplicate")
            seen.add((k, x["arm"]))
            group = t["group"]
            f = x.get("finding", {})
            guesses = {
                h["hypothesis_id"]: [h["service"], h["fault_type"]]
                for h in f.get("hypotheses", [])
            }
            lead = guesses.get(f.get("lead_id"))
            ok = f.get("model_status") == "ok"
            correct = ok and (
                lead is None if group == "control" else lead == t["expected"]
            )
            trial = dict(
                run_id=k,
                model=x["model_id"],
                elapsed_ms=x["elapsed_ms"],
                usage=f.get("usage"),
                status=f.get("model_status", x.get("error")),
                abstain=ok and lead is None,
                top1=correct if group != "failed" else None,
                top3=t.get("expected") in list(guesses.values())[:3]
                if group in ("fault", "ablation")
                else None,
                review=t.get("reviews", {}).get(x["arm"]),
                operations=t.get("operations"),
            )
            results.setdefault(group + "/" + x["arm"], []).append(trial)
    if set(truth) != {k for k, _ in seen}:
        raise ValueError("missing attempt")
    for key, trials in results.items():
        summary = dict(
            n=len(trials),
            trials=trials,
            median_ms=statistics.median(t["elapsed_ms"] for t in trials),
        )
        for metric in ["top1", "top3", "abstain"]:
            values = [t[metric] for t in trials if t[metric] is not None]
            summary[metric] = sum(values) / len(values) if values else None
        times = [t["elapsed_ms"] for t in trials if t["top1"]]
        summary["median_correct_ms"] = statistics.median(times) if times else None
        results[key] = summary
    return results


if __name__ == "__main__":
    print(
        json.dumps(
            score(json.loads(Path(sys.argv[1]).read_text()), sys.argv[2:]), indent=2
        )
    )
