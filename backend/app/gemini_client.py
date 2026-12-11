from __future__ import annotations

import os
import random
import time
from typing import Any, Callable, Optional, Tuple


class GeminiClient:
    """Thin wrapper around google-genai with bounded retries, backoff, and token accounting."""

    def __init__(self) -> None:
        self.api_key = os.getenv("GEMINI_API_KEY", "")
        self.model = os.getenv("GEMINI_MODEL", "gemini-flash-latest")
        self.total_tokens = 0
        self.retries = 0
        self._client = None

    def _get_client(self):
        if self._client is None:
            if not self.api_key:
                raise RuntimeError("GEMINI_API_KEY is not configured")
            from google import genai

            self._client = genai.Client(api_key=self.api_key)
        return self._client

    def generate_with_retry(self, fn: Callable[[Any, str], Any]) -> Any:
        """Run a Gemini SDK call with up to 3 retries (exponential backoff + jitter)."""
        client = self._get_client()
        last_exc: Optional[Exception] = None

        for attempt in range(4):
            try:
                resp = fn(client, self.model)
                usage = getattr(resp, "usage_metadata", None)
                if usage is not None:
                    self.total_tokens += int(getattr(usage, "total_token_count", 0) or 0)
                return resp
            except Exception as exc:
                last_exc = exc
                msg = str(exc).lower()
                transient = any(k in msg for k in ("429", "500", "502", "503", "504", "timeout", "unavailable"))
                if not transient or attempt == 3:
                    break
                self.retries += 1
                delay = (2 ** attempt) + random.uniform(0.1, 0.6)
                time.sleep(delay)

        raise RuntimeError(f"Gemini API unavailable after retries: {last_exc}")

    def estimate_cost_usd(self) -> float:
        # Approximate blended Flash rate ($0.30 / 1M tokens) for reporting
        return round((self.total_tokens / 1_000_000.0) * 0.30, 6)
