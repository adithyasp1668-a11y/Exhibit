"""Shows the shipment that was sent for a refused order as the fix on its incident.

The routes under /api/incidents only know fixes that are commands, so an order that was shipped and verified still read as
not started there. Nothing is saved here: the case and its shipping plan stay the only record. The fix has no command, so
these routes cannot run it.
"""

from __future__ import annotations

import json
from typing import Dict, List

from sqlalchemy import select

from .db import ShippingPlan as Plan
from .schemas import CorrectedCause, Incident, ProposedAction, RecoveryConfirmation
from .watch import ACTOR


def _fix(doc: dict, done: bool) -> ProposedAction:
    entries = {entry["state"]: entry for entry in doc["audit"]}  # the last one of each kind
    confirmed = entries.get("verified") if done else None
    return ProposedAction(
        id=doc["preview"]["action_id"],
        description="Send this order's shipment once, without a new charge.",
        status="approved",
        approved_by=entries["approved"]["actor_id"],
        approval_reason=entries["approved"]["reason"] or None,
        executed_at=entries["executing"]["occurred_at"],
        recovery_confirmation=confirmed and RecoveryConfirmation(
            recovered=True, note="The order was shipped and confirmed, and shipping is healthy.",
            confirmed_by=ACTOR if confirmed["actor_id"] == "system" else confirmed["actor_id"], confirmed_at=confirmed["occurred_at"],
        ),
    )


def show(store, incidents: List[Incident]) -> List[Incident]:
    """The same incidents. One whose shipment was sent carries it as its fix, and is recovered once its case is resolved."""
    from . import records as r
    from .case_api import linked, orders  # these import the routes, which import this module

    shown = {incident.id for incident in incidents}
    with store.engine.connect() as db:
        sent: Dict[str, dict] = {}
        for raw in db.scalars(select(Plan.data).where(Plan.state.in_(["submitted", "verified"]))):
            doc = json.loads(raw)
            if doc.get("binding", {}).get("incident_id") in shown:
                sent[doc["binding"]["incident_id"]] = doc
        if not sent:
            return incidents
        purchases = list(orders(db))
        cases = {key: r.get_case(db, key) for key in sent}

    def view(incident: Incident) -> Incident:
        if incident.id not in sent:
            return incident
        case = cases[incident.id]
        # An order can need a person again after it was verified, for example when its tracking number turns up twice.
        done = case["status"] == "resolved" and all(order["state"] == "recovered" for order in linked(case, purchases))
        review = case["review"] or {}
        cause = review.get("correction")
        return incident.model_copy(update={
            "status": "confirmed",
            "proposed_action": _fix(sent[incident.id], done),
            "corrected_cause": CorrectedCause(service=cause["service"], cause_type=cause["fault_type"], summary=review["reason"])
            if cause else None,
        })

    return [view(incident) for incident in incidents]
