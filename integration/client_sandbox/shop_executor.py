"""Loopback only. Each retained checkout is an isolated, expiring SQLite ledger."""
import base64
import hashlib
import json
import os
import secrets
import sqlite3
import threading
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import httpx
import yaml
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.serialization import load_pem_public_key
from fastapi import Depends, FastAPI, Header, HTTPException

from app.v2.executor import Ordered, Signed
from app.v2.policy import Policy
from integration.client_sandbox import checkout

TTL = 900
BUILD = hashlib.sha256(Path(checkout.__file__).read_bytes()).hexdigest()
REVISION = os.getenv("RENDER_GIT_COMMIT") or BUILD[:40]


def later(seconds, fn, *args):
    task = threading.Timer(seconds, fn, args)
    task.daemon = True
    task.start()


def require(ok):
    if not ok:
        raise HTTPException(409, "Checkout, receipt or approval does not match the current test.")


class Ledger:
    def __init__(self, db, result):
        self.tx = result["experiment_id"]
        self.trace = result["events"][0]["evidence_ref"][8:]
        self.failure = result["events"][-1]
        self.blocked = result["events"][-1]["status"] == "rejected"
        self.service = "confirmation" if self.blocked else "payment-gateway"
        self.key, old, new = ("CONFIRMATION", "blocked", "enabled") if self.blocked else ("DELAY_MS", "800", "0")
        self.change = dict(type="set_config", key=self.key, from_value=old, to_value=new)
        self.original = db.execute("SELECT id, receipt FROM payments").fetchall()
        require(len(self.original) == 1 and self.original[0][0] == self.tx and self.original[0][1])
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        db.backup(self.db)
        self.expiry = time.monotonic() + TTL
        self.applied = False
        self.previews = {}

    def read(self, db, complete):
        require(db.execute("SELECT id, receipt FROM payments").fetchall() == self.original)
        require(db.execute("SELECT id FROM orders").fetchall() == ([(self.tx,)] if complete else []))
        delay, deadline = db.execute("SELECT delay_ms, deadline_ms FROM settings").fetchone()
        blocked = db.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND name='unavailable'").fetchone()
        config = dict(CAPTURES="1", BUILD=BUILD[:12], DELAY_MS=str(delay), DEADLINE_MS=str(deadline),
                      CONFIRMATION="blocked" if blocked else "enabled")
        require(config[self.key] == self.change["to_value" if complete else "from_value"])
        return config

    def repair(self, db):
        with db:
            db.execute("BEGIN IMMEDIATE")
            self.read(db, False)
            if self.blocked:
                db.execute("DROP TRIGGER unavailable")
            else:
                db.execute("UPDATE settings SET delay_ms=0 WHERE delay_ms=800 AND deadline_ms=300")
            db.execute("INSERT INTO orders(id) SELECT id FROM payments WHERE id=?", (self.tx,))
            self.read(db, True)


class Shop:
    def __init__(self, folder, workspace, token, client):
        self.client, self.token = client, token
        self.lock = threading.RLock()
        self.active, self.done = {}, {}
        verifier = load_pem_public_key((folder / "verify.pem").read_bytes())
        policy = Policy.model_validate(yaml.safe_load((folder / "policy.yaml").read_text())[0])
        secret = os.environ["EXHIBIT_SHOP_EXECUTOR"]

        def auth(authorization: str = Header("")):
            if not secret or not secrets.compare_digest(authorization.encode(), ("Bearer " + secret).encode()):
                raise HTTPException(403)

        def current(body):
            item = self.active.get(body.service)
            require(item and not item.applied and time.monotonic() < item.expiry)
            require(body.workspace == workspace and body.environment == "test-shop" and
                    body.base_revision == REVISION and body.change.model_dump() == item.change)
            return item

        self.router = FastAPI(openapi_url=None, dependencies=[Depends(auth)])

        @self.router.post("/v2/preview")
        def preview(body: Ordered):
            with self.lock, closing(sqlite3.connect(":memory:")) as copy:
                item = current(body)
                item.db.backup(copy)
                item.repair(copy)
                ref = secrets.token_hex(24)
                item.previews[body.plan_id] = (ref, body.model_dump())
                return dict(plan_id=body.plan_id, preview_ref=ref, base_revision=REVISION,
                            tests=[dict(name="Receipt reconciliation", ok=True,
                                        detail=f"Copy of {item.tx}: 1 original payment, 1 completed order. No charge.")],
                            rollback="Atomic rollback on mismatch. After success discard only this synthetic ledger.")

        @self.router.post("/v2/execute")
        def execute(body: Signed):
            doc = body.model_dump(exclude={"approval_assertion"})
            try:
                verifier.verify(base64.b64decode(body.approval_assertion, validate=True),
                                json.dumps(doc, sort_keys=True, separators=(",", ":")).encode())
                start, end = map(datetime.fromisoformat, (body.approved_at, body.expires_at))
                require(start <= datetime.now(timezone.utc) < end and (end-start).total_seconds() <= 600)
            except (ValueError, TypeError, InvalidSignature):
                raise HTTPException(403) from None
            with self.lock:
                require(body.policy_revision == policy.revision and body.approved_by)
                if body.plan_id in self.done:
                    require(self.done[body.plan_id] == body.plan_digest)
                    return lookup(body.plan_id)
                item = current(body)
                require(item.previews.get(body.plan_id) == (body.preview_ref, {k: doc[k] for k in Ordered.model_fields}))
                item.repair(item.db)
                item.applied = True
                self.done[body.plan_id] = body.plan_digest
                later(2, self.verify, item)
                return lookup(body.plan_id)

        @self.router.get("/v2/operations/{plan_id}")
        def lookup(plan_id: str):
            with self.lock:
                if plan_id not in self.done:
                    raise HTTPException(404)
                return dict(plan_id=plan_id, state="applied", detail="Synthetic order reconciled. Check fresh reads.")

    def pending(self, scenario):
        with self.lock:
            service = {checkout.FAIL: "confirmation", checkout.SLOW: "payment-gateway"}.get(scenario)
            return service in self.active

    def expire(self, item):
        with self.lock:
            if self.active.get(item.service) is item:
                del self.active[item.service]
                item.db.close()

    def stage(self, order, until, stop):
        service = "confirmation" if order.scenario_id == checkout.FAIL else "payment-gateway"
        with self.lock:
            if service in self.active:
                return "No checkout submitted. A previous checkout for this service is still awaiting recovery or expiry."
            retained = []
            result = checkout.run(order.scenario_id, approved=True, retain=lambda db, r: retained.append(Ledger(db, r)))
            require(len(retained) == 1)
            item = retained[0]
            self.active[service] = item
            later(TTL, self.expire, item)
            try:
                require(not stop.is_set() and time.monotonic() < until)
                self.publish(item, False)
                checkout.send(self.client, self.token, result)
            except Exception:
                self.expire(item)
                raise
            return f"Test {item.tx}: 1 payment, 0 orders. Disposable ledger available for 15 minutes for approved recovery."

    def publish(self, item, complete):
        config = item.read(item.db, complete)
        detail = ("1 payment, 1 order, original receipt unchanged" if complete else
                  "1 payment, 0 orders. " + ("Confirmation insert rejected" if item.blocked else
                                             f"Gateway delay {config['DELAY_MS']} ms exceeded {config['DEADLINE_MS']} ms"))
        data = dict(evidence_id="read-"+uuid4().hex, service=item.service, kind="request",
                    observed_at=datetime.now(timezone.utc).isoformat(), fresh_for_s=TTL,
                    deployed_sha=REVISION, healthy=complete, config=config,
                    probe=dict(dependency="order-store" if item.blocked else "gateway",
                               trace_id=item.trace, check="call_ok" if complete else "call_failed"),
                    summary=f"Synthetic order lookup {item.tx}: {detail}.")
        def post(reading):
            self.client.post("/api/v2/observations", json=reading, follow_redirects=False,
                             headers={"Authorization": "Bearer "+self.token}).raise_for_status()

        if not complete:
            event = item.failure
            for kind, summary in (
                ("log", f"{event['occurred_at']} · {event['operation']} {event['status']}"),
                ("trace", f"{event['operation']} failed · {event['evidence_ref']}"),
                ("metric", f"Checkout ledger · payments {len(item.original)}, orders "
                           f"{item.db.execute('SELECT count(*) FROM orders').fetchone()[0]}"),
            ):
                post(dict(data, evidence_id=kind+"-"+uuid4().hex, kind=kind, summary=summary,
                          config={}, probe=None))
        post(data)

    def verify(self, item):
        reads = 0
        for _ in range(5):
            with self.lock:
                if self.active.get(item.service) is not item:
                    return
                try:
                    self.publish(item, True)
                    reads += 1
                except httpx.HTTPError:
                    pass
                if reads >= 3:
                    self.expire(item)
                    return
            time.sleep(2)
