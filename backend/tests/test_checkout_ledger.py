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
    case,=client.get("/api/incidents").json()
    assert case["id"]==info["items"][0]["incident_id"]
    assert client.get("/api/transactions").json()==[]
    assert send(client,dict(data[-1],amount_minor=3300)).status_code==409
    order,=client.get("/api/v1/orders",headers=READ).json()["items"]
    assert order["state"]=="manual_review" and order["amount_minor"]==3100
    assert client.post("/api/v1/orders/"+order["transaction_id"]+"/preview",headers=READ).status_code==409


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
