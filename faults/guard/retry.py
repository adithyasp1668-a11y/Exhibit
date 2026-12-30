"""Durable shipping-only retry. This module contains no payment or checkout client."""
import json
import re
import secrets
import time
import uuid

import delivery
import journal as j


class Blocked(ValueError):
    pass


def check(ok, reason):
    if not ok:
        raise Blocked(reason)


def init():
    with j.transaction() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS previews (
            action TEXT PRIMARY KEY, ref TEXT UNIQUE, body TEXT, target TEXT, fixture TEXT,
            created REAL, expires REAL, snapshot TEXT);
        CREATE TABLE IF NOT EXISTS retries (
            action TEXT PRIMARY KEY, id TEXT UNIQUE, operation TEXT UNIQUE, trace TEXT UNIQUE,
            rejected TEXT UNIQUE, fixture TEXT, request TEXT, state TEXT, deadline REAL, updated REAL);
        """)


def history(db, key):
    return [json.loads(row[0]) for row in db.execute(
        "SELECT body FROM events WHERE id=? ORDER BY sequence", (key,))]


def order(db, key):
    r = j.lookup(db, key)
    events = history(db, key)
    state = events[-1]["dispatch_state"] if events else "not_started"
    if r["phase"] in ("dispatch", "retry_dispatch", "retry_unknown"):
        state = "unknown"
    count = sum(e["event_type"] == "PAYMENT_SUCCEEDED" for e in events)
    return dict(transaction_id=key, payment_calls=count if count else None,
                receipt_ref=r["receipt"], dispatch_state=state,
                shipment_count=1 if r["tracking"] else (None if state == "unknown" else 0),
                tracking_ref=r["tracking"], confirmed=r["phase"] == "confirmed", revision=len(events))


def eligible(db, params):
    key = params["transaction_id"]
    r = j.lookup(db, key)
    check(r["phase"] == "rejected" and r["tracking"] is None, "explicit rejection required")
    check(time.time() >= r["expires"], "await experiment expiry")
    events = history(db, key)
    check(len(events) == params["order_revision"] == 5, "stale order or sequence gap")
    check([e["event_type"] for e in events] == ["CHECKOUT_STARTED", "CART_VALIDATED",
          "PAYMENT_SUCCEEDED", "SHIPPING_STARTED", "SHIPPING_REJECTED"], "incomplete evidence")
    for index, event in enumerate(events, 1):
        check(delivery.valid(event, key, index) and event["trace_id"] == r["trace"]
              and event["retry_of"] is None, "invalid event chain")
        if index >= 2:
            check(event["amount_minor"] == r["amount"], "amount conflict")
        if index >= 3:
            check(event["receipt_ref"] == params["receipt_ref"] == r["receipt"], "receipt conflict")
    check(len({e["event_id"] for e in events}) == 5
          and events[-1]["event_id"] == params["rejected_event_id"], "rejection mismatch")
    check(not db.execute("SELECT 1 FROM retries WHERE id=?", (key,)).fetchone(), "already claimed")
    fixture = db.execute("SELECT fixture FROM retained_shipping WHERE id=?", (key,)).fetchone()
    check(fixture and re.fullmatch("v1:[A-Z0-9]{6,16}", fixture[0]), "missing retained shipping inputs")
    return fixture[0], json.dumps(events, sort_keys=True)


def preview(body, target):
    with j.transaction() as db:
        fixture, snapshot = eligible(db, body["parameters"])
        # The API transports microseconds. Persist precisely the precision it signs.
        now = round(time.time(), 6)
        row = db.execute("SELECT * FROM previews WHERE action=?", (body["action_id"],)).fetchone()
        if row:
            check(json.loads(row["body"]) == body and row["target"] == target and
                  row["expires"] > now and row["snapshot"] == snapshot and row["fixture"] == fixture,
                  "preview invalidated")
            return dict(row)
        ref = str(uuid.uuid4())
        db.execute("INSERT INTO previews VALUES(?,?,?,?,?,?,?,?)",
                   (body["action_id"], ref, json.dumps(body), target, fixture, now, round(now+180, 6), snapshot))
        db.execute("INSERT INTO audit VALUES(?,?,?)", (body["action_id"], now, "shipping_preview"))
        return dict(db.execute("SELECT * FROM previews WHERE ref=?", (ref,)).fetchone())


def append(db, r, attempt, kind, service, method, state, tracking=None):
    key = r["id"]
    sequence = db.execute("SELECT count(*)+1 FROM events WHERE id=?", (key,)).fetchone()[0]
    event = dict(schema_version="1.0", event_id=str(uuid.uuid4()), environment_id=j.ENV,
                 transaction_id=key, trace_id=attempt["trace"], sequence=sequence, event_type=kind,
                 service=service, operation=method, observed_at=j.utc(time.time()), amount_minor=r["amount"],
                 currency="USD", receipt_ref=r["receipt"], tracking_ref=tracking, dispatch_state=state,
                 retry_of=attempt["rejected"], reason_code=None)
    check(delivery.valid(event, key, sequence), "invalid retry event")
    db.execute("INSERT INTO events VALUES(?,?,?)", (key, sequence, json.dumps(event)))


def claim(body, signed, target, approved, expires):
    action = body["action_id"]
    key = body["parameters"]["transaction_id"]
    with j.transaction() as db:
        now = time.time()
        prior = db.execute("SELECT * FROM retries WHERE action=?", (action,)).fetchone()
        if prior:
            check(json.loads(prior["request"]) == signed, "changed operation")
            return None
        plan = db.execute("SELECT * FROM previews WHERE action=?", (action,)).fetchone()
        check(plan and plan["ref"] == signed["preview_ref"] and json.loads(plan["body"]) == body
              and plan["target"] == target == signed["target_revision"], "plan or revision changed")
        check(plan["created"] <= approved <= now < expires <= plan["expires"], "expired or invalid approval")
        fixture, snapshot = eligible(db, body["parameters"])
        check(fixture == plan["fixture"] and snapshot == plan["snapshot"], "order changed")
        trace = secrets.token_hex(16)
        db.execute("INSERT INTO retries VALUES (?,?,?,?,?,?,?,?,?,?)",
                   (action, key, str(uuid.uuid4()), trace, body["parameters"]["rejected_event_id"],
                    fixture, json.dumps(signed), "claimed", min(now+15, expires), now))
        row = dict(db.execute("SELECT * FROM retries WHERE action=?", (action,)).fetchone())
        append(db, j.lookup(db, key), row, "SHIPPING_STARTED", "lab-adapter", "ShipOrder", "not_started")
        db.execute("UPDATE runs SET phase='retry_claimed' WHERE id=?", (key,))
        db.execute("INSERT INTO audit VALUES(?,?,?)", (action, now, "shipping_claimed"))
        return row


def shipping_step(db, r, trace, op, ref, now):
    # Only the shipping service socket calls this path. Both calls must match the new trace.
    attempt = db.execute("SELECT * FROM retries WHERE id=? AND trace=?", (r["id"], trace)).fetchone()
    check(attempt and now < attempt["deadline"], "no live shipping claim")
    if op == "dispatch":
        check(attempt["state"] == "claimed" and r["phase"] == "retry_claimed"
              and ref == attempt["fixture"], "dispatch refused")
        state = "dispatch"
        db.execute("UPDATE runs SET phase='retry_dispatch' WHERE id=?", (r["id"],))
    else:
        check(op == "shipped" and attempt["state"] == "dispatch" and r["phase"] == "retry_dispatch"
              and re.fullmatch("[a-zA-Z0-9-]{5,64}", ref), "invalid shipping acknowledgement")
        state = "shipped"
        db.execute("UPDATE runs SET phase='retry_shipped',tracking=? WHERE id=?", (ref, r["id"]))
        append(db, r, attempt, "SHIPPING_SUCCEEDED", j.SERVICE, "ShipOrder", "dispatched", ref)
    db.execute("UPDATE retries SET state=?,updated=? WHERE id=?", (state, now, r["id"]))
    return 204


def finish(action, tracking):
    with j.transaction() as db:
        a = db.execute("SELECT * FROM retries WHERE action=?", (action,)).fetchone()
        if not a or a["state"] in ("verified", "unknown"):
            return
        r = j.lookup(db, a["id"])
        if tracking and a["state"] == "shipped" and tracking == r["tracking"]:
            append(db, r, a, "ORDER_CONFIRMED", "lab-adapter", "ConfirmOrder", "acknowledged", tracking)
            state, phase = "verified", "confirmed"
        else:
            # A missing reply is never permission to send a second request.
            if not r["tracking"]:
                append(db, r, a, "SHIPPING_OUTCOME_UNKNOWN", "lab-adapter", "ShipOrder", "unknown")
            state, phase = "unknown", "retry_unknown"
        db.execute("UPDATE runs SET phase=? WHERE id=?", (phase, a["id"]))
        db.execute("UPDATE retries SET state=?,updated=? WHERE action=?", (state, time.time(), action))
        db.execute("INSERT INTO audit VALUES (?,?,?)", (action, time.time(), state))


def operation(action):
    with j.transaction() as db:
        a = db.execute("SELECT * FROM retries WHERE action=?", (action,)).fetchone()
        if not a:
            return None
        state = a["state"]
        if state not in ("verified", "unknown"):
            state = "unknown" if time.time() >= a["deadline"] else "executing"
        return dict(operation_id=a["operation"], action_id=action, state=state, observed_at=j.utc(a["updated"]),
                    evidence_refs=[a["rejected"], a["trace"]], result=order(db, a["id"]))
