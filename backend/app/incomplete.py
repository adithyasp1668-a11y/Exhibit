"""Finds steps that Exhibit started but nobody can call finished.

A step still within its time limit is left out: it is only running. So are interrupted trial runs, dry
runs and recovery checks, because they change nothing and can simply be run again.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from .schemas import IncompleteReason, IncompleteTransaction, Transaction
from .store import CaseStore

# No step may take longer than 30 seconds (action_gate.py, recovery.py). After this, its result is not coming.
STUCK_AFTER = timedelta(minutes=2)

_NEXT_STEP = {
    "stuck": "Its result was never saved. If it is an approved command, check the cluster. "
    "Then start again with a dry run, which closes this step as interrupted.",
    "outcome_unknown": "Check on the cluster whether the command took effect. If it did not, start again with a dry run. "
    "If it did, block the action so that nobody runs it twice.",
    "recovery_not_confirmed": "The command ran, but no check shows that the service recovered. Run a recovery check.",
}
_BY_HAND = "The command ran, but nothing shows that the service recovered. Look at its metrics: Exhibit can only check the simulator."


def is_stuck(tx: Transaction, now: datetime) -> bool:
    return tx.status == "running" and now - datetime.fromisoformat(tx.started_at) > STUCK_AFTER


def _unsettled(trail: List[Dict[str, Any]]) -> Optional[Tuple[int, IncompleteReason]]:
    """The last command that may have changed the cluster, unless a later event settled it."""
    found: Optional[Tuple[int, IncompleteReason]] = None
    settled = False
    for row in trail:
        event, payload = row["event"], row["payload"]
        ran = payload.get("transaction_id")  # missing in cases from before transactions
        if event == "action_approved" and ran:
            found, settled = (ran, "recovery_not_confirmed"), False
        elif event == "action_interrupted" and payload["kind"] == "execute":
            found, settled = (ran, "outcome_unknown"), False
        elif event == "recovery_checked" and found and found[1] == "recovery_not_confirmed":
            settled = payload["observation"]["below_limit"]  # a later bad reading opens it again
        elif event == "action_blocked" and found and found[1] == "outcome_unknown":
            settled = True
    return None if settled else found


def find(store: CaseStore, now: datetime, incident_id: Optional[str] = None) -> List[IncompleteTransaction]:
    """Newest first."""
    running, _ = store.list_transactions(incident_id=incident_id, status="running")
    found = [IncompleteTransaction(transaction=tx, reason="stuck", next_step=_NEXT_STEP["stuck"]) for tx in running if is_stuck(tx, now)]

    commands = {tx.id: tx for tx in store.list_transactions(incident_id=incident_id, kind="execute")[0]}
    for case in dict.fromkeys(tx.incident_id for tx in commands.values()):
        open_step = _unsettled(store.list_audit(case))
        if open_step is None:
            continue
        ran, reason = open_step
        inc = store.get_incident(case)
        by_hand = reason == "recovery_not_confirmed" and inc is not None and inc.data_source != "simulated"
        found.append(IncompleteTransaction(transaction=commands[ran], reason=reason, next_step=_BY_HAND if by_hand else _NEXT_STEP[reason]))
    return sorted(found, key=lambda item: item.transaction.id, reverse=True)
