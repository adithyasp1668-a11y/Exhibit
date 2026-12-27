"""No truth-file arguments or imports. Run separately from scoring."""

import asyncio
import hashlib
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID

from intelligence.engine import context, run
from intelligence.models import Evidence, InvestigationInput, stamp


async def quiet(event):
    pass


async def predict(bundle, out):
    data = json.loads(Path(bundle).read_text())
    run_id = str(UUID(data["run_id"]))
    job = InvestigationInput.model_validate(data["job"])
    rows = [Evidence.model_validate(x) for x in data["rows"]]
    if set(job.evidence_ids) != {r.evidence_id for r in rows}:
        raise ValueError("snapshot not frozen")
    alerts = data["alerts"]
    limits = data.get("limits", {})
    payload = context(rows, alerts, limits)
    fingerprint = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    with open(out, "x") as f:
        for name in (
            ["baseline", "exibit"] if UUID(run_id).int % 2 else ["exibit", "baseline"]
        ):
            start = time.monotonic()
            record = dict(
                run_id=run_id,
                arm=name,
                fingerprint=fingerprint,
                model_id=job.model_id,
                context_chars=len(payload),
                started_at=stamp(),
            )
            scoped = job.model_copy(
                update=dict(
                    deadline_at=stamp(
                        datetime.now(timezone.utc) + timedelta(seconds=45)
                    ),
                    max_calls=min(job.max_calls, 1),
                )
            )
            try:
                finding = await run(
                    scoped,
                    rows,
                    quiet,
                    alerts=alerts,
                    limits=limits,
                    baseline=name == "baseline",
                )
                record["finding"] = finding.model_dump()
            except Exception as e:
                record["error"] = type(e).__name__
            record.update(
                sealed_at=stamp(), elapsed_ms=round(1000 * (time.monotonic() - start))
            )
            f.write(json.dumps(record) + "\n")
            f.flush()
    print(
        "Retain this prediction digest with M2 before revealing truth:",
        hashlib.sha256(Path(out).read_bytes()).hexdigest(),
    )


if __name__ == "__main__":
    asyncio.run(predict(*sys.argv[1:]))
