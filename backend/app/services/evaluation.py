"""Reads the saved benchmark results for the evaluation page."""

from __future__ import annotations

import json
from ..gemini_client import provider_models, selected_provider
from pathlib import Path
from typing import Any, Dict

RESULTS_DIR = Path(__file__).resolve().parents[3] / "eval" / "results"

_NOT_MEASURED = {
    "top1_accuracy": 0,
    "top3_accuracy": 0,
    "median_time_s": 0,
    "tokens_per_incident": 0,
    "cost_per_incident_usd": 0,
    "evidence_backed_claims_pct": 0,
    "hypothesis_rate_pct": 0,
    "unsafe_actions_blocked": 0,
}


def latest_evaluation(results_dir: Path = RESULTS_DIR) -> Dict[str, Any]:
    """The newest saved summary, or an empty one that the UI shows as pending."""
    summaries = sorted(results_dir.glob("*/summary.json"), reverse=True)
    if summaries:
        return json.loads(summaries[0].read_text(encoding="utf-8"))
    return {
        "run_id": "no-eval-run-yet",
        "model": provider_models()[selected_provider()][0],
        "scenarios_count": 0,
        "runs_per_scenario": 0,
        "summary": {"exhibit": dict(_NOT_MEASURED), "baseline": dict(_NOT_MEASURED)},
        "scenarios": [],
    }
