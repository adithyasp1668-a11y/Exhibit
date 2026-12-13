"""Build a local review sheet from saved Exhibit case JSON or score a completed sheet."""
import argparse
import csv
import json
from pathlib import Path

FIELDS = ["case", "rank", "claim_number", "claim", "citations", "evidence_summary",
          "verdict", "reason"]


def rows(case):
    evidence = {key: step["summary"] for step in case["tool_log"]
                if step.get("status", "ok") == "ok" for key in step.get("exhibits", [])}
    for cause in case["causes"]:
        for index, claim in enumerate(cause["claims"], 1):
            ids = claim["exhibits"]
            yield [case["id"], cause["rank"], index, claim["text"], ", ".join(ids),
                   " | ".join(f"{key} {evidence.get(key) or '[missing evidence]'}" for key in ids), "", ""]


def safe(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("sheet", type=Path)
    parser.add_argument("cases", type=Path, nargs="*")
    parser.add_argument("--score", action="store_true")
    args = parser.parse_args()
    if args.score:
        with args.sheet.open(encoding="utf-8-sig", newline="") as stream:
            records = list(csv.DictReader(stream))
        if not records:
            parser.error("No claims to score")
        for row in records:
            if row["verdict"] not in {"supported", "contradicted", "insufficient"} or not row["reason"].strip():
                parser.error("Every claim needs a verdict and reason")
            if row["verdict"] == "supported" and (
                not row["citations"].strip() or not row["evidence_summary"].strip()
                or "[missing evidence]" in row["evidence_summary"]
            ):
                parser.error("A supported claim needs evidence")
        hits = sum(r["verdict"] == "supported" for r in records)
        print(f"Reviewed support {hits}/{len(records)} = {hits/len(records):.2%}")
    else:
        args.sheet.parent.mkdir(parents=True, exist_ok=True)
        with args.sheet.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(FIELDS)
            for path in args.cases:
                for row in rows(json.loads(path.read_text(encoding="utf-8-sig"))):
                    writer.writerow(map(safe, row))
