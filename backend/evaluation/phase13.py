"""Offline contract verification. Reuses sealed EXHIBIT findings without inference."""

import argparse
import asyncio
from collections import Counter
from pathlib import Path
from uuid import uuid4

from intelligence.handoff import (
    Evidence,
    Finding,
    InvestigationInput,
    Progress,
    investigate,
    translate,
)

from .phase7b import digest, inputs, read_pair, save


async def audit(root):
    plan, items = inputs(root)
    counts = Counter()
    records = []
    for key, (folder, data) in items.items():
        pair = read_pair(folder, data)
        if not pair:
            raise ValueError("Missing original pair")
        rec = next(r for r in pair if r["arm"] == "exibit")
        f = translate(data["job"], data["rows"], rec["finding"], data["limits"])
        counts[f.outcome] += 1
        print(key[:8], f.model_status, "->", f.outcome)
        records.append(dict(run=key, finding=f.model_dump(mode="json")))
    events = []

    async def emit(event):
        events.append(event)

    result = await investigate(
        {**data["job"], "max_calls": 0},
        data["rows"],
        emit,
        alerts=data["alerts"],
        limits=data["limits"],
    )
    if (
        result.usage.calls
        or result.outcome != "unavailable"
        or [e["status"] for e in events] != ["running", "unavailable"]
    ):
        raise ValueError("Callback check failed")
    out = root / ("phase13-" + uuid4().hex)
    out.mkdir()
    save(
        out / "audit.json",
        dict(
            plan=digest(root / "plan.json"),
            counts=dict(counts),
            historical=records,
            offline_callback_check=events,
        ),
    )
    for cls in [InvestigationInput, Evidence, Finding, Progress]:
        save(out / (cls.__name__ + ".schema.json"), cls.model_json_schema())
    print(dict(counts))
    print("Offline callback passed. No new Gemini calls. Report", out / "audit.json")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("batch", type=Path)
    asyncio.run(audit(parser.parse_args().batch))
