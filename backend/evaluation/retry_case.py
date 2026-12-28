"""One model request against a retained Phase 3 snapshot. No lab actions."""

import argparse
import asyncio
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv

from intelligence import InvestigationInput, investigate
from intelligence.models import stamp

from .phase3 import TARGETS, grade
from .suite import check, fingerprint, load, report, save


async def replay(folder, scenario, live):
    data = load(folder / "input.json")
    if load(folder / "capture_status.json").get("valid") is not True:
        raise ValueError("Invalid capture")
    rows = check(data)
    if scenario != "ambiguous" and load(folder / "bundle.json") != data:
        raise ValueError("Retained copies disagree")
    job = InvestigationInput.model_validate(data["job"])
    if (folder / "finding.json").exists():
        print("Original model status:", load(folder / "finding.json")["model_status"])
    for r in rows:
        if r.query == "journal_completed_duration":
            print(r.service, r.value, "ms / limit", data["limits"].get(r.service), "ms")
    if not live:
        print("Evidence checked. No Gemini request.")
        return True
    if (
        not os.getenv("GOOGLE_API_KEY")
        or job.model_id != os.getenv("GEMINI_MODEL")
        or not job.max_calls
    ):
        raise SystemExit("Check private .env, model and quota settings.")
    dest = folder.parent / ("retry-" + str(uuid4()))
    dest.mkdir()

    async def progress(event):
        print(event["step"], event["status"])

    job = job.model_copy(
        update={
            "job_id": str(uuid4()),
            "max_calls": 1,
            "deadline_at": stamp(datetime.now(UTC) + timedelta(seconds=45)),
        }
    )
    result = await investigate(
        job, rows, progress, alerts=data["alerts"], limits=data["limits"]
    )
    save(dest / "finding.json", result.model_dump())
    score = grade(result, rows, data["limits"], TARGETS[scenario])
    save(
        dest / "attempt.json",
        dict(
            original=folder.name,
            input_fingerprint=fingerprint(data),
            scenario=scenario,
            score=score,
        ),
    )
    report(dest, rows, result, None)
    print("Replay", score, result.model_status, result.summary)
    print("Open", dest / "review.html")
    return score == "PASS"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("scenario", choices=TARGETS)
    parser.add_argument("--ai", action="store_true")
    args = parser.parse_args()
    load_dotenv(Path.cwd() / ".env")
    if not asyncio.run(replay(args.folder, args.scenario, args.ai)):
        raise SystemExit(1)
