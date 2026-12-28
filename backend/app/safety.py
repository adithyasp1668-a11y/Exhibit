"""Six safeguards around sending a paid order again. All of them must hold when a retry is prepared, approved and sent.

A question without an answer counts as unsafe, so nothing is ever sent on a guess. The lab adapter has checks of its own.
These do not rely on them.
"""
from datetime import datetime, UTC
import json
from typing import List, NamedTuple, Optional

from fastapi import HTTPException
from sqlalchemy import select

from .db import PurchaseConflict as Conflict, ShippingPlan as Plan
from .purchases import REJECT, consistent, history

CLAIMED = ("approved", "submitted", "verified")
NO_ANSWER = "The lab does not answer, so its record of this order cannot be compared."


class Seen(NamedTuple):
    """What the lab says at this moment. Ask before taking the database lock, because an answer can take seconds."""

    order: Optional[dict]  # None: no answer
    healthy: bool


def expired(doc, now=None):
    return datetime.fromisoformat(doc["preview"]["expires_at"]) <= (now or datetime.now(UTC))


def _claims(db, key, doc):
    """Other retries of this order that may have been sent, or still can be."""
    own = doc["preview"]["action_id"] if doc else None
    for aid, state, raw in db.execute(select(Plan.id, Plan.state, Plan.data).where(Plan.purchase == key, Plan.state.in_(CLAIMED))):
        other = json.loads(raw)
        if aid != own and not (state == "approved" and expired(other)):
            yield other


def judge(db, key, seen: Optional[Seen] = None, doc=None) -> List[dict]:
    """One result per safeguard. Without `seen` only our own records count, which is enough to refuse but not to send."""
    rows = history(db, key)
    if not rows:
        raise HTTPException(404, "Unknown purchase")
    kinds, last = [row["event_type"] for row in rows], rows[-1]
    claims = list(_claims(db, key, doc))
    lab = seen.order if seen else None
    problems = {name: [] for name in ("one_payment", "not_shipped", "complete_evidence", "known_outcome")}

    paid = kinds.count("PAYMENT_SUCCEEDED")
    if paid != 1:
        problems["one_payment"].append(f"The journal shows {paid} payments for this order.")
    if "SHIPPING_SUCCEEDED" in kinds or "ORDER_CONFIRMED" in kinds:
        problems["not_shipped"].append("The journal shows that this order was already shipped.")
    if claims:
        problems["not_shipped"].append("Another retry of this order was already approved or sent.")
    if db.scalar(select(Conflict.digest).where(Conflict.purchase == key).limit(1)):
        problems["complete_evidence"].append("The journal sent conflicting events for this order.")
    elif kinds != REJECT or not consistent(rows):
        problems["complete_evidence"].append("The journal does not show one complete, paid order that was refused before it was sent.")
    if doc:
        wanted = doc["preview"]["parameters"]
        if (wanted["receipt_ref"], wanted["rejected_event_id"], wanted["order_revision"]) != (last["receipt_ref"], last["event_id"], len(rows)):
            problems["complete_evidence"].append("The order changed after this retry was prepared.")
    if "SHIPPING_OUTCOME_UNKNOWN" in kinds or any(other.get("unknown") for other in claims):
        problems["known_outcome"].append("Nobody knows whether an earlier shipment of this order was sent.")

    if seen and lab is None:
        for found in problems.values():
            found.append(NO_ANSWER)
    elif seen:
        if lab.get("payment_calls") != 1:
            problems["one_payment"].append(f"The lab counts {lab.get('payment_calls')} payments for this order.")
        if lab.get("shipment_count") or lab.get("tracking_ref") or lab.get("confirmed") is not False:
            problems["not_shipped"].append("The lab shows that this order was already shipped.")
        if (lab.get("transaction_id"), lab.get("receipt_ref"), lab.get("revision")) != (key, last["receipt_ref"], len(rows)):
            problems["complete_evidence"].append("The lab's record of this order does not match the journal.")
        if lab.get("dispatch_state") != "rejected_before_dispatch" or lab.get("shipment_count") is None:
            problems["known_outcome"].append("The lab cannot tell whether this order was sent.")

    if seen:
        silent = [NO_ANSWER] if lab is None else ["Shipping is not confirmed healthy right now."]
        problems["healthy_shipping"] = [] if seen.healthy else silent
    if doc:
        problems["valid_approval"] = ["The time to approve and send this retry ran out. Prepare it again."] if expired(doc) else []
    return [dict(check=name, ok=not found, detail=" ".join(found)) for name, found in problems.items()]


def require(results):
    """Refuse with every reason at once, so a person sees the whole problem."""
    reasons = dict.fromkeys(result["detail"] for result in results if not result["ok"])
    if reasons:
        # Trying again only helps when the lab was silent.
        raise HTTPException(503 if list(reasons) == [NO_ANSWER] else 409, "Not safe to send. " + " ".join(reasons))
