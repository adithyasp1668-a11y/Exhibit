"""V2 incidents: one per failure, investigated once, closed only when customers are settled."""

from __future__ import annotations

import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DatabaseError

from app.store import CaseStore
from app.v2 import base, tables
from app.v2.access import ConfigError
from app.v2.incidents import load_investigator
from app.v2.ledger import Ledger
from v2_lab import OLD, SOURCES, Lab

ROOT = Path(__file__).resolve().parents[2]
SETTLED = timedelta(seconds=20)
PROBE = {"dependency": "database", "check": "connection_refused", "trace_id": "1" * 32}


@pytest.fixture
def lab(monkeypatch, tmp_path):
    return Lab(monkeypatch, tmp_path)


def incidents(lab, who="alice", query=""):
    return lab.get(f"/incidents{query}", who).json()["items"]


# --- opening ---


def test_one_failure_is_one_incident_however_often_it_is_reported(lab):
    lab.event(1)
    assert incidents(lab) == []
    for _ in range(3):
        assert lab.event(2, "rejected", occurred_at="2026-12-29T09:00:00Z").status_code == 202
    found, = incidents(lab)
    assert (found["title"], found["status"], found["affected"], found["unresolved"]) == ("checkout: shipping rejected", "open", 1, 1)
    assert lab.audit() == [("Exhibit", "incident", "opened")]


def test_the_same_failure_of_other_orders_joins(lab):
    for tx in ("tx-1", "tx-2", "tx-3"):
        lab.event(1, tx=tx), lab.event(2, "rejected", tx=tx)
    lab.event(1, "rejected", tx="tx-4")  # another step is another failure
    assert sorted((i["step"], i["affected"]) for i in incidents(lab)) == [("payment", 1), ("shipping", 3)]


def test_simultaneous_failures_open_one_incident(lab):
    with ThreadPoolExecutor(8) as pool:
        answers = list(pool.map(lambda n: lab.event(1, "rejected", tx=f"tx-{n}").status_code, range(8)))
    assert answers == [202] * 8
    assert [i["affected"] for i in incidents(lab)] == [8]


def test_silence_and_gaps_open_nothing(lab):
    lab.event(1), lab.event(2, tx="tx-2")
    assert incidents(lab) == []
    assert [t["state"] for t in lab.get("/transactions?state=uncertain").json()["items"]] == ["uncertain"]


@pytest.mark.parametrize("status,problem", [("timed_out", "timed_out"), ("rejected", "rejected")])
def test_a_late_event_updates_the_transaction_but_not_the_incident(lab, status, problem):
    lab.event(2, status)  # arrives first
    lab.event(1)
    found, = incidents(lab)
    assert (found["problem"], found["affected"]) == (problem, 1)
    if status == "timed_out":
        lab.event(3, "succeeded")  # settles the timeout
        assert incidents(lab)[0]["unresolved"] == 0


def test_a_contradiction_is_kept_and_opens_an_incident(lab):
    lab.event(1), lab.event(2)
    assert lab.event(2, "rejected").status_code == 409
    assert incidents(lab) == []  # refused, so the transaction needs a person but no step failed
    assert lab.event(3, "rejected").status_code == 202
    assert incidents(lab)[0]["problem"] == "conflicting"


def test_environments_and_workspaces_stay_apart(lab):
    lab.event(1), lab.event(2, "rejected")
    assert lab.event(2, "rejected", source="production", event_id="other").status_code == 409
    found = lab.get("/transactions/checkout/tx-1").json()
    assert (found["environment"], found["state"], found["conflicts"]) == ("staging", "incomplete", [])
    lab.event(1, "rejected", tx="tx-9", source="production")
    assert sorted(i["environment"] for i in incidents(lab)) == ["production", "staging"]
    assert len(incidents(lab, query="?environment=production")) == 1
    assert incidents(lab, "bob") == []


# --- opened by monitoring ---


def ago(seconds):
    return (base.now() - timedelta(seconds=seconds)).isoformat()


def test_two_failed_checks_in_a_row_open_one_incident_without_a_transaction(lab):
    first = lab.reading()
    assert incidents(lab) == []
    second = lab.reading()
    lab.reading(), lab.reading()
    found, = incidents(lab)
    assert (found["title"], found["service"], found["workflow"], found["step"]) == ("catalog: requests fail", "catalog", None, None)
    assert (found["problem"], found["environment"], found["service_state"]) == ("request_failed", "staging", "failing")
    assert (found["business_state"], found["affected"]) == ("open", 0)  # nobody invents an order for it
    assert lab.get("/transactions").json()["total"] == 0
    opened, = lab.get("/audit").json()["items"]
    assert (opened["actor"], opened["result"], set(opened["data"]["evidence_ids"])) == ("Exhibit", "opened", {first, second})


@pytest.mark.parametrize("readings", [
    [{}],
    [{}, dict(healthy=True), {}],
    [{}, dict(source="billing")],  # one each from two sources
    [dict(kind="log"), dict(kind="metric"), dict(kind="trace")],  # none of them repeats what a customer does
    [dict(age=400), dict(age=390)],  # an outage from before the connection was back
    [dict(healthy=True), dict(age=20), dict(age=10)],  # delivered late, and it works again
], ids=["once", "not in a row", "two sources", "other kinds", "stale", "late"])
def test_one_lost_answer_or_old_news_opens_nothing(lab, readings):
    for given in readings:
        given = dict(given)
        lab.reading(observed_at=ago(given.pop("age", 0)), **given)
    assert incidents(lab) == []


def test_a_healthy_check_from_elsewhere_does_not_hide_an_outage(lab):
    for _ in range(2):
        lab.reading(), lab.reading(source="billing", healthy=True)
    assert len(incidents(lab)) == 1


def test_simultaneous_checks_open_one_incident_per_service(lab):
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda n: lab.reading(service=("catalog", "cart")[n % 2]), range(8)))
    assert sorted(i["service"] for i in incidents(lab)) == ["cart", "catalog"]


def test_a_monitored_service_belongs_to_its_environment_and_workspace(lab):
    lab.reading(), lab.reading(source="production")
    assert incidents(lab) == []
    lab.reading(source="production"), lab.reading(source="foreign"), lab.reading(source="foreign")
    assert [i["environment"] for i in incidents(lab)] == ["production"]
    theirs, = incidents(lab, "bob")
    assert [lab.get(f"/incidents/{theirs['incident_id']}", who).status_code for who in ("alice", "bob")] == [404, 200]


def test_a_source_that_moved_brings_no_failure_along(lab, monkeypatch):
    lab.reading()
    monkeypatch.setenv("EXHIBIT_V2_SOURCES", f"acme/monitor@production:{SOURCES['monitor']}")
    lab.start()
    lab.reading()
    assert incidents(lab) == []  # one failure in each environment
    lab.reading()
    assert [i["environment"] for i in incidents(lab)] == ["production"]


def test_a_service_snapshot_opens_nothing(lab):
    """It has no evidence ID and no revision, and only the newest one is kept."""
    for age in (20, 10, 0):
        assert lab.post("/service-snapshots", {"sampled_at": ago(age), "services": [
            {"service": "catalog", "requests_per_second": 2, "error_percent": 100, "p95_ms": 9}]}, "monitor").status_code == 202
    assert incidents(lab) == []


def test_a_snapshot_says_where_it_is_from_and_what_its_source_checked(lab):
    numbers = {"service": "catalog", "requests_per_second": None, "error_percent": 0, "p95_ms": 9, "unavailable": False}
    send = lambda source, *names: lab.post("/service-snapshots", {  # noqa: E731
        "sampled_at": ago(0), "services": [{**numbers, "service": name} for name in names]}, source)
    assert {send(source, "catalog", "cart").status_code for source in ("monitor", "production")} == {202}
    lab.reading(healthy=True)
    newest = lab.reading(healthy=True, probe={"dependency": "database", "check": "call_ok", "trace_id": "c" * 32})
    lab.reading(source="billing", healthy=True)
    lab.reading(service="search", healthy=True)
    lab.reading(kind="metric", healthy=None)
    metric = lab.reading(service="cart", kind="metric", healthy=None)
    live, monitor = lab.get("/service-snapshots").json()["sources"]
    assert (live["source"], live["environment"], live["observations"]) == ("live", "production", [])
    assert (monitor["source"], monitor["environment"]) == ("monitor", "staging")
    assert monitor["services"] == [numbers, {**numbers, "service": "cart"}]
    check, other = monitor["observations"]
    assert (other["evidence_id"], other["kind"]) == (metric, "metric")
    assert (check["evidence_id"], check["kind"], check["deployed_sha"]) == (newest, "request", OLD)
    assert (check["probe"]["dependency"], check["stale"]) == ("database", False)
    assert lab.get("/service-snapshots", "bob").json() == {"sources": []}
    assert send("monitor", "catalog").json()["stored"]
    refused = lab.post("/service-snapshots", {"sampled_at": ago(0), "environment": "production", "services": [numbers]}, "monitor")
    assert refused.status_code == 422


def test_a_snapshot_from_before_the_environment_was_kept_is_still_shown(lab):
    lab.post("/service-snapshots", {"sampled_at": ago(0), "services": [
        {"service": "catalog", "requests_per_second": 2, "error_percent": 0, "p95_ms": 9}]}, "monitor")
    lab.reading()
    with lab.api.app.state.store.engine.begin() as db:
        db.exec_driver_sql("UPDATE v2_service_snapshots SET data = json_remove(data, '$.environment')")
    shown, = lab.get("/service-snapshots").json()["sources"]
    assert (shown["environment"], shown["observations"], len(shown["services"])) == (None, [], 1)


def test_the_environments_of_a_workspace_are_listed(lab):
    listed = lambda who="alice": lab.get("/environments", who)  # noqa: E731
    assert listed().json() == {"workspace": "acme", "items": ["production", "staging"]}
    assert listed("bob").json() == {"workspace": "globex", "items": ["staging"]}
    assert (listed("eve").status_code, listed("monitor").status_code) == (403, 401)
    lab.policy(environment="canary")
    assert listed().json()["items"] == ["canary", "production", "staging"]
    (lab.folder / "policy.yaml").write_text("- [")
    lab.event(1)
    with lab.api.app.state.store.engine.begin() as db:  # as if its source had been removed since
        db.exec_driver_sql("UPDATE v2_transactions SET environment = 'retired'")
    assert listed().json()["items"] == ["production", "retired", "staging"]


def test_a_monitoring_incident_closes_when_requests_work_and_opens_again_later(lab):
    lab.reading(), lab.reading()
    first, = incidents(lab)
    close = lambda: lab.post(f"/incidents/{first['incident_id']}/close", {"reason": "The catalogue answers"})  # noqa: E731
    assert close().status_code == 409
    lab.reading(healthy=True)
    closed = close().json()
    assert (closed["status"], closed["service_state"], closed["business_state"]) == ("closed", "healthy", "open")
    lab.reading(), lab.reading()
    assert [i["status"] for i in incidents(lab)] == ["open", "closed"]


def test_failed_orders_stay_an_incident_of_their_own(lab):
    lab.incident(), lab.reading()
    assert sorted((i["title"], i["affected"]) for i in incidents(lab)) == [("catalog: requests fail", 0), ("checkout: shipping rejected", 1)]


def test_an_order_with_the_trace_of_the_check_is_the_same_failure(lab):
    """As Member 4's CustomWorks lab reports it: one refused request, sent as a reading and as a receipt."""
    trace = {**PROBE, "trace_id": "2" * 32}
    lab.reading(probe=trace), lab.event(1, "rejected", evidence_ref=f"trace://{trace['trace_id']}")
    lab.reading(probe=PROBE), lab.reading()
    assert [i["title"] for i in incidents(lab)] == ["checkout: payment rejected"]
    for _ in range(2):  # another service is not part of it, nor another environment or workspace with the same trace
        lab.reading(service="cart"), lab.reading(source="production", probe=trace), lab.reading(source="foreign", probe=trace)
    assert sorted(i["environment"] for i in incidents(lab)) == ["production", "staging", "staging"]
    assert [i["service"] for i in incidents(lab, "bob")] == ["catalog"]


def test_a_closed_order_hides_no_later_failure(lab):
    trace = {**PROBE, "trace_id": "2" * 32}
    lab.evidence = lab.reading(probe=trace)
    lab.event(1, "rejected", evidence_ref=f"trace://{trace['trace_id']}")
    incident = incidents(lab)[0]["incident_id"]
    assert lab.review(incident).status_code == 200
    seen = lab.get("/transactions/checkout/tx-1").json()["updated_at"]
    assert lab.post("/transactions/checkout/tx-1/review", {"outcome": "refunded", "evidence_ref": "refund://tx-1", "reason": "Paid back",
                                                           "seen_updated_at": seen}).status_code == 200
    lab.reading(healthy=True)
    assert lab.post(f"/incidents/{incident}/close", {"reason": "All done"}).json()["status"] == "closed"
    lab.reading(), lab.reading()
    assert [(i["title"], i["status"]) for i in incidents(lab)] == [("catalog: requests fail", "open"), ("checkout: payment rejected", "closed")]


def test_what_was_cited_stays_when_a_monitor_fills_the_list(lab, monkeypatch):
    lab.evidence = lab.reading()
    lab.reading()
    incident = incidents(lab)[0]["incident_id"]
    monkeypatch.setattr("app.v2.incidents.SHOWN", 5)
    newer = [lab.reading() for _ in range(6)]
    shown = lambda: [e["evidence_id"] for e in lab.get(f"/incidents/{incident}").json()["evidence"]]  # noqa: E731
    assert shown() == newer[:0:-1]
    assert lab.review(incident).status_code == 200
    assert shown() == [*newer[:1:-1], lab.evidence]


def test_member_4s_catalogue_watch_opens_an_incident(lab, monkeypatch, capsys):
    """Its own producer, mapping and delivery. Only the Docker project is replaced, because the test has none."""
    monkeypatch.syspath_prepend(str(ROOT))
    watch = pytest.importorskip("integration.hybrid.watch")
    results = iter([(200, True, 12), (500, False, 30), (None, None, None), (None, False, 4000)])  # the third could not look
    monkeypatch.setattr(watch, "catalogue", lambda repo: nullcontext(("exhibit-cw-test", [])))
    monkeypatch.setattr(watch, "read", lambda *_: next(results))
    watch.produce(None, 4, 0)
    for line in capsys.readouterr().out.splitlines():
        assert incidents(lab) == []
        assert watch.submit(lab.api, watch.request_evidence(json.loads(line)), headers={"Authorization": f"Bearer {SOURCES['monitor']}"})
    found, = incidents(lab)
    assert (found["service"], found["environment"]) == ("customworks-catalog-probe", "staging")


# --- observations ---


def test_a_reading_is_stored_once_and_never_replaced(lab):
    incident = lab.incident()
    lab.ahead = timedelta(days=2)
    same = dict(evidence_id="same", observed_at=base.now().isoformat())
    lab.reading(**same)
    again = lab.post("/observations", {"evidence_id": "same", "service": "catalog", "kind": "request", "fresh_for_s": 300,
                                       "observed_at": same["observed_at"], "healthy": True, "summary": "fine"}, "monitor")
    assert again.status_code == 409
    seen = [e for e in lab.get(f"/incidents/{incident}").json()["evidence"] if e["kind"] == "request"]
    assert seen[-1]["evidence_id"] == "observation:monitor/r-1" and seen[-1]["stale"]


@pytest.mark.parametrize("change", [
    {"environment": "production"}, {"workspace": "globex"}, {"observed_at": "2099-01-01T00:00:00Z"}, {"healthy": None},
    {"config": {"DB_PASSWORD": "hunter2"}}, {"config": {"URL": "postgres://u:p@host"}}, {"deployed_sha": "main"}, {"summary": ""},
    {"fresh_for_s": 86400}, {"probe": PROBE}, {"deployed_sha": OLD, "probe": {**PROBE, "trace_id": None}},
    {"deployed_sha": OLD, "probe": {**PROBE, "check": "reboot"}}, {"deployed_sha": OLD, "probe": {**PROBE, "value": 1}},
    {"deployed_sha": OLD, "probe": {**PROBE, "check": "dns_ok"}}, {"deployed_sha": OLD, "probe": {**PROBE, "check": "error_percent", "value": 101}},
])
def test_a_reading_outside_the_contract_is_refused_without_repeating_it(lab, change):
    body = {"evidence_id": "r", "service": "catalog", "kind": "request", "fresh_for_s": 60, "healthy": False,
            "observed_at": base.now().isoformat(), "summary": "x", **change}
    answer = lab.post("/observations", body, "monitor")
    assert answer.status_code == 422 and "hunter2" not in answer.text and "u:p" not in answer.text


def test_an_api_key_cannot_send_the_proof_for_a_change(lab):
    key = lab.post("/keys", {"source": "shop"}).json()["key"]
    lab.monkeypatch.setitem(SOURCES, "key", key)
    assert lab.event(1, source="key").status_code == 202
    answer = lab.post("/observations", {"evidence_id": "r", "service": "catalog", "kind": "request", "fresh_for_s": 60, "healthy": True,
                                        "observed_at": base.now().isoformat(), "summary": "fine"}, "key")
    assert answer.status_code == 403 and key not in answer.text


def test_secrets_in_a_summary_are_removed(lab):
    incident = lab.incident()
    lab.reading(summary="login failed, password=hunter2 for jane@example.com")
    assert not any(secret in lab.get(f"/incidents/{incident}").text for secret in ("hunter2", "jane@"))


# --- the investigation ---


class Investigator:
    def __init__(self, **changes):
        self.jobs, self.changes = [], changes

    def __call__(self, job):
        self.jobs.append(job)
        cited = [item.evidence_id for item in job.evidence if item.kind == "request"][:1]
        return {"incident_id": job.incident_id, "model": "fixture", "gaps": ["No trace"], "risk": "low", "findings": [
            {"service": "catalog", "summary": "The port is closed, token=abc", "supporting_ids": cited, "uncertainty": "One reading"}],
            **self.changes}


def test_an_incident_is_investigated_once(lab):
    incident = lab.incident()
    ask = lab.api.app.state.v2_incidents
    ask.investigator = found = Investigator()
    assert ask.investigate() == 0  # evidence of the same failure may still arrive
    lab.ahead = SETTLED
    with ThreadPoolExecutor(4) as pool:
        assert sum(pool.map(lambda _: ask.investigate(), range(4))) == 1
    lab.event(1, tx="tx-2"), lab.event(2, "rejected", tx="tx-2")
    lab.ahead = SETTLED * 3
    assert ask.investigate() == 0 and len(found.jobs) == 1
    assert {e.kind for e in found.jobs[0].evidence} == {"event", "request"}
    seen = lab.get(f"/incidents/{incident}").json()
    assert seen["investigation"]["status"] == "done" and seen["report"]["findings"][0]["service"] == "catalog"
    assert "abc" not in str(seen["report"])


def test_without_an_investigator_nobody_pretends_to_have_looked(lab):
    incident = lab.incident()
    lab.ahead = SETTLED
    assert lab.api.app.state.v2_incidents.investigate() == 0
    seen = lab.get(f"/incidents/{incident}").json()
    assert seen["report"] is None and seen["investigation"] == {
        "status": "waiting", "detail": "No investigator is connected, so nobody has looked yet."}


def raises(job):
    raise RuntimeError("secret detail")


async def later(job):
    return Investigator()(job)


@pytest.mark.parametrize("ask,status,words", [
    (raises, "failed", "RuntimeError"), (later, "done", ""), (lambda job: "a text", "failed", "outside the contract"),
    (Investigator(incident_id="other"), "failed", "another incident"),
    (Investigator(proposed_change={"type": "shell", "command": "rm -rf /"}), "failed", "outside the contract"),
    (Investigator(findings=[{"service": "catalog", "summary": "x", "supporting_ids": ["event:billing/invented"]}]), "failed", "not given"),
    (Investigator(findings=[]), "done", ""),
])
def test_only_a_grounded_report_is_kept(lab, ask, status, words):
    incident = lab.incident()
    lab.api.app.state.v2_incidents.investigator = ask
    lab.ahead = SETTLED
    assert lab.api.app.state.v2_incidents.investigate() == 1
    seen = lab.get(f"/incidents/{incident}").json()
    assert seen["investigation"]["status"] == status and words in seen["investigation"]["detail"]
    assert "secret detail" not in str(seen) and (seen["report"] is None) == (status == "failed")
    if ask is not later:
        accepted = lab.post(f"/incidents/{incident}/review", {"decision": "accept", "reason": "It fits"})
        assert accepted.status_code == 409  # nothing was found, so there is nothing to accept


def test_confidence_is_the_investigators_own_word_or_nothing(lab):
    finding = {"service": "catalog", "summary": "The port is closed"}
    ask = lab.api.app.state.v2_incidents
    seen = []
    for tx, said in (("tx-1", {}), ("tx-2", {"confidence": "low"}), ("tx-3", {"confidence": 0.9})):
        lab.event(1, tx=tx), lab.event(2, "rejected", tx=tx)
        incident = lab.get("/incidents?status=open").json()["items"][0]["incident_id"]
        lab.reading(healthy=True)
        ask.investigator = Investigator()
        ask.investigator.changes = {"findings": [{**finding, "supporting_ids": [f"event:billing/{tx}-2"], **said}]}
        lab.ahead += SETTLED
        assert ask.investigate() == 1
        found = lab.get(f"/incidents/{incident}").json()
        seen.append((found["investigation"]["status"], found["report"] and found["report"]["findings"][0]["confidence"]))
        updated = lab.get(f"/transactions/checkout/{tx}").json()["updated_at"]
        lab.post(f"/transactions/checkout/{tx}/review", {"outcome": "completed", "evidence_ref": "receipt://1", "reason": "It was sent",
                                                         "seen_updated_at": updated})
        assert lab.post(f"/incidents/{incident}/close", {"reason": "It was sent"}).status_code == 200
    assert seen == [("done", None), ("done", "low"), ("failed", None)]


def test_a_restart_does_not_investigate_twice(lab):
    lab.incident()
    lab.ahead = SETTLED
    lab.api.app.state.v2_incidents._claim()
    lab.start()
    lab.api.app.state.v2_incidents.investigator = Investigator()
    assert lab.api.app.state.v2_incidents.investigate() == 0
    assert incidents(lab)[0]["investigation"]["status"] == "failed"


def test_a_wrong_investigator_setting_stops_the_start():
    assert load_investigator("") is None
    for name in ("nowhere:run", "json:nothing", "json", "json:__name__"):
        with pytest.raises(ConfigError):
            load_investigator(name)


def probe(lab, check, **changes):
    return lab.reading(kind="trace" if "call" in check or "connection" in check else "metric", healthy=None, config={}, summary=check,
                       deployed_sha=changes.pop("deployed_sha", OLD), probe={**PROBE, "check": check, **changes})


def ask_member3(lab, opened=Lab.incident):
    """Member 3's own rules, as EXHIBIT_V2_INVESTIGATOR=app.v2.investigator:member3 runs them."""
    if not (ROOT / "member3" / "v2_investigation").is_dir():
        pytest.skip("member3/v2_investigation is not in this checkout")
    lab.api.app.state.v2_incidents.investigator = load_investigator("app.v2.investigator:member3")
    incident = opened(lab)

    def answer():
        lab.ahead = SETTLED
        assert lab.api.app.state.v2_incidents.investigate() == 1
        return lab.get(f"/incidents/{incident}").json()
    return answer


@pytest.mark.parametrize("check,service", [("endpoints_ready", "database"), ("dns_ok", "catalog"), ("auth_ok", "catalog")])
def test_member_3_finds_the_cause_in_the_probes(lab, check, service):
    answer = ask_member3(lab)
    cited = {probe(lab, "connection_refused"), probe(lab, check, value=0)}
    probe(lab, check, value=0, dependency="cache")  # another pair
    seen = answer()
    assert seen["investigation"] == {"status": "done", "detail": ""} and seen["report"]["proposed_change"] is None
    finding, = seen["report"]["findings"]
    assert finding["service"] == service and set(finding["supporting_ids"]) == cited
    assert lab.post(f"/incidents/{seen['incident_id']}/review", {"decision": "accept", "reason": "It fits"}).status_code == 200


def monitored(lab):
    lab.reading(), lab.reading()
    return incidents(lab)[0]["incident_id"]


def test_member_3_looks_into_a_monitoring_incident(lab):
    answer = ask_member3(lab, monitored)
    rules, jobs = lab.api.app.state.v2_incidents.investigator, []
    lab.api.app.state.v2_incidents.investigator = lambda job: jobs.append(job) or rules(job)
    cited = {probe(lab, "connection_refused"), probe(lab, "endpoints_ready", value=0)}
    seen = answer()
    job, = jobs
    assert (job.service, job.workflow, job.step, job.problem) == ("catalog", None, None, "request_failed")
    assert {e.evidence_id for e in job.evidence} == {e["evidence_id"] for e in seen["evidence"]} > cited  # what sources sent
    finding, = seen["report"]["findings"]
    assert (finding["service"], set(finding["supporting_ids"]), seen["report"]["model"]) == ("database", cited, None)


def test_member_3_keeps_what_speaks_against_a_cause(lab):
    answer = ask_member3(lab)
    for _ in range(12):  # a busy source must not make the report too long
        probe(lab, "call_failed"), probe(lab, "endpoints_ready", value=0)
    against = probe(lab, "endpoints_ready", value=1)
    report = answer()["report"]
    assert report["findings"][0]["conflicting_ids"] == [against] and "Some readings contradict each other." in report["gaps"]


@pytest.mark.parametrize("readings", [[], [("endpoints_ready", dict(value=0))], [("connection_refused", dict(deployed_sha="c" * 40))]])
def test_member_3_names_no_cause_without_enough_evidence(lab, readings):
    answer = ask_member3(lab)
    for check, changes in readings:
        probe(lab, check, **changes)
    seen = answer()
    assert seen["investigation"]["status"] == "done" and seen["report"]["findings"] == [] and seen["report"]["gaps"]


# --- people ---


def test_readings_from_elsewhere_are_neither_shown_nor_accepted(lab):
    elsewhere = [lab.reading(source="foreign"), lab.reading(source="production")]  # another workspace, another environment
    incident = lab.incident()
    seen = lab.get(f"/incidents/{incident}").json()["evidence"]
    assert [e["evidence_id"] for e in seen if e["kind"] != "event"] == [lab.evidence]
    for lab.evidence in elsewhere:
        assert lab.review(incident).status_code == 422


def test_a_correction_needs_evidence_of_this_incident(lab):
    incident = lab.incident()
    lab.evidence = "observation:monitor/invented"
    assert lab.review(incident).status_code == 422
    assert lab.post(f"/incidents/{incident}/review", {"decision": "correct", "reason": "No cause given"}).status_code == 422


def test_an_incident_closes_only_when_every_customer_is_settled(lab):
    incident = lab.incident()
    assert lab.review(incident).status_code == 200
    close = lambda: lab.post(f"/incidents/{incident}/close", {"reason": "All done"})  # noqa: E731
    refused = close()
    assert refused.status_code == 409 and "1 of 1 affected" in refused.json()["message"] and "still fails" in refused.json()["message"]
    seen = lab.get("/transactions/checkout/tx-1").json()
    given = {"outcome": "refunded", "evidence_ref": "refund://tx-1", "reason": "The customer got the money back",
             "seen_updated_at": seen["updated_at"]}
    settled = lab.post("/transactions/checkout/tx-1/review", given).json()
    assert settled["settled"] and settled["state"] == "incomplete" and settled["outcome"]["recorded_by"] == "alice"
    assert incidents(lab)[0]["business_state"] == "settled"
    assert close().status_code == 409  # customers are fine, the service is not
    lab.reading(healthy=True)
    assert close().json()["status"] == "closed"
    lab.event(1, tx="tx-2"), lab.event(2, "rejected", tx="tx-2")
    assert [i["status"] for i in incidents(lab)] == ["open", "closed"]


def test_a_recorded_outcome_lapses_with_new_evidence(lab):
    lab.incident()
    seen = lab.get("/transactions/checkout/tx-1").json()["updated_at"]
    given = {"outcome": "completed", "evidence_ref": "receipt://tx-1", "reason": "Shipped by hand", "seen_updated_at": seen}
    assert lab.post("/transactions/checkout/tx-1/review", given).status_code == 200
    lab.event(3)
    found = lab.get("/transactions/checkout/tx-1").json()
    assert not found["settled"] and found["outcome"] is None
    assert lab.post("/transactions/checkout/tx-1/review", given).status_code == 409


@pytest.mark.parametrize("status,failing", [("rejected", ["fresh_outcome"]),
                                            ("timed_out", ["explicit_rejection", "known_outcome", "fresh_outcome"])])
def test_a_retry_is_never_offered_and_says_why(lab, status, failing):
    lab.event(1), lab.event(2, status)
    found = lab.get("/transactions/checkout/tx-1").json()["retry"]
    assert not found["allowed"] and [c["check"] for c in found["checks"] if not c["ok"]] == failing


def test_ids_of_another_workspace_are_unknown(lab):
    incident = lab.incident()
    assert lab.get(f"/incidents/{incident}", "bob").status_code == 404
    assert lab.review(incident, who="bob").status_code == 404
    assert lab.post(f"/incidents/{incident}/close", {"reason": "Not mine"}, "bob").status_code == 404
    assert lab.get("/audit", "bob").json()["items"] == []
    for path in ("/incidents", f"/incidents/{incident}", "/plans", "/audit", "/policy/staging"):
        assert lab.get(path, "eve").status_code == 403 and lab.get(path, "monitor").status_code == 401


def test_roles_are_enforced(lab, monkeypatch):
    incident = lab.incident()
    monkeypatch.setenv("EXHIBIT_ROLES", "alice:viewer,carol:operator")
    assert lab.get(f"/incidents/{incident}").status_code == 200
    assert lab.review(incident).status_code == 403 and lab.review(incident, who="carol").status_code == 403


# --- the database ---


def test_the_audit_trail_cannot_be_changed(lab):
    lab.incident()
    for change in ("UPDATE v2_audit SET actor = 'x'", "DELETE FROM v2_audit"):
        with pytest.raises(DatabaseError), lab.api.app.state.store.engine.begin() as db:
            db.execute(text(change))


def test_an_older_database_is_upgraded_and_still_works_with_older_code(tmp_path):
    path = str(tmp_path / "old.db")
    with sqlite3.connect(path) as db:
        db.executescript("""
            CREATE TABLE v2_workflows (id TEXT, version INTEGER, data TEXT, PRIMARY KEY (id, version));
            CREATE TABLE v2_transactions (workspace TEXT, workflow TEXT, transaction_id TEXT, version INTEGER NOT NULL,
                updated_at TEXT NOT NULL, PRIMARY KEY (workspace, workflow, transaction_id));
            INSERT INTO v2_workflows VALUES ('checkout', 1, '{"id":"checkout","version":1,"steps":["payment","shipping"]}');
            INSERT INTO v2_transactions VALUES ('acme', 'checkout', 'tx-1', 1, '2026-12-28T09:00:00+00:00');""")
    db.close()
    ledger = Ledger(CaseStore(path).engine)
    found, = ledger.list("acme", 10, 0, ["in_progress"])["items"]
    assert (found["environment"], found["state"]) == ("default", "in_progress")
    with sqlite3.connect(path) as db:  # as the code from before would write
        db.execute("INSERT INTO v2_transactions (workspace, workflow, transaction_id, version, updated_at) VALUES "
                   "('acme', 'checkout', 'tx-2', 1, '2026-12-28T10:00:00+00:00')")
    db.close()
    assert Ledger(CaseStore(path).engine).list("acme", 10, 0, ["in_progress"])["total"] == 2
    with sqlite3.connect(path) as db:
        db.execute("INSERT INTO v2_schema VALUES (99)")
    db.close()
    with pytest.raises(tables.NewerSchema):
        Ledger(CaseStore(path).engine)


def test_a_version_2_database_keeps_its_incidents_and_takes_monitoring(lab):
    old = lab.incident()
    lab.api.app.state.store.engine.dispose()
    with sqlite3.connect(lab.folder / "v2.db") as db:  # back to how version 2 looked
        db.executescript("""
            DROP INDEX v2_one_open_incident;
            ALTER TABLE v2_incidents DROP COLUMN service;
            CREATE UNIQUE INDEX v2_one_open_incident ON v2_incidents (workspace, environment, workflow, step) WHERE closed_at IS NULL;
            UPDATE v2_schema SET version = 2;""")
    db.close()
    lab.start(), lab.start()  # a second start has nothing left to do
    for service in ("catalog", "cart"):
        lab.reading(service=service), lab.reading(service=service)
    lab.event(1, tx="tx-2"), lab.event(2, "rejected", tx="tx-2")
    assert sorted((i["title"], i["affected"]) for i in incidents(lab)) == [
        ("cart: requests fail", 0), ("catalog: requests fail", 0), ("checkout: shipping rejected", 2)]
    assert lab.get(f"/incidents/{old}").json()["service"] is None


def test_v2_and_automatic_fixes_do_not_run_together(lab, monkeypatch):
    monkeypatch.setenv("EXHIBIT_AUTOPILOT", "1")
    with pytest.raises(ConfigError, match="person for every change"):
        lab.start()


def test_a_source_has_one_environment(lab, monkeypatch):
    monkeypatch.setenv("EXHIBIT_V2_SOURCES", f"acme/a@staging:{SOURCES['billing']},acme/a@production:{SOURCES['monitor']}")
    with pytest.raises(ConfigError, match="two environments"):
        lab.start()
