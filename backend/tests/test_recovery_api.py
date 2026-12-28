"""The recovery figures for the website: they must agree with the records, and never call an unshipped order recovered."""
from datetime import datetime

import pytest
from checkout_lab import REFUSED, connect, now, shipping_case
from fastapi.testclient import TestClient
from sqlalchemy import select
from test_watch import RESTART, Ward

from app import action_api, recovery_api
from app import records as r
from app.factory import create_app
from app.schemas import SettleIn
from app.store import CaseStore

HEADERS = {"Authorization": "Bearer " + "a" * 32}


@pytest.fixture
def lab(tmp_path, monkeypatch):
    monkeypatch.setenv("EVENT_TOKEN", "b" * 32)
    monkeypatch.setenv("ALERTMANAGER_TOKEN", "c" * 32)
    monkeypatch.setenv("EXHIBIT_REVIEWERS", "operator:" + "a" * 32)
    monkeypatch.setenv("EXHIBIT_SIMULATOR_URL", "")
    client = TestClient(create_app(store=CaseStore(str(tmp_path / "recovery.db"))))
    return connect(monkeypatch, tmp_path, client, HEADERS, "b" * 32)


def confirm(lab):
    action_api.confirm_restored(lab.client.app.state.store)


def texts(found):
    return [entry["text"] for entry in found["timeline"]]


def test_nothing_happened_yet(lab):
    found = lab.get("recovery").json()
    assert found["items"] == [] and found["exposure"] == [] and found["next_cursor"] is None
    figures = found["statistics"]
    assert figures.pop("average_service_restoration_s") is None and figures.pop("average_business_recovery_s") is None
    assert figures.pop("average_recovery_gap_s") is None and figures.pop("longest_running_gap_s") is None
    assert set(figures.values()) == {0}
    assert lab.client.get("/api/v1/recovery").status_code == 401
    assert lab.get("recovery/unknown").status_code == 404


def test_a_healthy_service_does_not_recover_the_order(lab):
    order = lab.order()["transaction_id"]
    lab.healthy = False
    confirm(lab)
    row, = lab.get("recovery").json()["items"]
    assert row["incident_id"] == shipping_case(order)
    assert row["service_restored_at"] is None and row["business_state"] == "open" and row["business_recovered_at"] is None

    lab.healthy = True
    confirm(lab)
    found = lab.get("recovery").json()
    row, = found["items"]
    assert row["service_restored_at"] and row["service_restored_source"] == "shipping_check"
    assert 110 <= row["service_restored_after_s"] <= 130
    assert row["business_state"] == "open" and row["business_recovered_at"] is None
    money = dict(currency="USD", amount_minor=2500, incomplete_count=1, uncertain_count=0, eligible_count=1, recovered_minor=0)
    assert found["exposure"] == row["exposure"] == [money]
    assert found["statistics"]["waiting_for_business"] == found["statistics"]["services_restored"] == 1
    assert found["exposure"][0]["amount_minor"] == lab.get("orders").json()["exposure_minor"]

    confirm(lab)
    assert lab.get("recovery").json()["items"][0] == row  # noted once, with the first time


def seconds(start, end):
    return round((datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds())


def test_the_recovery_gap_runs_until_the_last_customer_has_their_order(lab):
    order = lab.order(ago=300)["transaction_id"]
    lab.healthy = False
    confirm(lab)
    row, = lab.get("recovery").json()["items"]
    assert (row["recovery_gap_s"], row["recovery_gap_running"], row["orders_open"]) == (None, False, 1)  # not healthy yet

    lab.healthy = True
    confirm(lab)
    since = now()
    with lab.client.app.state.store.engine.begin() as db:  # the service has been healthy for two minutes
        for seq, data in db.execute(select(r.events.c.seq, r.events.c.data).where(r.events.c.name == "verification.updated")).all():
            db.execute(r.events.update().where(r.events.c.seq == seq).values(data=dict(data, occurred_at=now(120))))
    found = lab.get("recovery").json()
    row, = found["items"]
    assert row["recovery_gap_running"] and 118 <= row["recovery_gap_s"] <= 125
    assert row["oldest_open_order"]["transaction_id"] == order
    assert seconds(lab.journal[order][2]["observed_at"], row["oldest_open_order"]["since"]) == 0  # when it was paid
    assert found["statistics"]["longest_running_gap_s"] == row["recovery_gap_s"]
    assert found["statistics"]["recovery_gaps"] == 0 and found["statistics"]["average_recovery_gap_s"] is None

    action = lab.prepare(order)
    lab.decide(action), lab.execute(action), lab.finish_retry(order, ago=20)
    took = seconds(since, now())  # a slow computer needs more than a moment for these steps
    assert lab.get("recovery").json()["items"][0]["recovery_gap_running"]  # shipped, but nobody verified it
    assert lab.post(action + "/verify").json()["state"] == "verified"
    found = lab.get("recovery").json()
    row, = found["items"]
    assert not row["recovery_gap_running"] and row["orders_open"] == 0 and row["oldest_open_order"] is None
    assert row["recovery_gap_s"] == seconds(row["service_restored_at"], row["business_recovered_at"]) and 98 <= row["recovery_gap_s"] <= 102 + took
    figures = found["statistics"]
    assert (figures["recovery_gaps"], figures["average_recovery_gap_s"], figures["longest_running_gap_s"]) == (1, row["recovery_gap_s"], None)


@pytest.mark.parametrize("restored,state,recovered,seen,gap", [
    ("10:08", "recovered", "10:37", None, (1740, False)),  # the example in docs/EXHIBIT_V2.md
    ("10:08", "recovered", "10:05", None, (0, False)),  # customers were first
    ("10:08", "open", None, "10:20", (720, True)),
    ("10:08", "manual_review", None, "10:20", (720, True)),
    ("10:08", "open", None, "10:01", (None, False)),  # nobody looked at customers since the service came back
    ("10:08", "open", None, None, (None, False)),
    ("10:08", "unknown", None, "10:20", (None, False)),
    ("10:08", "not_affected", None, "10:20", (None, False)),
    (None, "recovered", "10:37", None, (None, False)),
])
def test_the_gap_is_never_guessed(restored, state, recovered, seen, gap):
    def at(clock):
        return clock and f"2026-12-28T{clock}:00.000Z"

    assert recovery_api._gap(at(restored), state, at(recovered), at(seen)) == gap


def test_a_reading_too_soon_after_the_refusal_proves_nothing(lab):
    lab.order(ago=30)
    confirm(lab)
    assert lab.get("recovery").json()["items"][0]["service_restored_at"] is None


def test_an_order_that_was_shipped_after_all(lab):
    order = lab.order()["transaction_id"]
    confirm(lab)
    action = lab.prepare(order)
    assert lab.decide(action).status_code == 200 and lab.execute(action).status_code == 202
    waiting = lab.get("recovery").json()
    assert waiting["statistics"]["fixes_run"] == waiting["statistics"]["fixes_unconfirmed"] == 1
    confirmed = lab.finish_retry(order)
    assert lab.get("recovery").json()["items"][0]["business_state"] == "open"  # shipped, but nobody verified it
    assert lab.post(action + "/verify").json()["state"] == "verified"

    found = lab.get("recovery").json()
    row, = found["items"]
    assert row["business_state"] == "recovered" and row["status"] == "resolved"
    assert datetime.fromisoformat(row["service_restored_at"]) < datetime.fromisoformat(row["business_recovered_at"])
    assert abs((datetime.fromisoformat(row["business_recovered_at"]) - datetime.fromisoformat(confirmed["observed_at"])).total_seconds()) < 0.01
    assert row["exposure"][0]["amount_minor"] == 0 and row["exposure"][0]["recovered_minor"] == 2500
    figures = found["statistics"]
    assert (figures["orders_affected"], figures["orders_recovered"], figures["orders_open"]) == (1, 1, 0)
    assert figures["businesses_recovered"] == figures["fixes_worked"] == 1 and figures["waiting_for_business"] == 0

    story = lab.get("recovery/" + row["incident_id"]).json()
    assert {key: story[key] for key in row} == row
    times = [datetime.fromisoformat(entry["occurred_at"]) for entry in story["timeline"]]
    assert times == sorted(times)
    steps = texts(story)
    told = ["Payment taken", "Shipment refused before it was sent", "shippingservice is healthy again", "Cause corrected",
            "Shipping retry approved", "Shipment requested again", "Shipping retry verified"]
    assert [step for step in steps if step in told] == told  # in this order, and the payment only once
    approved = next(e for e in story["timeline"] if e["text"] == "Shipping retry approved")
    assert approved["actor_id"] == "operator" and approved["reason"] == "Reviewed shipping rejection"
    assert approved["transaction_id"] == order and approved["action_id"] == action.split("/")[1]
    assert "Customers have what they paid for" in steps


def test_an_earlier_healthy_reading_does_not_close_the_case(lab):
    order = lab.order()["transaction_id"]
    confirm(lab)
    action = lab.prepare(order)
    lab.decide(action), lab.execute(action), lab.finish_retry(order)
    lab.healthy = False
    assert lab.post(action + "/verify").json()["verification"] == dict(service_state="unknown", transaction_state="recovered")
    row, = lab.get("recovery").json()["items"]
    assert row["status"] == "partially_recovered" and row["business_state"] == "recovered"
    first = row["service_restored_at"]

    lab.healthy = True
    action_api.reconcile_pending(lab.client.app.state.store)
    row, = lab.get("recovery").json()["items"]
    assert row["status"] == "resolved" and row["service_restored_at"] == first


def test_an_unclear_shipment_is_never_recovered(lab):
    lab.order(REFUSED[:4] + ("SHIPPING_OUTCOME_UNKNOWN",))
    found = lab.get("recovery").json()
    assert found["exposure"][0]["uncertain_count"] == 1 and found["exposure"][0]["eligible_count"] == 0
    assert found["statistics"]["orders_uncertain"] == found["statistics"]["orders_open"] == 1


def test_an_order_that_went_well(lab):
    paid = lab.order(REFUSED[:4])
    assert lab.get("recovery").json()["exposure"][0]["amount_minor"] == 2500  # paid, and not shipped yet
    shipped = lab.event("SHIPPING_SUCCEEDED", paid, tracking_ref="TRACK-009")
    assert lab.send(shipped).status_code == lab.send(lab.event("ORDER_CONFIRMED", shipped)).status_code == 202
    found = lab.get("recovery").json()
    assert found["exposure"][0]["amount_minor"] == 0 and found["statistics"]["orders_affected"] == 0 and found["items"] == []


def test_alerts_that_ended(lab):
    def deliver(status, name, ended=None):
        alert = dict(status=status, fingerprint=name, startsAt="2026-12-27T12:00:00Z", endsAt=ended or "0001-01-01T00:00:00Z",
                     labels=dict(service="checkoutservice", environment_id="exibit-lab", alertname=name, trace_id="1" * 32))
        reply = lab.client.post("/api/v1/alerts/webhook", json=dict(alerts=[alert]), headers={"Authorization": "Bearer " + "c" * 32})
        assert reply.status_code == 202, reply.text

    deliver("firing", "Errors")
    deliver("firing", "Slow")
    deliver("resolved", "Errors", "2026-12-27T12:04:00Z")
    row, = lab.get("recovery").json()["items"]
    assert row["service_restored_at"] is None  # one alert is still firing
    deliver("resolved", "Slow", "2026-12-27T12:07:00Z")
    row, = lab.get("recovery").json()["items"]
    assert (row["service_restored_at"], row["service_restored_source"]) == ("2026-12-27T12:07:00.000Z", "alerts_ended")
    assert row["service_restored_after_s"] == 420
    assert row["business_state"] == "unknown" and row["exposure"] == []  # no order is linked, so nothing is claimed
    assert texts(lab.get("recovery/" + row["incident_id"]).json())[-1] == "checkoutservice is healthy again"


def test_pages(lab):
    orders = [lab.order(ago=200 - 10 * i)["transaction_id"] for i in range(3)]
    first = lab.get("recovery", limit=2).json()
    assert [i["incident_id"] for i in first["items"]] == [shipping_case(o) for o in orders[:0:-1]]
    rest = lab.get("recovery", limit=2, cursor=first["next_cursor"]).json()
    assert [i["incident_id"] for i in rest["items"]] == [shipping_case(orders[0])] and rest["next_cursor"] is None
    assert rest["statistics"] == first["statistics"] and first["statistics"]["incidents"] == 3


# -- incidents with a proposed command, on the simulator ------------------------------------------


@pytest.fixture
def ward(tmp_path, simulator, monkeypatch):
    return Ward(tmp_path / "commands.db", simulator, monkeypatch)


def ask(ward, monkeypatch, path=""):
    monkeypatch.setenv("EXHIBIT_REVIEWERS", "operator:" + "a" * 32)
    return TestClient(create_app(store=ward.svc.store)).get("/api/v1/recovery" + path, headers=HEADERS).json()


def test_a_command_that_worked(ward, monkeypatch):
    case = ward.fixed()
    assert ask(ward, monkeypatch)["statistics"]["fixes_unconfirmed"] == 1
    ward.until(330)
    found = ask(ward, monkeypatch, "/" + case)
    watched = ward.watch(case)
    assert datetime.fromisoformat(found["service_restored_at"]) == datetime.fromisoformat(watched.healthy_since).replace(
        microsecond=datetime.fromisoformat(watched.healthy_since).microsecond // 1000 * 1000)
    assert found["service_restored_source"] == "recovery_watch" and found["service_restored_after_s"] > 0
    assert found["business_state"] == "recovered" and found["business_recovered_at"] and found["exposure"] == []
    assert found["recovery_gap_s"] == max(0, seconds(found["service_restored_at"], found["business_recovered_at"])) and not found["recovery_gap_running"]
    assert "Customers' requests stopped failing" in texts(found) and watched.summary in texts(found)
    figures = ask(ward, monkeypatch)["statistics"]
    assert (figures["fixes_run"], figures["fixes_worked"], figures["services_restored"], figures["businesses_recovered"]) == (1, 1, 1, 1)


def test_a_command_that_did_not_help(ward, monkeypatch):
    case = ward.fixed(command=RESTART)
    ward.until(300)
    found = ask(ward, monkeypatch)
    row, = found["items"]
    assert row["service_restored_at"] is None and row["business_state"] == "open"
    assert found["statistics"]["fixes_failed"] == 1 and found["statistics"]["waiting_for_business"] == 0

    step = next(t for t in ward.svc.transactions(case) if t.kind == "execute")
    ward.svc.settle(step.id, SettleIn(result="recovered", note="Looked at the shop"), "bob")
    row, = ask(ward, monkeypatch)["items"]
    assert row["service_restored_source"] == "reviewer" and row["service_restored_at"]
