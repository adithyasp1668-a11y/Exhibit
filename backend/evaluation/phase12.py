import argparse
import asyncio
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv

from intelligence.models import dt
from intelligence.telemetry12 import collect, config


def main():
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["status", "collect"])
    p.add_argument("--trace")
    p.add_argument("--end", help="UTC window end, e.g. 2026-12-26T10:30:00.000Z")
    args = p.parse_args()
    load_dotenv(Path.cwd() / ".env")
    for k, v in config().items():
        print(k, v)
    if args.action == "status":
        print("Configuration only. No network or Gemini calls.")
        return
    if not args.trace:
        p.error("--trace required")
    try:
        now = datetime.now(UTC)
        end = (
            dt(args.end)
            if args.end
            else now.replace(microsecond=now.microsecond // 1000 * 1000)
        )
        if end > now or (args.end and not args.end.endswith("Z")):
            p.error("Use a past UTC window end with Z")
        report = asyncio.run(collect(args.trace, end))
    except (ValueError, TypeError):
        p.error("Check trace ID and UTC window end")
    folder = Path("runs") / ("phase12-" + uuid4().hex)
    folder.mkdir(parents=True)
    (folder / "coverage.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    for key, value in sorted(report["checks"].items()):
        print(key, value["status"], value.get("code", ""))
    counts = Counter(v["status"] for v in report["checks"].values())
    print(
        dict(counts),
        "Read-only coverage. No Gemini calls. Report",
        folder / "coverage.json",
    )
    if len(counts) != 1 or "observed" not in counts:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
