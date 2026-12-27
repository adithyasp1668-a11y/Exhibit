"""Single-node lab journal. Only the operator CLI can authorize an experiment."""
import argparse
import json
import re
import secrets
import socketserver
import sqlite3
import threading
import time
import uuid
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler
from pathlib import Path

ROOT = Path("/data")
SERVICE = "shippingservice"
ENV = "exibit-lab"


def utc(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat()


@contextmanager
def transaction():
    with closing(sqlite3.connect(ROOT / "orders.db", timeout=1)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN IMMEDIATE")
        with db:
            yield db


def init():
    with transaction() as db:
        db.executescript("""
          CREATE TABLE IF NOT EXISTS runs (
            id TEXT PRIMARY KEY, trace TEXT UNIQUE, revision TEXT, duration INTEGER,
            created REAL, approved REAL, actor TEXT, expires REAL, phase TEXT,
            amount INTEGER, receipt TEXT UNIQUE, tracking TEXT UNIQUE);
          CREATE TABLE IF NOT EXISTS events (
            id TEXT, sequence INTEGER, body TEXT, PRIMARY KEY(id, sequence));
          CREATE TABLE IF NOT EXISTS audit (id TEXT, at REAL, action TEXT);
          CREATE TABLE IF NOT EXISTS retained_shipping (id TEXT PRIMARY KEY, fixture TEXT NOT NULL);
        """)
    import retry
    retry.init()


def require(ok):
    if not ok:
        raise ValueError("invalid, expired or out-of-order operation")


def plan(revision, duration):
    require(duration == 0 or 30 <= duration <= 300)
    key = str(uuid.uuid4())
    with transaction() as db:
        db.execute("INSERT INTO runs(id, trace, revision, duration, created, phase) VALUES(?,?,?,?,?,?)",
                   (key, secrets.token_hex(16), revision, duration, time.time(), "pending"))
    return inspect(key)


def lookup(db, key):
    row = db.execute("SELECT * FROM runs WHERE id=?", (key,)).fetchone()
    require(row is not None)
    return row


def approve(key, revision, actor):
    with transaction() as db:
        r = lookup(db, key)
        now = time.time()
        require(r["phase"] == "pending" and r["revision"] == revision
                and 0 <= now - r["created"] < 180 and actor.strip())
        if r["duration"]:
            require(db.execute("SELECT 1 FROM runs WHERE duration=0 AND phase='confirmed' "
                               "AND revision=? AND approved>?", (revision, now-1800)).fetchone())
            require(not db.execute("SELECT 1 FROM runs WHERE duration>0 AND expires>?", (now,)).fetchone())
        db.execute("UPDATE runs SET approved=?, actor=?, expires=?, phase='ready' WHERE id=?",
                   (now, actor, now + (r["duration"] or 120), key))
        db.execute("INSERT INTO audit VALUES (?,?,?)", (key, now, "approved_including_expiry"))
    return inspect(key)


def inspect(key):
    with transaction() as db:
        r = dict(lookup(db, key))
        now = time.time()
        r["scenario"] = "F08" if r["duration"] else "healthy"
        r["preview_expires"] = utc(r["created"] + 180)
        r["active"] = bool(r["duration"] and r["expires"] and r["approved"] <= now < r["expires"]
                           and r["phase"] in ("ready", "start", "cart", "paid", "shipping"))
        r["expired"] = bool(r["expires"] and now >= r["expires"])
        r["events"] = [json.loads(x[0]) for x in db.execute(
            "SELECT body FROM events WHERE id=? ORDER BY sequence", (key,))]
        return r


def step(role, data):
    key, trace, op = data["id"], data["trace"], data["step"]
    ref, cents = data["ref"], data["cents"]
    require(role == ("shipping" if op in ("dispatch", "shipped") else "checkout"))
    with transaction() as db:
        r = dict(lookup(db, key))
        now = time.time()
        require(r["approved"] is not None)
        if r["trace"] != trace:
            require(role == "shipping" and op in ("dispatch", "shipped"))
            require(r["phase"] in ("retry_claimed", "retry_dispatch"))
            from retry import shipping_step
            return shipping_step(db, r, trace, op, ref, now)
        old = r["phase"]
        # An RPC failure cannot negate a durable decision at the shipping entry point.
        if op == "unknown" and old in ("rejected", "shipped"):
            return 204
        previous = {"start": "ready", "cart": "start", "paid": "cart", "shipping": "paid",
                    "declined": "cart", "payment_unknown": "cart",
                    "dispatch": "shipping", "shipped": "dispatch", "confirmed": "shipped"}
        require(old in ("shipping", "dispatch") if op == "unknown" else previous.get(op) == old)
        if op in ("start", "cart"):
            require(r["approved"] <= now < r["expires"])
        if op == "cart":
            require(type(cents) is int and 0 < cents < 100000000)
            r["amount"] = cents
        if op == "paid":
            require(str(uuid.UUID(ref)) == ref)
            r["receipt"] = ref
        if op == "dispatch":
            require(r["receipt"])
            if r["duration"] and r["approved"] <= now < r["expires"]:
                op = "rejected"
                if re.fullmatch(r"v1:[A-Z0-9]{6,16}", ref):
                    db.execute("INSERT INTO retained_shipping VALUES (?,?)", (key, ref))
                db.execute("INSERT INTO audit VALUES (?,?,?)", (key, now, "rejected_before_dispatch"))
        if op == "shipped":
            require(re.fullmatch("[a-zA-Z0-9-]{5,64}", ref))
            r["tracking"] = ref
        if op == "confirmed":
            require(r["tracking"] == ref)
        db.execute("UPDATE runs SET phase=?, amount=?, receipt=?, tracking=? WHERE id=?",
                   (op, r["amount"], r["receipt"], r["tracking"], key))
        if op == "payment_unknown":
            # v1 has no ambiguous-payment event. Hold locally for reconciliation.
            db.execute("INSERT INTO audit VALUES (?,?,?)", (key, now, "payment_requires_review"))
            return 204
        if op == "dispatch":
            # Durable dispatch claim before creating a tracking number. Never grant twice.
            return 204
        kind, method, state = {
            "start": ("CHECKOUT_STARTED", "PlaceOrder", "not_started"),
            "cart": ("CART_VALIDATED", "PlaceOrder", "not_started"),
            "declined": ("PAYMENT_FAILED", "Charge", "not_started"),
            "paid": ("PAYMENT_SUCCEEDED", "Charge", "not_started"),
            "shipping": ("SHIPPING_STARTED", "ShipOrder", "not_started"),
            "rejected": ("SHIPPING_REJECTED", "ShipOrder", "rejected_before_dispatch"),
            "unknown": ("SHIPPING_OUTCOME_UNKNOWN", "ShipOrder", "unknown"),
            "shipped": ("SHIPPING_SUCCEEDED", "ShipOrder", "dispatched"),
            "confirmed": ("ORDER_CONFIRMED", "PlaceOrder", "acknowledged"),
        }[op]
        seq = db.execute("SELECT count(*) FROM events WHERE id=?", (key,)).fetchone()[0] + 1
        event = dict(schema_version="1.0", event_id=str(uuid.uuid4()), environment_id=ENV,
                     transaction_id=key, trace_id=trace, sequence=seq, event_type=kind,
                     service=role+"service", operation=method, observed_at=utc(now),
                     amount_minor=r["amount"], currency="USD", receipt_ref=r["receipt"],
                     tracking_ref=r["tracking"], dispatch_state=state, retry_of=None,
                     reason_code={"rejected": "PRE_DISPATCH_REJECTION",
                                  "declined": "PAYMENT_DECLINED"}.get(op))
        db.execute("INSERT INTO events VALUES (?,?,?)", (key, seq, json.dumps(event)))
        return 409 if op == "rejected" else 204


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        try:
            self.connection.settimeout(2)
            size = int(self.headers["Content-Length"])
            require(self.path == "/step" and 0 < size <= 1024)
            result = step(self.server.role, json.loads(self.rfile.read(size)))
        except (ValueError, TypeError, KeyError, AttributeError):
            result = 422
        except (sqlite3.Error, OSError):
            result = 503
        self.send_response(result)
        self.end_headers()


def serve():
    init()
    for role in ("checkout", "shipping"):
        path = ROOT / role / "guard.sock"
        path.parent.mkdir(exist_ok=True)
        path.unlink(missing_ok=True)
        server = socketserver.UnixStreamServer(str(path), Handler)
        server.role = role
        path.chmod(0o660)
        threading.Thread(target=server.serve_forever, daemon=True).start()
    while True:
        with transaction() as db:
            db.execute("""INSERT INTO audit SELECT id, expires, 'window_expired' FROM runs
                WHERE duration>0 AND expires<=? AND NOT EXISTS (
                SELECT 1 FROM audit WHERE audit.id=runs.id AND action='window_expired')""", (time.time(),))
        time.sleep(2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("serve")
    preview = sub.add_parser("plan")
    preview.add_argument("revision")
    preview.add_argument("duration", type=int)
    sub.add_parser("inspect").add_argument("id")
    execute = sub.add_parser("approve")
    for field in ("id", "revision", "actor"):
        execute.add_argument(field)
    a = parser.parse_args()
    if a.cmd == "serve":
        serve()
    elif a.cmd == "plan":
        print(json.dumps(plan(a.revision, a.duration)))
    elif a.cmd == "approve":
        print(json.dumps(approve(a.id, a.revision, a.actor)))
    else:
        print(json.dumps(inspect(a.id)))
