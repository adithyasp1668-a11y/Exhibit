"""One disposable synthetic checkout. No customer DB, payment credentials or external network."""
from contextlib import closing
from datetime import datetime, timezone
import socket
import sqlite3
import threading
import time
from uuid import uuid4

from fastapi import FastAPI
import httpx

from integration.hybrid.cw_lab import serve
from integration.hybrid.staging import require

FAIL = "ORDER_CONFIRMATION_FAILURE"
DOUBLE = "DUPLICATE_CHECKOUT"
SLOW = "DEPENDENCY_TIMEOUT"
SCENARIOS = (FAIL, DOUBLE, SLOW)


def events(transaction, trace, outcomes):
    for seq, (operation, status, stamp) in enumerate(outcomes, 1):
        yield dict(event_id=f"{transaction}-{seq}", transaction_id=transaction,
                   workflow="sandbox-checkout", workflow_version=1, sequence=seq,
                   operation=operation, status=status, occurred_at=stamp,
                   evidence_ref="trace://" + trace)


def run(scenario, *, approved=False, reconcile=None, retain=None):
    """Call only after the host authorizes a single staging experiment."""
    require(approved is True and scenario in SCENARIOS, "Unapproved or unknown experiment")
    transaction, trace = str(uuid4()), uuid4().hex
    outcomes = []

    def record(operation, status):
        outcomes.append((operation, status, datetime.now(timezone.utc).isoformat()))

    with closing(sqlite3.connect(":memory:", check_same_thread=False)) as db:
        db.executescript("""
        CREATE TABLE payments (id TEXT PRIMARY KEY, receipt TEXT UNIQUE);
        CREATE TABLE orders (id TEXT PRIMARY KEY REFERENCES payments(id));
        CREATE TABLE settings (delay_ms INTEGER, deadline_ms INTEGER);
        """)
        with db:
            db.execute("INSERT INTO settings VALUES (?,300)", (800 if scenario == SLOW else 0,))
        delay, deadline = db.execute("SELECT * FROM settings").fetchone()
        if scenario == FAIL:
            db.execute("""CREATE TRIGGER unavailable BEFORE INSERT ON orders
                          BEGIN SELECT RAISE(ABORT, 'confirmation unavailable'); END""")
        gateway = FastAPI(openapi_url=None)
        captured = threading.Event()

        @gateway.post("/payment/" + transaction)
        def payment():
            with db:
                db.execute("INSERT OR IGNORE INTO payments VALUES (?,?)", (transaction, uuid4().hex))
                receipt = db.execute("SELECT receipt FROM payments WHERE id=?", (transaction,)).fetchone()[0]
            captured.set()
            if delay:
                time.sleep(delay / 1000)
            return {"receipt": receipt}

        replies = []
        attempts = 0
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            url = f"http://127.0.0.1:{sock.getsockname()[1]}/payment/{transaction}"
            with serve(gateway, sock), httpx.Client(trust_env=False, timeout=httpx.Timeout(3, read=deadline/1000)) as client:
                for _ in range(2 if scenario == DOUBLE else 1):
                    attempts += 1
                    try:
                        result = client.post(url, headers={"traceparent": f"00-{trace}-{uuid4().hex[:16]}-01"})
                        replies.append(result.raise_for_status().json()["receipt"])
                    except httpx.ReadTimeout:
                        record("payment", "timed_out")
                        break  # no blind retry after an uncertain outcome
                    if len(replies) == 1:
                        record("payment", "succeeded")
                    try:
                        with db:
                            inserted = db.execute("INSERT OR IGNORE INTO orders VALUES (?)", (transaction,)).rowcount
                    except sqlite3.IntegrityError:
                        record("confirmation", "rejected")
                        break
                    if inserted:
                        record("confirmation", "succeeded")

        # Reconcile against the ledger after the gateway has stopped, never by charging again.
        payments = db.execute("SELECT count(*) FROM payments WHERE id=?", (transaction,)).fetchone()[0]
        orders = db.execute("SELECT count(*) FROM orders WHERE id=?", (transaction,)).fetchone()[0]
        require(captured.is_set() and payments == 1, "Inconclusive payment result")
        if scenario == DOUBLE:
            require(len(replies) == 2 and len(set(replies)) == 1 and orders == 1, "Duplicate protection failed")
        result = dict(experiment_id=transaction, attempts=attempts, payments=payments, orders=orders,
                      events=list(events(transaction, trace, outcomes)))
        if retain is not None and not orders:
            retain(db, result)
        if reconcile is not None:
            # Persist the original observations before touching the synthetic order.
            if not reconcile(result):
                result["recovery"] = "Cancelled or expired before reconciliation."
                return result
            receipt = db.execute("SELECT receipt FROM payments WHERE id=?", (transaction,)).fetchone()
            require(receipt and receipt[0] and (not replies or receipt[0] == replies[0]), "Receipt mismatch")
            if scenario == FAIL:
                require(outcomes[-1][1] == "rejected" and orders == 0, "Confirmation fault not observed")
                db.execute("DROP TRIGGER unavailable")
            if scenario == SLOW:
                require(outcomes[-1][1] == "timed_out" and orders == 0, "Timeout not observed")
            if not orders:
                with db:
                    db.execute("INSERT INTO orders VALUES (?)", (transaction,))
            rows = db.execute("SELECT p.id, p.receipt FROM payments p JOIN orders o ON o.id=p.id").fetchall()
            require(rows == [(transaction, receipt[0])], "Order and payment did not reconcile")
            result["recovery"] = {
                FAIL: "Confirmation restored and order completed.",
                SLOW: "Capture confirmed after timeout and order completed.",
                DOUBLE: "Duplicate prevented. No correction needed.",
            }[scenario] + " Verified 1 payment, 1 order, no new charge."
        return result


def publish(client, token, result):
    """Use only the existing V2 intake. Do not send scenario labels or inferred causes."""
    require(str(client.base_url).rstrip("/") in ("http://127.0.0.1:8000", "http://127.0.0.1:18200", "http://127.0.0.1:18300"),
            "Only local lab backends allowed")
    send(client, token, result)


def send(client, token, result):
    for event in result["events"]:
        reply = client.post("/api/v2/events", json=event, follow_redirects=False,
                            headers={"Authorization": "Bearer " + token})
        require(reply.status_code == 202 and reply.json()["event_id"] == event["event_id"],
                "Event not acknowledged. Reconcile before continuing.")
