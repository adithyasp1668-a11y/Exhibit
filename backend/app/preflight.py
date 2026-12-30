"""Checks the selected provider before a demo: is the key valid, and which configured model answers quickly?

    python -m app.preflight        prints the first model that answers within the limit

Progress goes to stderr and the chosen model to stdout, so a script can use it.
"""

from __future__ import annotations

import os
import sys
import time
from typing import Optional

from dotenv import load_dotenv

from .gemini_client import _is_daily_quota, _short, configured_models

LIMIT_S = 12


def pick_model() -> Optional[str]:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options=types.HttpOptions(timeout=LIMIT_S * 1000))
    models = configured_models()
    if os.getenv("EXHIBIT_AI_MODE", "compact") == "compact":
        models = models[:1]
    for model in models:
        t0 = time.monotonic()
        try:
            resp = client.models.generate_content(model=model, contents="Reply with OK")
            print(f"  {model}: answered in {time.monotonic() - t0:.1f}s (served by {resp.model_version})", file=sys.stderr)
            return model
        except Exception as exc:
            why = "today's request quota is used up" if _is_daily_quota(exc) else _short(exc)
            print(f"  {model}: no answer in {time.monotonic() - t0:.1f}s ({why})", file=sys.stderr)
    return None


def main() -> int:
    load_dotenv()
    if os.getenv("EXHIBIT_AI_PROVIDER", "gemini").strip().lower() == "openai":
        from .gemini_client import GeminiClient, GeminiUnavailable

        client = GeminiClient(provider="openai")  # check this provider, not its backup
        try:
            client.generate("Reply with OK.")
        except GeminiUnavailable as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(client.model)
        return 0
    if not os.getenv("GEMINI_API_KEY"):
        print("  GEMINI_API_KEY is not set in .env", file=sys.stderr)
        return 1
    model = pick_model()
    if not model:
        return 1
    print(model)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
