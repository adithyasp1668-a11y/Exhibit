"""Read a sealed comparison. No lab execution. Optional single-call EXHIBIT replay."""

import argparse
import asyncio
import hashlib
import json
import os
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv

from intelligence import InvestigationInput, investigate
from intelligence.engine import context
from intelligence.models import stamp

from .suite import assess, check, fingerprint, load, report, save


def read(root, case, expected=None):
    folder = root / case
    raw = (folder / "predictions.jsonl").read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != load(root / "digests.json")[case] or (expected and expected != digest):
        raise ValueError("Prediction digest mismatch. Keep the original files intact.")
    data = load(folder / "input.json")
    rows = check(data)
    records = [json.loads(x) for x in raw.splitlines()]
    if sorted(r["arm"] for r in records) != ["baseline", "exibit"] or any(
        r["fingerprint"] != fingerprint(data)
        or r["run_id"] != data["run_id"]
        or r["model_id"] != data["job"]["model_id"]
        for r in records
    ):
        raise ValueError("Input differs from original comparison")
    old = next(r for r in records if r["arm"] == "exibit")
    return data, rows, old, digest


async def replay(root, case, live, expected=None):
    data, rows, old, digest = read(root, case, expected)
    previous = assess(case, old, rows)
    print("Original EXHIBIT:", previous["status"], previous["decision"])
    print(
        "Original candidate count:", len(old.get("finding", {}).get("hypotheses", []))
    )
    payload = context(rows, data["alerts"], data["limits"])
    for item in json.loads(payload)["observations"]:
        print(
            item["service"],
            item.get("operation", "-"),
            item.get("http_status", "-"),
            item["query"],
            item["value"],
        )
    if not live:
        print("Verified snapshot. No Gemini calls.")
        return
    job = InvestigationInput.model_validate(data["job"])
    if (
        job.model_id != os.getenv("GEMINI_MODEL")
        or not os.getenv("GOOGLE_API_KEY")
        or not job.max_calls
    ):
        raise SystemExit("Check .env, model match and job budget")
    run = Path("runs") / ("recheck-" + str(uuid4()))
    run.mkdir(parents=True)

    async def progress(event):
        print(event["step"], event["status"])

    job = job.model_copy(
        update=dict(
            job_id=str(uuid4()),
            deadline_at=stamp(datetime.now(UTC) + timedelta(seconds=45)),
            max_calls=1,
        )
    )
    start = time.monotonic()
    result = await investigate(
        job, rows, progress, alerts=data["alerts"], limits=data["limits"]
    )
    record = dict(
        arm="exibit",
        elapsed_ms=round((time.monotonic() - start) * 1000),
        finding=result.model_dump(),
    )
    save(run / "finding.json", record["finding"])
    report(run, rows, result, None)
    current = assess(case, record, rows)
    save(
        run / "changes.json",
        dict(
            original_digest=digest,
            input_fingerprint=fingerprint(data),
            before=previous,
            after=current,
        ),
    )
    print(
        "Replay:",
        current["status"],
        current["decision"],
        current["citations"],
        "PASS" if current["passed"] else "REVIEW",
    )
    print(result.summary)
    print("Open", run / "review.html")
    return current


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("comparison", type=Path)
    parser.add_argument(
        "--case", choices=["healthy", "missing", "rejection"], default="rejection"
    )
    parser.add_argument("--digest")
    parser.add_argument("--ai", action="store_true")
    args = parser.parse_args()
    load_dotenv(Path.cwd() / ".env")
    status = asyncio.run(replay(args.comparison, args.case, args.ai, args.digest))
    if status and not status["passed"]:
        raise SystemExit(1)
