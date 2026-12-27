"""Deliver journal events to the Member 2 intake, never execute an order."""
import argparse
from contextlib import closing, contextmanager
from datetime import datetime
import http.client
import json
from pathlib import Path
import re
import sqlite3
import time
from urllib.parse import urlsplit
from uuid import UUID, uuid4

ROUTE = "/api/v1/transactions/events"
DB = Path("/data/orders.db")
CONFIG = Path("/etc/event-destination")
FIELDS = set("""schema_version event_id environment_id transaction_id trace_id sequence event_type
service operation observed_at amount_minor currency receipt_ref tracking_ref reason_code
retry_of dispatch_state""".split())
# Allowed output from the synthetic USD checkout paths only.
STEPS = {
    "CHECKOUT_STARTED": ("checkoutservice", "PlaceOrder", "not_started", None),
    "CART_VALIDATED": ("checkoutservice", "PlaceOrder", "not_started", None),
    "PAYMENT_FAILED": ("checkoutservice", "Charge", "not_started", "PAYMENT_DECLINED"),
    "PAYMENT_SUCCEEDED": ("checkoutservice", "Charge", "not_started", None),
    "SHIPPING_STARTED": ("checkoutservice", "ShipOrder", "not_started", None),
    "SHIPPING_REJECTED": ("shippingservice", "ShipOrder", "rejected_before_dispatch", "PRE_DISPATCH_REJECTION"),
    "SHIPPING_OUTCOME_UNKNOWN": ("checkoutservice", "ShipOrder", "unknown", None),
    "SHIPPING_SUCCEEDED": ("shippingservice", "ShipOrder", "dispatched", None),
    "ORDER_CONFIRMED": ("checkoutservice", "PlaceOrder", "acknowledged", None),
}


def valid(event, key, seq):
    if not isinstance(event, dict) or set(event) != FIELDS:
        return False
    try:
        kind = event["event_type"]
        for field in ("transaction_id", "event_id"):
            if str(UUID(event[field])) != event[field]:
                return False
        expected = STEPS[kind]
        if event["retry_of"] is not None:
            if str(UUID(event["retry_of"])) != event["retry_of"] or seq < 6:
                return False
            expected = {
                "SHIPPING_STARTED": ("lab-adapter", "ShipOrder", "not_started", None),
                "SHIPPING_SUCCEEDED": STEPS["SHIPPING_SUCCEEDED"],
                "ORDER_CONFIRMED": ("lab-adapter", "ConfirmOrder", "acknowledged", None),
                "SHIPPING_OUTCOME_UNKNOWN": ("lab-adapter", "ShipOrder", "unknown", None),
            }[kind]
        if (event["schema_version"] != "1.0" or event["environment_id"] != "exibit-lab"
                or event["transaction_id"] != key or type(event["sequence"]) is not int
                or event["sequence"] != seq or seq < 1
                or event["currency"] != "USD"
                or not re.fullmatch("[0-9a-f]{32}", event["trace_id"])
                or datetime.fromisoformat(event["observed_at"]).tzinfo is None
                or expected != tuple(event[k] for k in ("service", "operation", "dispatch_state", "reason_code"))):
            return False
        cents = event["amount_minor"]
        if kind == "CHECKOUT_STARTED":
            if cents is not None:
                return False
        elif type(cents) is not int or not 0 < cents < 100000000:
            return False
        receipt, tracking = event["receipt_ref"], event["tracking_ref"]
        if kind in ("CHECKOUT_STARTED", "CART_VALIDATED", "PAYMENT_FAILED"):
            if receipt is not None:
                return False
        elif str(UUID(receipt)) != receipt:
            return False
        if kind in ("SHIPPING_SUCCEEDED", "ORDER_CONFIRMED"):
            return bool(re.fullmatch("[A-Za-z0-9-]{5,64}", tracking))
        return tracking is None
    except (KeyError, AttributeError, ValueError, TypeError):
        return False


def destination(raw):
    u = urlsplit(raw)
    if (not u.hostname or u.username is not None or u.password is not None or u.query
            or u.fragment or u.path not in ("", "/") or not (u.scheme == "https" or
            (u.scheme == "http" and u.hostname in ("127.0.0.1", "::1")))):
        raise ValueError("Expected an HTTPS origin or numeric HTTP loopback origin")
    _ = u.port
    return u.scheme + "://" + u.netloc


def post(origin, token, event):
    """One bounded call. No redirects, proxies, response logging or secret in the URL."""
    u = urlsplit(destination(origin))
    if not re.fullmatch(r"[A-Za-z0-9._~+/=-]{16,4096}", token):
        raise ValueError("Invalid event credential")
    client = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
    headers = {"Content-Type": "application/json", "Authorization": "Bearer " + token,
               "Idempotency-Key": event["event_id"]}
    try:
        with closing(client(u.hostname, u.port, timeout=5)) as conn:
            conn.request("POST", ROUTE, json.dumps(event).encode(), headers)
            response = conn.getresponse()
            if response.status != 202:
                quarantine = response.status in (400, 409, 413, 422)
                return ("quarantined" if quarantine else "retry", f"http_{response.status}")
            ack = json.loads(response.read(4097))
            if (not isinstance(ack, dict) or ack.get("event_id") != event["event_id"]
                    or type(ack.get("duplicate")) is not bool):
                return "retry", "invalid_ack"
            return "acked", "duplicate" if ack["duplicate"] else "accepted"
    except (OSError, http.client.HTTPException):
        return "retry", "transport"
    except (ValueError, RecursionError):
        return "retry", "invalid_ack"


@contextmanager
def write(path):
    with closing(sqlite3.connect(path, timeout=2)) as db:
        db.row_factory = sqlite3.Row
        with db:
            db.execute("BEGIN IMMEDIATE")
            yield db


def initialize(path):
    with write(path) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS event_delivery (
            destination TEXT, id TEXT, sequence INTEGER, attempts INTEGER,
            state TEXT, result TEXT, updated REAL, due REAL, lease TEXT,
            PRIMARY KEY(destination,id,sequence))""")


def deliver_one(path, origin, token):
    # events is the durable queue, including purchases recorded before this upgrade.
    # Lease the earliest outstanding event of one order. Do not hold SQLite during HTTP.
    origin = destination(origin)
    with write(path) as db:
        now = time.time()
        row = db.execute("""SELECT e.*, coalesce(d.attempts,0) AS attempts
            FROM events e LEFT JOIN event_delivery d
            ON d.destination=? AND d.id=e.id AND d.sequence=e.sequence
            WHERE (d.state IS NULL OR (d.state IN ('sending','retry') AND d.due<=?))
              AND e.sequence=1+(SELECT count(*) FROM event_delivery p
                 WHERE p.destination=? AND p.id=e.id AND p.sequence<e.sequence AND p.state='acked')
            ORDER BY coalesce(d.due,0),e.rowid LIMIT 1""", (origin, now, origin)).fetchone()
        if not row:
            return False
        lease = str(uuid4())
        attempts = row["attempts"] + 1
        db.execute("INSERT OR REPLACE INTO event_delivery VALUES (?,?,?,?,?,?,?,?,?)",
                   (origin, row["id"], row["sequence"], attempts, "sending", None, now, now+30, lease))
    try:
        event = json.loads(row["body"])
        if not valid(event, row["id"], row["sequence"]):
            raise ValueError
    except (ValueError, TypeError):
        state, result = "quarantined", "invalid_event"
    else:
        state, result = post(origin, token, event)
    now = time.time()
    due = now + min(300, 2 ** min(attempts, 9))
    with write(path) as db:
        db.execute("""UPDATE event_delivery SET state=?,result=?,updated=?,due=?,lease=NULL
                    WHERE destination=? AND id=? AND sequence=? AND lease=?""",
                   (state, result, now, due, origin, row["id"], row["sequence"], lease))
    return True


def status(path, origin):
    with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as db:
        counts = dict(db.execute("""SELECT coalesce(d.state,'waiting'),count(*) FROM events e
            LEFT JOIN event_delivery d ON d.id=e.id AND d.sequence=e.sequence
            AND d.destination=? GROUP BY 1""", (origin,)))
        reasons = dict(db.execute("""SELECT result,count(*) FROM event_delivery
            WHERE destination=? AND result IS NOT NULL GROUP BY result""", (origin,)))
        gaps = db.execute("""SELECT count(*) FROM (SELECT id FROM events
            GROUP BY id HAVING min(sequence)<>1 OR max(sequence)<>count(*))""").fetchone()[0]
    return {"configured": bool(origin), "counts": counts, "results": reasons, "orders_with_gaps": gaps}


def config():
    try:
        origin = (CONFIG / "API_INTERNAL_URL").read_text().strip()
        token = (CONFIG / "EVENT_TOKEN").read_text().strip()
    except FileNotFoundError:
        return None, None
    return destination(origin), token


def work():
    while True:
        try:
            origin, token = config()
            if origin and token and deliver_one(DB, origin, token):
                continue
        except (ValueError, sqlite3.Error, OSError):
            print("Event delivery paused. Inspect destination settings and journal availability.", flush=True)
        time.sleep(3)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("cmd", choices=["work", "status"])
    if parser.parse_args().cmd == "work":
        initialize(DB)
        work()
    else:
        print(json.dumps(status(DB, config()[0])))
