"""Run from the repository root with python -m eval.replay_archive. Requires Git history."""
import json
import subprocess
from pathlib import Path

import yaml

from eval.offline_compare import compare

REV = "9f0eff5"
RUN = "20261212-164455"


def git(*args):
    return subprocess.check_output(["git", "-c", f"safe.directory={Path.cwd().as_posix()}", *args]).decode()


def replay():
    paths = git("ls-tree", "-r", "--name-only", REV, "faults/scenarios").splitlines()
    rows = []
    for path in sorted(paths):
        scenario = yaml.safe_load(git("show", f"{REV}:{path}"))
        sid = scenario["id"]
        case = json.loads(git("show", f"{REV}:eval/results/{RUN}/runs/{sid}-1-exhibit.json"))
        if (case["service"], case["alert_name"], case["data_source"]) != (
            scenario["alert"]["service"], scenario["expected_alert"], "simulated"
        ) or case.get("error"):
            raise ValueError(f"Unexpected recording for {sid}")
        truth = scenario["ground_truth"]
        result = compare(case, truth)
        rows.append(dict(id=sid, name=scenario["name"], expected=truth["service"]+":"+truth["cause_type"],
                         digest=result["evidence_sha256"], tools=result["tool_rows"],
                         exhibit=result["exhibit"], rule=result["first_metric_anomaly"]))
    if [row["id"] for row in rows] != [f"S{i:02}" for i in range(1, 13)]:
        raise ValueError("Incomplete scenario set")
    return dict(revision=REV, run=RUN, rows=rows)


if __name__ == "__main__":
    output = Path("frontend/src/lib/archiveReplay.json")
    output.write_text(json.dumps(replay(), indent=2)+"\n", encoding="utf-8")
