"""Check settings locally. --adk sends an empty healthy-control prompt only."""

import asyncio
import os
import sys

from . import quota
from .engine import context, gemini


async def main():
    from pathlib import Path

    from dotenv import load_dotenv

    load_dotenv(Path.cwd() / ".env")
    for key in [
        "GOOGLE_API_KEY",
        "GEMINI_MODEL",
        "PROMETHEUS_URL",
        "LOKI_URL",
        "JAEGER_URL",
        "LAB_ADAPTER_URL",
        "LAB_READ_TOKEN",
    ]:
        print(key, "set" if os.getenv(key) else "missing")
    if "--adk" not in sys.argv:
        return
    if not os.getenv("GOOGLE_API_KEY") or not os.getenv("GEMINI_MODEL"):
        raise SystemExit("Configure Gemini first")
    usage = {"input_tokens": None, "output_tokens": None}
    try:
        quota.reserve()
        p = await asyncio.wait_for(
            gemini(os.environ["GEMINI_MODEL"], context([], [], {}), usage), 45
        )
    except quota.BudgetError as exc:
        raise SystemExit(str(exc)) from None
    except Exception as exc:
        raise SystemExit("ADK check failed: " + type(exc).__name__) from None
    if p.candidates or not p.unknown:
        raise SystemExit("Unexpected diagnosis on empty evidence")
    print("ADK returned unknown on empty evidence.", usage)


if __name__ == "__main__":
    asyncio.run(main())
