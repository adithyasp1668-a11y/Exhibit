"""The limits of automatic fixes. Every one must hold, or a person decides.

These are plain rules over saved records. The model that made the diagnosis has no say in them, and its own
confidence is only one of them. cases.py applies them again in the moment a fix is approved.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta
from typing import List, Optional

from . import linking, recall, recovery
from .remediation import CommandRejected, RemediationCommand, parse_command
from .schemas import AutomationCheck, Cause, Incident
from .store import CaseStore
from .tools.window import parse_time

ACTOR = "Exhibit autopilot"  # stands where a reviewer's name would
MIN_CONFIDENCE = 0.8
CLEAR_LEAD = 0.3  # how much less likely the second cause must be
COOLDOWN = timedelta(minutes=30)

LIMITS = [
    f"One cause clearly stands out, with at least {MIN_CONFIDENCE:.0%} confidence and two kinds of evidence.",
    "The fix is a rollback, a restart, a scale or a memory limit, on the service that caused the problem.",
    "A rollback only undoes a change that Exhibit found in the records.",
    "The fix worked in a trial on a copy of the cluster, and the safety check passed.",
    "Exhibit can measure whether the service recovers.",
    "No related incident has a fix in progress.",
    f"The same service was not fixed automatically in the last {round(COOLDOWN.total_seconds() / 60)} minutes.",
]


def enabled() -> bool:
    return os.getenv("EXHIBIT_AUTOPILOT", "").strip() == "1"


def running(store: CaseStore) -> bool:
    """Whether automatic fixes are set up and nobody has stopped them."""
    switch = store.autopilot_switch()
    return enabled() and bool(switch and switch["running"])


def failed(checks: List[AutomationCheck]) -> Optional[str]:
    """Why a person has to decide, or None."""
    return " ".join(check.detail for check in checks if not check.ok) or None


def judge(store: CaseStore, inc: Incident, namespace: str, now: datetime) -> List[AutomationCheck]:
    """What can be judged before the fix is tried."""
    if inc.status != "diagnosed" or not inc.causes:
        return [_check("Cause", False, inc.error or "The investigation did not find a cause.")]
    cause = inc.causes[0]
    checks = [_clear(inc), _confident(cause), _evidence(cause)]
    action = inc.proposed_action
    try:
        command = parse_command(action.command, namespace) if action and action.command else None
    except CommandRejected:
        command = None
    if not command:
        return [*checks, _check("Fix", False, "No fix was suggested that Exhibit may run by itself.")]
    return [*checks, *_remembered(store, inc, namespace), _target(command, cause), *_undo(store, inc, command, cause), _measurable(inc), _cooldown(store, inc, command, now)]


def trial(inc: Incident) -> AutomationCheck:
    """Whether the fix worked on a copy of the cluster."""
    action = inc.proposed_action
    found = action.simulation if action else None
    if not found:
        return _check("Trial", False, "The fix was not tried on a copy of the cluster.")
    return _check("Trial", found.verdict == "recovers", found.summary)


def _check(label: str, ok: bool, detail: str) -> AutomationCheck:
    return AutomationCheck(label=label, ok=ok, detail=detail)


def _clear(inc: Incident) -> AutomationCheck:
    top, others = inc.causes[0], inc.causes[1:]
    if inc.inconclusive or not inc.adversarial_check or inc.adversarial_check.status != "passed":
        note = inc.adversarial_check.note if inc.adversarial_check else "The diagnosis was not challenged."
        return _check("One clear cause", False, note)
    rival = max(others, key=lambda c: c.confidence, default=None)
    if rival and top.confidence - rival.confidence < CLEAR_LEAD:
        return _check("One clear cause", False, f"{top.service} and {rival.service} are both possible causes.")
    return _check("One clear cause", True, f"The evidence points to {top.service}, and nothing collected speaks against it.")


def _confident(cause: Cause) -> AutomationCheck:
    enough = cause.confidence >= MIN_CONFIDENCE
    return _check("Confidence", enough, f"The diagnosis is {cause.confidence:.0%} sure. Automatic fixes need {MIN_CONFIDENCE:.0%}.")


def _evidence(cause: Cause) -> AutomationCheck:
    kinds = {exhibit.partition("-")[0] for claim in cause.claims if claim.status == "supported" for exhibit in claim.exhibits}
    count = len(kinds)
    return _check("Evidence", count >= 2, f"{count} {'kind' if count == 1 else 'kinds'} of evidence support this cause. Automatic fixes need two.")


def _remembered(store: CaseStore, inc: Incident, namespace: str) -> List[AutomationCheck]:
    """A person may have accepted what these limits would have refused, so their approval does not carry over."""
    if inc.decision_source != "memory":
        return []
    past = store.get_incident(inc.solved_like or "")
    ok = bool(past and past.automation and past.automation.status == "fixed" and recall.outcome(store, past)
              and recall.find(store, inc, [], namespace))  # asked again, because another repeat may have failed since
    return [_check("Remembered fix", ok, f"The fix of {inc.solved_like} met every limit then." if ok
                   else f"The fix comes from {inc.solved_like}, which did not meet every limit by itself. A person has to approve it again.")]


def _target(command: RemediationCommand, cause: Cause) -> AutomationCheck:
    same = command.deployment == cause.service
    detail = f"The fix changes {command.deployment}" + (", which caused the problem." if same else f", but the cause is in {cause.service}.")
    return _check("Fix", same, detail)


def _undo(store: CaseStore, inc: Incident, command: RemediationCommand, cause: Cause) -> List[AutomationCheck]:
    if command.verb != "rollout_undo":
        return []
    if command.value is not None:
        return [_check("Change to undo", False, "The rollback names a version by itself. A person has to check which one is right.")]
    cited = {exhibit for claim in cause.claims if claim.status == "supported" for exhibit in claim.exhibits}
    change = next((c for c, exhibit in linking.recorded_changes(store, inc).items()
                   if c.service == command.deployment and exhibit in cited), None)
    if not change:
        return [_check("Change to undo", False, f"The diagnosis cites no recorded change to {command.deployment}, so there is nothing proven to undo.")]
    return [_check("Change to undo", True, f"{change.setting} went from {change.before} to {change.after} in revision {change.revision}.")]


def _measurable(inc: Incident) -> AutomationCheck:
    limit = recovery.measurable(inc)
    detail = f"Healthy is below {limit.value:g}{limit.unit}." if limit else "Exhibit cannot measure by itself whether this service recovers."
    return _check("Recovery can be measured", bool(limit), detail)


def _cooldown(store: CaseStore, inc: Incident, command: RemediationCommand, now: datetime) -> AutomationCheck:
    wanted = f"deployment/{command.deployment}"
    recent = [
        tx for tx in store.list_transactions(kind="execute")[0]
        if tx.actor == ACTOR and wanted in (tx.command or "").split() and now - parse_time(tx.started_at) < COOLDOWN
    ]
    if recent:
        detail = f"{command.deployment} was already fixed automatically a short while ago, for {recent[0].incident_id}. If it fails again, the cause is not solved."
        return _check("Not fixed recently", False, detail)
    return _check("Not fixed recently", True, f"No recent automatic fix on {command.deployment}.")
