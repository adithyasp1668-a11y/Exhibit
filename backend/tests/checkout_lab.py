"""A checkout lab for tests: sends journal events to the backend and answers its calls like the private adapter."""
from datetime import datetime, timedelta, timezone
import json
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select

from app import shipping
from app.db import ShippingPlan
from app.records import evidence
from faults.guard.delivery import STEPS

REFUSED = ("CHECKOUT_STARTED", "CART_VALIDATED", "PAYMENT_SUCCEEDED", "SHIPPING_STARTED", "SHIPPING_REJECTED")
TARGET = dict(environment_id="exibit-lab", namespace="boutique", service="shippingservice")


def now(ago=0):
    return (datetime.now(timezone.utc) - timedelta(seconds=ago)).isoformat()


class CheckoutLab:
    def __init__(self, client, headers, sender):
        self.client, self.headers, self.sender = client, headers, sender
        self.healthy, self.lost_reply, self.refuses, self.silent = True, False, False, False
        self.says = {}  # what the lab's own order record says differently from the journal
        self.journal, self.previews, self.sent = {}, {}, []

    # -- the journal ------------------------------------------------------------------------

    def event(self, kind, last=None, **changes):
        """The next event of one order. The first one starts a new order."""
        service, operation, dispatch, reason = STEPS[kind]
        last = last or dict(transaction_id=str(uuid4()), trace_id=uuid4().hex, sequence=0, amount_minor=None, receipt_ref=None,
                            tracking_ref=None, retry_of=None)
        event = dict(last, event_id=str(uuid4()), sequence=last["sequence"] + 1, event_type=kind, service=service,
                     operation=operation, dispatch_state=dispatch, reason_code=reason, observed_at=now(),
                     schema_version="1.0", environment_id="exibit-lab", currency="USD")
        if kind == "CART_VALIDATED":
            event["amount_minor"] = 2500
        if kind == "PAYMENT_SUCCEEDED":
            event["receipt_ref"] = str(uuid4())
        return dict(event, **changes)

    def send(self, event):
        reply = self.client.post("/api/v1/transactions/events", json=event, headers={
            "Idempotency-Key": event["event_id"], "Authorization": "Bearer " + self.sender})
        if reply.status_code == 202:
            self.journal.setdefault(event["transaction_id"], []).append(event)
        return reply

    def order(self, kinds=REFUSED, ago=120):
        """Send one order's events, one second apart, and return the last one."""
        last = None
        for index, kind in enumerate(kinds):
            last = self.event(kind, last, observed_at=now(ago - index))
            assert self.send(last).status_code == 202
        return last

    def finish_retry(self, order, tracking="TRACK-001", ago=0):
        """The three events that the journal adds after a shipping retry."""
        refused, last = self.journal[order][4], self.journal[order][-1]
        trace = uuid4().hex
        for kind, operation, ref in (("SHIPPING_STARTED", "ShipOrder", None), ("SHIPPING_SUCCEEDED", "ShipOrder", tracking),
                                     ("ORDER_CONFIRMED", "ConfirmOrder", tracking)):
            service = "shippingservice" if kind == "SHIPPING_SUCCEEDED" else "lab-adapter"
            last = self.event(kind, last, trace_id=trace, retry_of=refused["event_id"], service=service, operation=operation,
                              tracking_ref=ref, observed_at=now(ago))
            assert self.send(last).status_code == 202
        return last

    # -- the private adapter ------------------------------------------------------------------

    def remote(self, order):
        rows = self.journal[order]
        tracking = rows[-1]["tracking_ref"]
        return dict(transaction_id=order, revision=len(rows), payment_calls=1, receipt_ref=rows[-1]["receipt_ref"],
                    shipment_count=1 if tracking else 0, tracking_ref=tracking, confirmed=bool(tracking),
                    dispatch_state="acknowledged" if tracking else "rejected_before_dispatch") | self.says

    def adapter(self, path, body=None):
        if self.silent:
            raise HTTPException(503, "Lab unavailable. Reconcile by action ID before proceeding.")
        if path == "/health":
            if not self.healthy:
                raise HTTPException(409, "Adapter refused this order. Check retained inputs, revision and health.")
            return dict(environment_id="exibit-lab", checked_at=now(), cluster_context="kind-exibit-lab", namespace="boutique",
                        services=[dict(service="shippingservice", state="healthy")])
        if path == "/preview":
            plan = dict(**body, preview_ref=str(uuid4()), plan_version=1, scope="one synthetic shipment", target_revision="rev1",
                        checks=["receipt", "shipping readiness"], expires_at=now(-170),
                        estimated_effect=dict(max_shipments=1, new_payments=0))
            self.previews[body["action_id"]] = plan
            return plan
        if path == "/execute":
            if self.refuses:
                raise HTTPException(409, "Adapter refused this order. Check retained inputs, revision and health.")
            self.sent.append(body)
            if self.lost_reply:
                raise HTTPException(503, "Lab unavailable. Reconcile by action ID before proceeding.")
            return dict(action_id=body["action_id"], state="submitted")
        kind, key = path.strip("/").split("/")
        if kind == "orders":
            return self.remote(key)
        request = next((body for body in self.sent if body["action_id"] == key), None)
        if not request:
            raise HTTPException(404, "The lab has no record of this shipment. It is not sent again.")
        order = request["parameters"]["transaction_id"]
        kinds = [event["event_type"] for event in self.journal[order]]
        state = "verified" if self.remote(order)["confirmed"] else "unknown" if "SHIPPING_OUTCOME_UNKNOWN" in kinds else "executing"
        return dict(action_id=key, state=state, result=self.remote(order),
                    evidence_refs=[self.journal[order][4]["event_id"], self.journal[order][-1]["trace_id"]])

    # -- a person at the website ----------------------------------------------------------------

    def get(self, path, headers=None, **params):
        return self.client.get("/api/v1/" + path, headers=headers or self.headers, params=params)

    def post(self, path, body=None, headers=None, key=None):
        return self.client.post("/api/v1/" + path, json=body or {}, headers={
            **(headers or self.headers), "Idempotency-Key": key or str(uuid4())})

    def review(self, order, decision="correct", headers=None):
        """Investigate the order's incident and decide on the cause. Returns what a retry must name."""
        refused = self.journal[order][4]
        case = shipping_case(order)
        found = self.get("incidents/" + case).json()
        if not found["job_id"]:
            assert self.post(f"incidents/{case}/investigate", dict(evidence_version=found["evidence_version"])).status_code == 202
        with self.client.app.state.store.engine.connect() as db:
            seen = db.scalar(select(evidence.c.id).where(evidence.c.trace == refused["trace_id"]))
        body = dict(evidence_version=found["evidence_version"], decision=decision, reason="Observed rejection")
        if decision == "correct":
            body["correction"] = dict(service="shippingservice", fault_type="operation_rejected", evidence_ids=[seen])
        reply = self.post(f"incidents/{case}/review", body, headers)
        assert reply.status_code == 200, reply.text
        return dict(target=TARGET, kind="retry_shipping", environment_id="exibit-lab", incident_id=case,
                    evidence_version=found["evidence_version"], review_id=reply.json()["review_id"],
                    parameters=dict(transaction_id=order, receipt_ref=refused["receipt_ref"],
                                    rejected_event_id=refused["event_id"], order_revision=5))

    def prepare(self, order, reviewed=None):
        reply = self.post("actions/dry-run", reviewed or self.review(order))
        assert reply.status_code == 200, reply.text
        return "actions/" + reply.json()["action_id"]

    def decide(self, action, word="approve", headers=None, key=None):
        return self.post(f"{action}/{word}", dict(plan_version=1, reason="Reviewed shipping rejection"), headers, key)

    def execute(self, action, headers=None, key=None):
        return self.post(action + "/execute", dict(plan_version=1), headers, key)


def shipping_case(order):
    from app.purchases import case_id
    return case_id(order)


OLD = "00000000-0000-4000-8000-000000000001"


def old_plan(lab, order, state):
    """A retry as the older order route saved it: signed, but without a reviewed cause."""
    refused = lab.journal[order][4]
    parameters = dict(transaction_id=order, receipt_ref=refused["receipt_ref"], rejected_event_id=refused["event_id"], order_revision=5)
    plan = dict(action_id=OLD, target=TARGET, parameters=parameters, expires_at=now(-120), plan_version=1)
    with lab.client.app.state.store.engine.begin() as db:
        db.execute(ShippingPlan.__table__.insert().values(id=OLD, purchase=order, state=state, data=json.dumps(
            dict(preview=plan, reviewer="operator", signed=plan, reason="Verified rejection"))))
    return plan


def connect(monkeypatch, tmp_path, client, headers, sender):
    """A lab that answers the backend, with a signing key and without any telemetry source or model."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat

    for name in ("GOOGLE_API_KEY", "LAB_ADAPTER_URL", "JAEGER_URL", "LOKI_URL", "PROMETHEUS_URL"):
        monkeypatch.delenv(name, raising=False)
    keyfile = tmp_path / "test.pem"
    keyfile.write_bytes(Ed25519PrivateKey.generate().private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()))
    monkeypatch.setenv("APPROVAL_SIGNING_KEY_FILE", str(keyfile))
    lab = CheckoutLab(client, headers, sender)
    monkeypatch.setattr(shipping, "lab", lab.adapter)
    return lab
