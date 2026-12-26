"""Finds steps that Exhibit started but nobody can call finished.

A step still within its time limit is left out: it is only running. So are interrupted trial runs, comparisons,
dry runs and recovery checks, because they change nothing and can simply be run again.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List, NamedTuple, Optional

from .recovery import alert_limit
from .schemas import Incident, IncompleteReason, IncompleteTransaction, Transaction
from .store import CaseStore

# No step may take longer than 30 seconds (action_gate.py, recovery.py). After this, its result is not coming.
STUCK_AFTER = timedelta(minutes=2)

_NEXT_STEP = {
    "stuck": "Its result was never saved. If it is an approved command, check on the cluster whether it ran and record what you find. "
    "Otherwise run the step again.",
    "outcome_unknown": "Check on the cluster whether the command took effect and record what you find. "
    "If it did not run, start again with a dry run.",
    "recovery_not_confirmed": "The command ran, but no check shows that the service recovered. Run a recovery check.",
}
_BY_HAND = (
    "The command ran, but nothing shows that the service recovered. Look at its metrics and record what you find: "
    "Exhibit can only check error rate and latency alerts on the simulator, while the action is still on the case."
)


class LastCommand(NamedTuple):
    """The last command that may have changed the cluster, and the question it raises."""

    transaction_id: int
    reason: IncompleteReason
    settled: bool = False  # whether the question is answered
    on_case: bool = True  # False once the case holds another action, after a rerun or because a reviewer chose another fix


def is_stuck(tx: Transaction, now: datetime) -> bool:
    return tx.status == "running" and now - datetime.fromisoformat(tx.started_at) > STUCK_AFTER


def last_command(trail: List[Dict[str, Any]]) -> Optional[LastCommand]:
    found: Optional[LastCommand] = None
    for row in trail:
        event, payload = row["event"], row["payload"]
        ran = payload.get("transaction_id")  # missing in cases from before transactions
        if event == "action_approved" and ran:
            found = LastCommand(ran, "recovery_not_confirmed")
        elif event == "action_interrupted" and payload["kind"] == "execute":
            found = LastCommand(ran, "outcome_unknown")
        elif not found:
            continue
        elif event in ("investigation_started", "fix_chosen"):
            found = found._replace(on_case=False)
        elif event == "recovery_checked" and found.reason == "recovery_not_confirmed":
            found = found._replace(settled=payload["observation"]["below_limit"])  # a later bad reading opens it again
        elif event == "action_blocked" and found.reason == "outcome_unknown" and found.on_case:
            found = found._replace(settled=True)
        elif event == "step_settled":
            if payload["result"] == "ran":
                found = found._replace(reason="recovery_not_confirmed")
            else:
                found = found._replace(settled=payload["result"] != "not_recovered")
    return found


def _can_check(inc: Optional[Incident], command: LastCommand) -> bool:
    """Whether the automatic recovery check works for this command."""
    if inc is None or inc.data_source != "simulated" or not command.on_case:
        return False
    try:
        return bool(alert_limit(inc))
    except ValueError:
        return False


def find(store: CaseStore, now: datetime, incident_id: Optional[str] = None) -> List[IncompleteTransaction]:
    """Newest first."""
    running, _ = store.list_transactions(incident_id=incident_id, status="running")
    found = [IncompleteTransaction(transaction=tx, reason="stuck", next_step=_NEXT_STEP["stuck"]) for tx in running if is_stuck(tx, now)]

    commands = {tx.id: tx for tx in store.list_transactions(incident_id=incident_id, kind="execute")[0]}
    for case in dict.fromkeys(tx.incident_id for tx in commands.values()):
        last = last_command(store.list_audit(case))
        if last is None or last.settled:
            continue
        by_hand = last.reason == "recovery_not_confirmed" and not _can_check(store.get_incident(case), last)
        next_step = _BY_HAND if by_hand else _NEXT_STEP[last.reason]
        found.append(IncompleteTransaction(transaction=commands[last.transaction_id], reason=last.reason, next_step=next_step))
    return sorted(found, key=lambda item: item.transaction.id, reverse=True)
