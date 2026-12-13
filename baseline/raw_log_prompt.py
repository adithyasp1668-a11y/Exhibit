"""The baseline Exhibit is compared with: one plain Gemini prompt with raw logs.

It gets the same alert, model, time window and token budget as Exhibit, but no
tools, metrics, traces or events, and it cites nothing.

    python baseline/raw_log_prompt.py --service frontend --alert FrontendHighLatency --fired-at 2026-12-12T14:03:00Z
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from pydantic import BaseModel, Field  # noqa: E402

from app.gemini_client import DailyQuotaExhausted, GeminiClient  # noqa: E402
from app.orchestrator import CAUSE_TYPE_GUIDE, window_for  # noqa: E402
from app.schemas import CauseType, Incident  # noqa: E402
from app.tools.redact import redact_text  # noqa: E402


class BaselineCause(BaseModel):
    rank: int
    service: str
    cause_type: CauseType
    summary: str
    confidence: float


class BaselineOut(BaseModel):
    causes: List[BaselineCause] = Field(default_factory=list)


@dataclass
class BaselineResult:
    causes: List[Dict[str, Any]] = field(default_factory=list)
    time_s: float = 0.0
    tokens: int = 0
    cost_usd: float = 0.0
    retries: int = 0
    model: str = ""
    log_lines: int = 0
    error: str = ""


def fetch_raw_logs(start: str, end: str) -> List[str]:
    """Every service's log lines in the window, oldest first, straight from Loki."""
    url = os.getenv("LOKI_URL", "http://localhost:3100").rstrip("/")
    query = f'{{namespace="{os.getenv("K8S_NAMESPACE", "default")}"}}'
    resp = httpx.get(f"{url}/loki/api/v1/query_range", params={"query": query, "start": start, "end": end, "limit": 5000}, timeout=15.0)
    resp.raise_for_status()
    rows = [
        (int(ts), st["stream"].get("app", "?"), line)
        for st in resp.json()["data"]["result"]
        for ts, line in st["values"]
    ]
    return [
        f"{datetime.fromtimestamp(ts / 1e9, tz=timezone.utc).strftime('%H:%M:%S')} {app} {redact_text(line)}"
        for ts, app, line in sorted(rows)
    ]


def truncate(lines: List[str], budget_tokens: int) -> List[str]:
    """Keep the most recent lines that fit the budget (about 4 characters per token)."""
    kept, used = [], 0
    for line in reversed(lines):
        used += len(line) // 4 + 1
        if used > budget_tokens:
            break
        kept.append(line)
    return kept[::-1]


def run_baseline(incident: Incident, gemini_factory: Callable[[], GeminiClient] = GeminiClient) -> BaselineResult:
    from google.genai import types

    t0 = time.monotonic()
    gemini = gemini_factory()
    result = BaselineResult()
    try:
        start, end = window_for(incident.firing_time)
        lines = truncate(fetch_raw_logs(start, end), int(os.getenv("CONTEXT_BUDGET_TOKENS", "30000")))
        result.log_lines = len(lines)
        prompt = redact_text(
            "An alert fired on a microservices application. Using the raw logs below, name the 3 most likely root causes, most likely first.\n\n"
            f"Alert: {incident.alert_name}\nService: {incident.service}\n"
            f"Metric: {incident.metric} (threshold {incident.threshold}, observed {incident.observed_value})\n"
            f"Summary: {incident.summary}\nFired at: {incident.firing_time}\n\n"
            f"{CAUSE_TYPE_GUIDE}\n\nLogs (UTC):\n" + "\n".join(lines)
        )
        resp = gemini.generate(
            prompt,
            types.GenerateContentConfig(response_mime_type="application/json", response_schema=BaselineOut, temperature=0.1),
        )
        out = BaselineOut.model_validate_json(resp.text or "{}")
        result.causes = [c.model_dump() for c in sorted(out.causes, key=lambda c: c.rank)[:3]]
    except DailyQuotaExhausted:
        raise
    except Exception as exc:
        result.error = redact_text(str(exc))[:500]
    result.time_s = round(time.monotonic() - t0, 1)
    result.tokens = gemini.total_tokens
    result.cost_usd = round(gemini.cost_usd, 6)
    result.retries = gemini.retries
    result.model = gemini.model_label
    return result


def main() -> None:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--alert", required=True)
    p.add_argument("--service", required=True)
    p.add_argument("--metric", default="http_request_duration_p95_ms")
    p.add_argument("--threshold", default="exceeded")
    p.add_argument("--observed", default="above threshold")
    p.add_argument("--fired-at", default=datetime.now(timezone.utc).isoformat())
    a = p.parse_args()
    inc = Incident(
        id="BASELINE", alert_name=a.alert, service=a.service, metric=a.metric, threshold=a.threshold,
        observed_value=a.observed, firing_time=a.fired_at, summary=f"{a.alert} on {a.service}",
    )
    print(json.dumps(asdict(run_baseline(inc)), indent=2))


if __name__ == "__main__":
    main()
