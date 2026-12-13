"""Offline first-anomaly comparison for saved Exhibit cases. Never calls Gemini."""
import argparse
import hashlib
import json
from pathlib import Path

import yaml
from eval.evaluate import score

RULES = {"p95_latency":"latency", "restarts":"pod_crash", "memory":"oom", "cpu":"cpu_saturation"}


def inputs(case):
    # Match the recorded tool fields sent to the diagnosis stage. Exclude model notes and rankings.
    return [{"tool":t["tool"], "args":t.get("args",{}), "status":t.get("status","ok"),
             "exhibit_id":(t.get("exhibits") or [None])[0], "result":t["summary"]}
            for t in case["tool_log"] if t.get("kind","tool")=="tool"]


def rank(rows):
    guesses = []
    for row in rows:
        args = row["args"]
        if row["status"] != "ok" or not row["exhibit_id"] or row["tool"] != "get_metrics":
            continue
        kind = RULES.get(args.get("metric"))
        if kind and args.get("service") and "ANOMALY from " in row["result"]:
            guess = {"service":args["service"], "cause_type":kind}
            if guess not in guesses:
                guesses.append(guess)
    return guesses[:3]


def compare(case, truth):
    rows = inputs(case)
    guesses = rank(rows)
    digest = hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()
    return {"case":case["id"], "source":case["data_source"], "evidence_sha256":digest,
            "tool_rows":len(rows), "exhibit":score([] if case.get("inconclusive") else case["causes"],truth),
            "first_metric_anomaly":score(guesses,truth), "abstained":not guesses}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("case_json",type=Path)
    parser.add_argument("scenario_yaml",type=Path)
    args = parser.parse_args()
    case = json.loads(args.case_json.read_text(encoding="utf-8-sig"))
    scenario = yaml.safe_load(args.scenario_yaml.read_text(encoding="utf-8"))
    if case["service"] != scenario["alert"]["service"] or case["alert_name"] != scenario["expected_alert"]:
        parser.error("Alert does not match scenario")
    print(json.dumps(compare(case,scenario["ground_truth"]),indent=2))
