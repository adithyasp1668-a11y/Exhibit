"""Works out where a transaction stands from its events alone.

A pure function of the pinned workflow, the stored events and any recorded
conflicts, so the order in which events arrived cannot change the answer.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

from .base import check
from .contract import Event, Workflow

NOT_REPORTED = "not_reported"


def _numbers(values: List[int]) -> str:
    """[1, 3, 4, 5] -> '1, 3-5'"""
    runs: List[List[int]] = []
    for value in values:
        if runs and value == runs[-1][1] + 1:
            runs[-1][1] = value
        else:
            runs.append([value, value])
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in runs)


def derive(workflow: Workflow, events: Sequence[Event], conflicts: int = 0) -> Dict[str, Any]:
    events = sorted(events, key=lambda event: event.sequence)
    seen = {event.sequence for event in events}
    missing = [n for n in range(1, max(seen, default=0) + 1) if n not in seen]
    outcome = {step: NOT_REPORTED for step in workflow.steps}
    problems: List[str] = []

    for event in events:
        step, before = event.operation, outcome[event.operation]
        if before in ("succeeded", "rejected"):
            # A second definitive report could be a repeated charge, so it is never merged silently.
            problems.append(f"{step} was reported as {before}, then again as {event.status.replace('_', ' ')}.")
            outcome[step] = "conflicting"
            continue
        if before == "conflicting":
            continue
        outcome[step] = event.status  # a timeout may be settled by a later definitive report
        if missing:
            continue  # the lost event may explain an out-of-order step
        for earlier in workflow.steps[: workflow.steps.index(step)]:
            if outcome[earlier] == NOT_REPORTED:
                problems.append(f"{step} was reported before {earlier}.")
            elif outcome[earlier] == "rejected":
                problems.append(f"{step} was reported although {earlier} was rejected.")

    if conflicts:
        problems.insert(0, f"{conflicts} contradictory event{'s were' if conflicts > 1 else ' was'} refused.")
    if missing:
        problems.append(f"Missing event sequence {_numbers(missing)}.")
    for step, status in outcome.items():
        if status == "timed_out":
            problems.append(f"{step} timed out, so its outcome is unknown.")

    rejected = next((step for step, status in outcome.items() if status == "rejected"), None)
    done = [step for step, status in outcome.items() if status == "succeeded"]
    if problems:
        state, reason = "uncertain", " ".join(problems)
    elif rejected:
        state = "incomplete"
        reason = f"{rejected} was explicitly rejected." + (f" Already succeeded: {', '.join(done)}." if done else "")
    elif len(done) == len(workflow.steps):
        state, reason = "complete", "Every step succeeded."
    else:
        waiting = next(step for step, status in outcome.items() if status == NOT_REPORTED)
        state = "in_progress"
        reason = f"No report from {waiting} yet. A missing report does not prove that it failed."
    return {
        "state": state,
        "reason": reason,
        "failed_step": rejected,
        "missing_sequences": missing,
        "steps": [{"name": step, "status": status} for step, status in outcome.items()],
        # No V2 adapter can verify an outcome independently yet, so nothing may be retried.
        "recovery_available": False,
    }


def trouble(summary: Dict[str, Any]) -> Optional[Tuple[str, str]]:
    """The first step that somebody has to look at, and why. None for silence or a gap, which may still be on their way."""
    for step in summary["steps"]:
        if step["status"] in ("rejected", "timed_out", "conflicting"):
            return step["name"], step["status"]
    return None


def retry(summary: Dict[str, Any], conflicts: int) -> Dict[str, Any]:
    """Whether the failed step may be sent again, with every reason. V2 cannot do it yet, so the last check never passes."""
    unknown = [step["name"] for step in summary["steps"] if step["status"] in ("timed_out", "conflicting")]
    failed = summary["failed_step"]
    checks = [
        check("explicit_rejection", failed, f"{failed} was explicitly rejected.",
              "No step was explicitly rejected, so nothing is known to be missing."),
        check("known_outcome", not unknown and not conflicts, "No step has an unknown outcome.",
              (f"Nobody knows whether {', '.join(unknown)} happened." if unknown else "Contradictory events were refused.")
              + " A retry could repeat it."),
        check("complete_evidence", not summary["missing_sequences"], "No event is missing.", "Events are missing."),
        check("fresh_outcome", False, "", "Exhibit has no connection that can ask this workflow's own system what happened, "
              "so it never retries a step."),
    ]
    return {"allowed": all(row["ok"] for row in checks), "checks": checks}
