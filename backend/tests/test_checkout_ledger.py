"""Contract regressions for the authenticated, customer-only event ledger."""
from datetime import datetime,timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.factory import create_app
from app.store import CaseStore
from faults.guard.delivery import STEPS

URL="/api/v1/transactions/events"
READ={"Authorization":"Bearer "+"a"*32}


def events():
    order,trace,receipt=str(uuid4()),uuid4().hex,str(uuid4())
    for i,kind in enumerate(("CHECKOUT_STARTED","CART_VALIDATED","PAYMENT_SUCCEEDED",
                             "SHIPPING_STARTED","SHIPPING_REJECTED"),1):
        service,op,dispatch,reason=STEPS[kind]
        yield dict(event_type=kind,transaction_id=order,sequence=i,trace_id=trace,event_id=str(uuid4()),
                   schema_version="1.0",environment_id="exibit-lab",currency="USD",amount_minor=3100 if i>1 else None,
                   receipt_ref=receipt if i>=3 else None,tracking_ref=None,reason_code=reason,
                   retry_of=None,service=service,operation=op,dispatch_state=dispatch,
                   observed_at=datetime.now(timezone.utc).isoformat())


@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setenv("EVENT_TOKEN","b"*32)
    monkeypatch.setenv("EXHIBIT_REVIEWERS","operator:"+"a"*32)
    monkeypatch.setenv("EXHIBIT_SIMULATOR_URL","")
    return TestClient(create_app(store=CaseStore(str(tmp_path/"ledger.db"))))


def send(c,e):
    return c.post(URL,json=e,headers={"Idempotency-Key":e["event_id"],"Authorization":"Bearer "+"b"*32})


def test_checkout_and_replay(client):
    data=list(events())
    assert client.post(URL,json=data[0],headers=READ).status_code==401
    assert send(client,dict(data[0],card="invalid")).status_code==422
    assert send(client,dict(data[0],sequence=True)).status_code==422
    for event in data:
        assert send(client,event).json()=={"event_id":event["event_id"],"duplicate":False}
        assert send(client,event).json()["duplicate"] is True
    assert client.get("/api/v1/orders").status_code==401
    info=client.get("/api/v1/orders",headers=READ).json()
    assert info["affected"]==1 and info["exposure_minor"]==3100
    case,=client.get("/api/incidents", headers=READ).json()
    assert case["id"]==info["items"][0]["incident_id"]
    assert client.get("/api/transactions", headers=READ).json()==[]
    assert send(client,dict(data[-1],amount_minor=3300)).status_code==409
    order,=client.get("/api/v1/orders",headers=READ).json()["items"]
    assert order["state"]=="manual_review" and order["amount_minor"]==3100
    assert client.get("/api/v1/transactions/"+order["transaction_id"],headers=READ).json()["eligible"] is False


def test_no_cross_order_receipt_or_out_of_sequence(client):
    a,b=list(events()),list(events())
    for e in a[:3]+b[:2]:
        assert send(client,e).status_code==202
    assert send(client,dict(b[2],receipt_ref=a[2]["receipt_ref"])).status_code==409
    assert send(client,b[-1]).status_code==409
    assert all(o["state"]=="manual_review" for o in client.get("/api/v1/orders",headers=READ).json()["items"])


def test_trace_links_require_real_parent():
    from app.order_dna import edges
    child={"spanID":"b","processID":"s","references":[{"refType":"CHILD_OF","traceID":"x","spanID":"a"}]}
    trace=dict(traceID="x",processes={"s":{"serviceName":"shippingservice"},"c":{"serviceName":"checkoutservice"}},
               spans=[dict(spanID="a",processID="c"),child])
    assert edges([trace])==[dict(caller="checkoutservice",callee="shippingservice")]
    child["references"][0]["traceID"]="other"
    assert edges([trace])==[]


def test_first_integration_proof(client, tmp_path):
    import json
    from app.db import ShippingPlan
    from app.schemas import ToolLogEntry

    data = list(events())
    key = data[0]["transaction_id"]
    for event in reversed(data[1:]):
        assert send(client, event).status_code == 202
    assert send(client, data[-1]).json()["duplicate"] is True
    order, = client.get("/api/v1/orders", headers=READ).json()["items"]
    assert order["revision"] == 0 and order["incident_id"] is None
    assert client.get(f"/api/v1/transactions/{key}", headers=READ).json()["eligible"] is False

    store = CaseStore(str(tmp_path / "ledger.db"))
    with TestClient(create_app(store=store)) as reopened:
        assert send(reopened, data[0]).status_code == 202
        assert send(reopened, data[0]).json()["duplicate"] is True
        order, = reopened.get("/api/v1/orders", headers=READ).json()["items"]
        assert order["revision"] == 5 and order["state"] == "rejected"
        assert order["payment_count"] == 1 and order["exposure_minor"] == 3100
        case, = reopened.get("/api/incidents", headers=READ).json()
        assert case["id"] == order["incident_id"]
        incident = reopened.app.state.cases.get(case["id"])
        incident.tool_log = [ToolLogEntry(step=1, tool="logs", summary="Checked shipping")]
        store.update_incident(incident)
        stream = f"/api/incidents/{incident.id}/stream"
        first = reopened.get(stream, headers=READ)
        assert first.status_code == 200 and first.text == reopened.get(stream, headers=READ).text
        assert '"type": "tool_call"' in first.text and '"type": "complete"' in first.text

        action = str(uuid4())
        with store.engine.begin() as db:
            db.execute(ShippingPlan.__table__.insert().values(
                id=action, purchase=key, state="preview",
                data=json.dumps({"reviewer": "operator", "preview": {}})))
        response = reopened.post(f"/api/v1/actions/{action}/execute", json={"plan_version": 1},
                                 headers={**READ, "Idempotency-Key": action})
        assert response.status_code == 404  # a plan without a reviewed cause cannot be sent


def test_reviewed_shipping_action(client, monkeypatch, tmp_path):
    from datetime import timedelta
    from app import shipping
    from app.records import evidence
    from sqlalchemy import select
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat

    for name in ("GOOGLE_API_KEY", "LAB_ADAPTER_URL", "JAEGER_URL", "LOKI_URL", "PROMETHEUS_URL"):
        monkeypatch.delenv(name, raising=False)
    keyfile = tmp_path / "test.pem"
    keyfile.write_bytes(Ed25519PrivateKey.generate().private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()))
    monkeypatch.setenv("APPROVAL_SIGNING_KEY_FILE", str(keyfile))
    data = list(events())
    for event in data:
        assert send(client, event).status_code == 202
    last = data[-1]
    order = last["transaction_id"]
    dispatched = []

    def adapter(path, body=None):
        if path == "/orders/"+order:
            return dict(transaction_id=order, revision=5, payment_calls=1, receipt_ref=last["receipt_ref"],
                        shipment_count=0, dispatch_state="rejected_before_dispatch", confirmed=False)
        if path == "/preview":
            return dict(**body, preview_ref=str(uuid4()), plan_version=1, scope="one shipment",
                        checks=["receipt"], target_revision="rev1",
                        expires_at=(datetime.now(timezone.utc)+timedelta(seconds=120)).isoformat(),
                        estimated_effect=dict(max_shipments=1, new_payments=0))
        if path == "/health":
            return dict(environment_id="exibit-lab", cluster_context="kind-exibit-lab", namespace="boutique",
                        checked_at=datetime.now(timezone.utc).isoformat(),
                        services=[dict(service="shippingservice", state="healthy")])
        assert path == "/execute" and body["approval_assertion"]
        dispatched.append(body)
        return {"state": "submitted"}

    monkeypatch.setattr(shipping, "lab", adapter)

    def post(path, body, key=None):
        return client.post("/api/v1/"+path, json=body, headers={**READ, "Idempotency-Key": key or str(uuid4())})

    case, = client.get("/api/v1/incidents", headers=READ).json()["items"]
    path = "incidents/"+case["incident_id"]
    assert post(path+"/investigate", {"evidence_version": 1}).status_code == 202
    with client.app.state.store.engine.connect() as db:
        eid = db.scalar(select(evidence.c.id).where(evidence.c.trace == last["trace_id"]))
    assert client.get("/api/v1/transactions/"+order, headers=READ).json()["state"] == "incomplete"
    assert client.get("/api/v1/evidence/"+eid, headers=READ).json()["source"] == "journal"
    correction = dict(service="shippingservice", fault_type="operation_rejected", evidence_ids=[eid])
    review = post(path+"/review", dict(evidence_version=1, decision="correct", reason="Observed rejection",
                                       correction=correction))
    assert review.status_code == 200, review.text
    target = dict(environment_id="exibit-lab", namespace="boutique", service="shippingservice")
    params = dict(transaction_id=order, receipt_ref=last["receipt_ref"], rejected_event_id=last["event_id"],
                  order_revision=5)
    body = dict(target=target, parameters=params, kind="retry_shipping", environment_id="exibit-lab",
                evidence_version=1, incident_id=case["incident_id"], review_id=review.json()["review_id"])
    version = dict(plan_version=1)
    decision = dict(version, reason="Reviewed shipping rejection")
    for operation in ("block", "approve"):
        preview = post("actions/dry-run", body)
        assert preview.status_code == 200, preview.text
        action = "actions/"+preview.json()["action_id"]
        assert post(action+"/execute", version).status_code == 403
        assert post(action+"/"+operation, decision).status_code == 200
        if operation == "block":
            assert post(action+"/execute", version).status_code == 403 and not dispatched
        else:
            key = str(uuid4())
            assert post(action+"/execute", version, key).status_code == 202
            assert post(action+"/execute", version, key).status_code == 202
            assert len(dispatched) == 1
    retry_trace = uuid4().hex
    tracking = "TRACK-001"
    for seq, kind in enumerate(("SHIPPING_STARTED", "SHIPPING_SUCCEEDED", "ORDER_CONFIRMED"), 6):
        service, operation, dispatch, reason = STEPS[kind]
        if seq != 7:
            service = "lab-adapter"
            operation = "ShipOrder" if seq == 6 else "ConfirmOrder"
        event = dict(last, event_id=str(uuid4()), trace_id=retry_trace, sequence=seq,
                     retry_of=last["event_id"], service=service, operation=operation, event_type=kind,
                     tracking_ref=tracking if seq > 6 else None, dispatch_state=dispatch, reason_code=reason,
                     observed_at=datetime.now(timezone.utc).isoformat())
        assert send(client, event).status_code == 202
    remote = dict(transaction_id=order, payment_calls=1, shipment_count=1, tracking_ref=tracking,
                  confirmed=True, receipt_ref=last["receipt_ref"], dispatch_state="acknowledged", revision=8)
    operation = dict(action_id=dispatched[0]["action_id"], state="verified", result=remote,
                     evidence_refs=[last["event_id"], retry_trace])
    monkeypatch.setattr(shipping, "lab", lambda path: operation if path.startswith("/operations/") else remote)
    assert client.get("/api/v1/transactions/"+order, headers=READ).json()["exposure_minor"] == 3100
    assert post(action+"/verify", {}).json()["state"] == "verified"
    assert client.get("/api/v1/transactions/"+order, headers=READ).json()["exposure_minor"] == 0
    assert client.get("/api/v1/"+action+"/audit", headers=READ).json()["items"][-1]["state"] == "verified"


def test_refused_order_is_investigated_once_without_a_click(client, monkeypatch):
    from datetime import timedelta
    from app import investigations

    for name in ("GOOGLE_API_KEY", "LAB_ADAPTER_URL", "JAEGER_URL", "LOKI_URL", "PROMETHEUS_URL"):
        monkeypatch.delenv(name, raising=False)
    store = client.app.state.store

    def refuse(seconds):
        rows = [dict(e, observed_at=(datetime.fromisoformat(e["observed_at"])-timedelta(seconds=seconds)).isoformat())
                for e in events()]
        for event in rows:
            assert send(client, event).status_code == 202
        return investigations.case_id(rows[0]["transaction_id"])

    def case(key):
        return client.get("/api/v1/incidents/"+key, headers=READ).json()

    due, early, late = refuse(30), refuse(0), refuse(600)
    investigations.start_refused(store)
    assert case(due)["status"] == "awaiting_review" and case(due)["review"] is None
    assert case(early)["status"] == case(late)["status"] == "open"
    first = case(due)
    investigations.start_refused(store)
    assert case(due) == first
    assert client.get("/api/v1/actions", headers=READ).json()["items"] == []

    # A run that breaks is left for a person, so it can't use up the AI limit.
    tries = []

    async def broken(*args):
        tries.append(1)
        raise RuntimeError("lab gone")

    monkeypatch.setattr(investigations, "investigate", broken)
    failed = refuse(30)
    investigations.start_refused(store)
    investigations.start_refused(store)
    assert len(tries) == 1
    assert case(failed)["status"] == "open" and case(failed)["evidence_version"] == 2
