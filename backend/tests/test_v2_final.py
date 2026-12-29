"""The final integration contract: connection, key limits, verified solutions, model usage and the sandbox.

Member 3's module and Member 4's adapter are stand-ins here. They follow docs/contracts/final-integration.md.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from dataclasses import dataclass
from datetime import timedelta
from types import SimpleNamespace

import httpx
import pytest
import yaml

from app.v2 import base, sandbox, tables
from app.v2.access import ConfigError
from app.v2.contract import Finding, Report, Usage
from v2_lab import FIX, NEW, OLD, PEOPLE, SOURCES, Lab

ADAPTER = "s" * 40
MARK = {"version": "test-1", "value": "f" * 64, "parts": {"service": "catalog", "key": "DB_PORT"}}


@pytest.fixture
def lab(monkeypatch, tmp_path):
    return Lab(monkeypatch, tmp_path)


def refused(answer, words, status=409):
    assert answer.status_code == status and words in answer.json()["message"], answer.text


# --- connection and keys ---


def key(lab, **changes):
    answer = lab.post("/keys", {"source": "shop", **changes})
    assert answer.status_code == 201, answer.text
    return answer.json()


def send(lab, secret, path, body):
    return lab.api.post(f"/api/v2{path}", json=body, headers={"Authorization": f"Bearer {secret}"})


def event(tx="tx-9", status="rejected"):
    return {"event_id": f"{tx}-1", "transaction_id": tx, "workflow": "checkout", "workflow_version": 1, "sequence": 1,
            "operation": "payment", "status": status, "occurred_at": "2026-12-29T10:00:00Z", "evidence_ref": f"receipt://{tx}/1"}


def snapshot():
    return {"sampled_at": base.now().isoformat(), "services": [
        {"service": "storefront", "requests_per_second": 1, "error_percent": 0, "p95_ms": 20}]}


def at(lab, environment, who="alice"):
    body = lab.get("/connection", who).json()
    return next(item for item in body["environments"] if item["environment"] == environment)


def test_allowed_is_not_the_same_as_received(lab):
    before = {c["name"]: c for c in at(lab, "staging")["capabilities"]}
    assert len(before) == 8 and before["business_events"]["granted"] and before["logs"]["granted"]
    assert all(c["last_received_at"] is None for c in before.values())
    lab.event(1), lab.reading()
    now = at(lab, "staging")
    after = {c["name"]: bool(c["last_received_at"]) for c in now["capabilities"]}
    assert after == {"metrics": False, "business_events": True, "request_checks": True, "logs": False, "traces": False,
                     "configuration": True, "repository_access": False, "approved_execution": False}
    assert {s["source"]: s["status"] for s in now["sources"]} == {"billing": "receiving", "monitor": "receiving"}
    service, = now["services"]
    assert (service["service"], service["healthy"], service["stale"]) == ("catalog", False, False)
    lab.ahead += timedelta(minutes=10)
    later = at(lab, "staging")
    assert {s["status"] for s in later["sources"]} == {"quiet"} and later["services"][0]["stale"]


def test_the_connection_shows_the_real_limits_and_no_secret(lab):
    made = key(lab, environment="staging", permissions=["events"])
    shown = lab.get("/connection").text
    assert made["key"] not in shown and not any(token in shown for token in (*SOURCES.values(), *PEOPLE.values(), "x" * 40))
    assert at(lab, "production")["profile"] == "observe"
    for change, granted in (({}, True), ({"mode": "recommend"}, False), ({"executor": None}, False), ({"services": []}, False)):
        lab.policy(**change)
        found = at(lab, "staging")
        assert found["profile"] == change.get("mode", "controlled")
        assert next(c["granted"] for c in found["capabilities"] if c["name"] == "approved_execution") is granted
    foreign = lab.get("/connection", "bob").json()
    assert foreign["workspace"] == "globex" and "shop" not in json.dumps(foreign)
    assert lab.api.get("/api/v2/connection").status_code == 401


def test_a_key_sends_only_what_it_may_and_where_it_belongs(lab):
    made = key(lab, environment="staging", permissions=["events"])
    assert (made["environment"], made["permissions"]) == ("staging", ["events"])
    assert send(lab, made["key"], "/events", event()).status_code == 202
    assert lab.get("/transactions/checkout/tx-9").json()["environment"] == "staging"
    refused(send(lab, made["key"], "/service-snapshots", snapshot()), "may not send service snapshots", 403)
    refused(lab.post("/keys", {"source": "shop", "environment": "production"}), "another environment")
    lab.post(f"/keys/{made['id']}/revoke")
    assert send(lab, made["key"], "/events", event("tx-10")).status_code == 401
    assert "shop" not in [s["source"] for s in at(lab, "staging")["sources"]]


def test_a_key_can_never_prove_a_recovery(lab):
    made = key(lab, environment="staging")
    body = {"evidence_id": "r-1", "service": "catalog", "kind": "request", "fresh_for_s": 60, "observed_at": "2026-12-29T10:00:00Z",
            "healthy": True, "summary": "fine"}
    refused(send(lab, made["key"], "/observations", body), "can't send observations", 403)
    assert lab.post("/keys", {"source": "x", "permissions": ["observations"]}).status_code == 422
    assert lab.post("/keys", {"source": "x", "permissions": []}).status_code == 422


def test_an_older_key_keeps_working_as_before(lab):
    made = key(lab)
    assert (made["environment"], made["permissions"]) == ("default", ["events", "service_snapshots"])
    assert send(lab, made["key"], "/service-snapshots", snapshot()).status_code == 202
    assert at(lab, "default")["services"][0]["service"] == "storefront"


def test_a_database_from_version_3_gains_the_new_columns(lab):
    lab.incident()
    path = lab.folder / "v2.db"
    made = key(lab)
    lab.api.app.state.store.engine.dispose()
    with sqlite3.connect(path) as db:
        db.executescript("""
            DROP TABLE v2_resolutions; DROP TABLE v2_experiments;
            ALTER TABLE v2_api_keys DROP COLUMN environment; ALTER TABLE v2_api_keys DROP COLUMN permissions;
            ALTER TABLE v2_incidents DROP COLUMN analysis; ALTER TABLE v2_incidents DROP COLUMN fingerprint;
            DELETE FROM v2_schema; INSERT INTO v2_schema VALUES (3);""")
    db.close()
    lab.start()
    assert send(lab, made["key"], "/events", event("tx-11", "succeeded")).status_code == 202
    assert lab.get("/keys").json()["keys"][0]["permissions"] == ["events", "service_snapshots"]
    assert lab.get("/incidents").json()["items"][0]["analysis"] is None
    assert tables.VERSION == 4


# --- verified solutions ---


class Brain:
    """Counts how often the investigator, which could ask a model, is called."""

    def __init__(self, lab, monkeypatch):
        self.lab, self.asked, self.offered = lab, 0, []
        self.mark, self.answer, self.usage, self.model = MARK, {}, Usage(provider="google", model="m", requests=1, status="timeout"), None
        monkeypatch.setitem(sys.modules, "stand_in", SimpleNamespace(
            fingerprint=self.fingerprint, match=self.match, investigate=self.investigate))
        monkeypatch.setenv("EXHIBIT_V2_INVESTIGATOR", "stand_in:investigate")
        monkeypatch.setenv("EXHIBIT_V2_MEMORY", "stand_in")
        lab.start()

    def failing(self, job):
        return [item.evidence_id for item in job.evidence if item.kind == "request" and item.healthy is False and not item.stale][:1]

    def fingerprint(self, job):
        if isinstance(self.mark, Exception):
            raise self.mark
        return self.mark

    async def match(self, job, candidates):  # may be async
        self.offered = candidates
        return {"resolution_id": candidates[0].resolution_id, "reason": "Same port mismatch.", "confidence": "high",
                "supporting_ids": self.failing(job), **self.answer}

    def investigate(self, job):
        self.asked += 1
        self.job = job
        findings = [Finding(service="catalog", summary="The port is closed", supporting_ids=self.failing(job))] if self.failing(job) else []
        return Report(incident_id=job.incident_id, findings=findings, usage=self.usage, model=self.model, prevention=[{
            "check": "intended_config", "service": "catalog", "key": "DB_PORT", "expected": "5432", "summary": "Compare the ports first."}])

    def look(self):
        self.lab.ahead += timedelta(seconds=20)
        self.lab.api.app.state.v2_incidents.investigate()
        return self.lab.get("/incidents?status=open").json()["items"][0]


@pytest.fixture
def brain(lab, monkeypatch):
    return Brain(lab, monkeypatch)


def fix(lab, incident, healthy=True, value="5432"):
    plan = lab.propose(incident).json()
    assert lab.decide(plan).json()["state"] == "approved"
    lab.execute(plan)
    lab.ahead += timedelta(seconds=70)
    for _ in range(2):
        lab.ahead += timedelta(seconds=5)
        lab.reading(healthy=healthy, config={"DB_PORT": value})
    lab.api.app.state.v2_plans.follow_up()
    return lab.plan(plan)


def solve(lab, brain):
    """The first occurrence, from the failure to a closed incident."""
    incident = lab.incident()
    brain.look()
    assert lab.review(incident, decision="accept", cause=None).status_code == 200
    assert fix(lab, incident)["state"] == "verified"
    close(lab, incident)
    return incident


def close(lab, incident):
    for tx in lab.get(f"/incidents/{incident}").json()["transactions"]:
        path = f"/transactions/checkout/{tx['transaction_id']}"
        assert lab.post(f"{path}/review", {"outcome": "completed", "evidence_ref": "receipt://x/1", "reason": "It was delivered",
                                           "seen_updated_at": tx["updated_at"]}).status_code == 200
    assert lab.post(f"/incidents/{incident}/close", {"reason": "Everything works"}).status_code == 200


def again(lab, tx="tx-2", **reading):
    lab.ahead += timedelta(minutes=31)  # so that nothing of the first incident is near enough to be evidence
    lab.event(1, tx=tx), lab.event(2, "rejected", tx=tx)
    lab.evidence = lab.reading(**reading)
    return lab.get("/incidents?status=open").json()["items"][0]["incident_id"]


def test_a_proven_solution_is_suggested_again_without_asking_a_model(lab, brain):
    first = solve(lab, brain)
    assert brain.asked == 1
    known, = lab.get("/resolutions").json()["items"]
    assert (known["incident_id"], known["change"], known["times_matched"]) == (first, FIX, 0)
    assert known["prevention"][0]["expected"] == "5432" and len(known["verification_ids"]) == 2

    second = again(lab)
    seen = brain.look()
    assert brain.asked == 1  # the only thing here that could ask a model was not called
    analysis = seen["analysis"]
    assert (analysis["decision_source"], analysis["memory"], analysis["model_requests"]) == ("memory", "hit", 0)
    assert (analysis["resolution_id"], analysis["previous_incident_id"]) == (known["resolution_id"], first)
    detail = lab.get(f"/incidents/{second}").json()
    assert detail["report"]["proposed_change"] == FIX and detail["report"]["findings"][0]["supporting_ids"] == [lab.evidence]
    assert detail["report"]["prevention"] and detail["review"] is None and detail["plans"] == []  # nothing old was approved for it

    refused(lab.decide(lab.propose(second).json()), "No person has confirmed the cause")
    assert len(lab.sent) == 1
    assert lab.review(second, decision="accept", cause=None).status_code == 200
    assert fix(lab, second)["state"] == "verified"
    assert len({order["approval_assertion"] for order in lab.sent}) == 2  # a signature of its own
    items = lab.get("/resolutions").json()["items"]
    assert [i["times_matched"] for i in items] == [0, 1]
    assert [r for a, k, r in lab.audit() if k == "memory"] == ["not_matched", "stored", "matched", "stored"]


@pytest.mark.parametrize("reading,answer,words", [
    ({"config": {"DB_PORT": "6000"}}, {}, "value that was replaced"), ({"config": {}}, {}, "value that was replaced"),
    ({"healthy": True}, {"supporting_ids": ["event:billing/tx-2-2"]}, "No fresh request check"),
    ({}, {"supporting_ids": []}, "cites no evidence"), ({}, {"supporting_ids": ["observation:monitor/invented"]}, "cites no evidence"),
    ({}, {"supporting_ids": ["event:billing/tx-2-1"]}, "not a fresh failure"),
    ({}, {"conflicting_ids": ["event:billing/tx-2-1"]}, "contradicts"),
    ({}, {"resolution_id": None, "reason": "Another cause."}, "Another cause."), ({}, {"resolution_id": "invented"}, "not offered"),
])
def test_a_match_that_does_not_hold_now_is_investigated(lab, brain, reading, answer, words):
    solve(lab, brain)
    again(lab, **reading)
    brain.answer = answer
    seen = brain.look()["analysis"]
    assert (seen["memory"], seen["decision_source"], brain.asked) == ("miss", "rules", 2) and words in seen["memory_detail"]


def test_old_evidence_is_no_reason_to_repeat_a_solution(lab, brain):
    solve(lab, brain)
    again(lab, fresh_for_s=10)
    brain.failing = lambda job: [lab.evidence]
    assert "not a fresh failure" in brain.look()["analysis"]["memory_detail"] and brain.asked == 2


@pytest.mark.parametrize("policy", [{"mode": "observe"}, {"config_keys": []}, {"services": ["cart"]}])
def test_the_policy_of_today_decides(lab, brain, policy):
    solve(lab, brain)
    again(lab)
    lab.policy(**policy)
    assert brain.look()["analysis"]["memory"] == "miss" and brain.asked == 2


def test_another_failure_or_rule_version_finds_nothing(lab, brain):
    solve(lab, brain)
    for number, mark in enumerate(({**MARK, "value": "e" * 64}, {**MARK, "version": "test-2"}, None)):
        brain.mark, brain.offered = mark, []
        incident = again(lab, f"tx-{number + 2}")
        assert brain.look()["analysis"]["memory"] == "miss" and brain.offered == []
        close_when_healthy(lab, incident)


def close_when_healthy(lab, incident):
    lab.ahead += timedelta(seconds=1)
    lab.reading(healthy=True)
    close(lab, incident)


def test_solutions_stay_in_their_workspace_and_environment(lab, brain):
    solve(lab, brain)
    known = lab.get("/resolutions").json()["items"][0]["resolution_id"]
    assert lab.get("/resolutions", "bob").json()["total"] == 0
    assert lab.get(f"/resolutions/{known}", "bob").status_code == 404 and lab.get(f"/resolutions/{known}").status_code == 200
    lab.ahead += timedelta(minutes=31)
    lab.event(1, "rejected", tx="tx-p", source="production")
    lab.reading("production")
    assert brain.look()["analysis"]["memory"] == "miss" and brain.offered == []
    lab.event(1, "rejected", tx="tx-g", source="foreign")
    brain.look()
    seen, = lab.get("/incidents", "bob").json()["items"]
    assert seen["analysis"]["memory"] == "miss" and brain.offered == []


@pytest.mark.parametrize("broken", [RuntimeError("secret=abc"), {"version": "x", "value": "short"}])
def test_a_broken_memory_never_stops_an_investigation(lab, brain, broken):
    brain.mark = broken
    lab.incident()
    seen = brain.look()
    assert (seen["investigation"]["status"], seen["analysis"]["memory"], brain.asked) == ("done", "unavailable", 1)
    assert "secret" not in json.dumps(seen)


@pytest.mark.parametrize("decision", ["reject", "correct"])
def test_a_solution_that_a_person_refuses_is_not_offered_again(lab, brain, decision):
    solve(lab, brain)
    second = again(lab)
    assert brain.look()["analysis"]["memory"] == "hit"
    assert lab.review(second, decision=decision, **({"cause": None} if decision == "reject" else {})).status_code == 200
    known, = lab.get("/resolutions").json()["items"]
    assert known["withdrawn_at"] and "reviewer" in known["withdrawn_reason"]
    close_when_healthy(lab, second)
    again(lab, "tx-3")
    assert brain.look()["analysis"]["memory"] == "miss" and brain.asked == 2


def test_a_solution_that_stops_helping_is_withdrawn(lab, brain):
    solve(lab, brain)
    second = again(lab)
    brain.look()
    lab.review(second, decision="accept", cause=None)
    assert fix(lab, second, healthy=False)["state"] == "not_recovered"
    known, = lab.get("/resolutions").json()["items"]
    assert "did not help" in known["withdrawn_reason"]


def test_an_unproven_change_is_not_remembered(lab, brain):
    incident = lab.incident()
    brain.look()
    lab.review(incident, decision="accept", cause=None)
    assert fix(lab, incident, healthy=False)["state"] == "not_recovered"
    assert lab.get("/resolutions").json()["total"] == 0


def test_a_revision_is_only_repeated_on_the_same_base(lab, brain):
    incident = lab.incident()
    brain.look()
    lab.review(incident, decision="accept", cause=None)
    plan = lab.propose(incident, change={"type": "deploy_revision", "revision": NEW}).json()
    lab.decide(plan), lab.execute(plan)
    for _ in range(2):
        lab.ahead += timedelta(seconds=5)
        lab.reading(healthy=True, deployed_sha=NEW)
    lab.api.app.state.v2_plans.follow_up()
    close(lab, incident)
    second = again(lab, deployed_sha="c" * 40)
    assert "revision" in brain.look()["analysis"]["memory_detail"]
    close_when_healthy(lab, second)
    again(lab, "tx-3", deployed_sha=OLD)
    assert brain.look()["analysis"]["memory"] == "hit"


def test_memory_has_to_be_set_up_completely(lab, monkeypatch):
    monkeypatch.setitem(sys.modules, "half", SimpleNamespace(fingerprint=lambda job: None))
    monkeypatch.setitem(sys.modules, "whole", SimpleNamespace(fingerprint=lambda job: None, match=lambda job, known: None))
    for name, words in (("half", "functions"), ("nowhere_at_all", "cannot be loaded"), ("whole", "EXHIBIT_V2_INVESTIGATOR")):
        monkeypatch.setenv("EXHIBIT_V2_MEMORY", name)
        with pytest.raises(ConfigError, match=words):
            lab.start()


@dataclass(frozen=True)
class Signature:
    workspace: str
    revision: str
    current: int
    digest: str
    version: int = 1


@pytest.fixture
def callbacks(lab, brain, monkeypatch):
    """An investigator that asks the memory itself, with the names and rules of Member 3's MEMORY.md."""
    brain.models = 0

    def investigate(job, *, memory_lookup=None, policy_allows=None, audit=None):
        ids, previous, reason = brain.failing(job), None, "miss"
        signature = Signature(job.workspace, OLD, 6543, "f" * 64)
        try:
            found = memory_lookup(signature)
            if len(found) == 1:
                assert found[0].signature == signature and found[0].successful and found[0].independently_verified
                allowed = policy_allows(signature, found[0].approved_action)
                previous, reason = (found[0].incident_id, "verified_match") if allowed else (None, "policy_denied")
            audit(SimpleNamespace(evidence_ids=tuple(ids), reason=reason, previous=previous, prevention={
                "service": "catalog", "setting": "DB_PORT", "must_equal": 5432}))
        except Exception:
            previous = None
        brain.models += previous is None
        return Report(incident_id=job.incident_id, findings=[Finding(service="catalog", summary="The port is closed", supporting_ids=ids)])

    monkeypatch.setitem(sys.modules, "stand_in", SimpleNamespace(
        evaluate=lambda: None, Resolution=SimpleNamespace, investigate=investigate))
    lab.start()
    return brain


def test_an_investigator_that_asks_the_memory_itself(lab, callbacks):
    first = solve(lab, callbacks)
    known, = lab.get("/resolutions").json()["items"]
    assert known["fingerprint"]["parts"]["current"] == "6543" and known["prevention"][0]["expected"] == "5432"
    for number in (2, 3):  # the third time two resolutions with the same change exist, which is no doubt
        incident = again(lab, f"tx-{number}")
        seen = callbacks.look()
        assert callbacks.models == 1
        analysis = seen["analysis"]
        assert (analysis["decision_source"], analysis["memory"], analysis["model_requests"]) == ("memory", "hit", 0)
        assert analysis["previous_incident_id"] == first
        assert lab.get(f"/incidents/{incident}").json()["report"]["proposed_change"] == FIX
        assert lab.review(incident, decision="accept", cause=None).status_code == 200
        assert fix(lab, incident)["state"] == "verified"
        close(lab, incident)
        first = incident


@pytest.mark.parametrize("reading,policy,words", [
    ({"config": {"DB_PORT": "6000"}}, {}, "value that was replaced"), ({}, {"config_keys": []}, "policy"), ({}, {"mode": "observe"}, "policy")])
def test_the_own_checks_also_bind_that_investigator(lab, callbacks, reading, policy, words):
    solve(lab, callbacks)
    again(lab, **reading)
    lab.policy(**policy)
    seen = callbacks.look()["analysis"]
    assert (seen["memory"], seen["decision_source"], callbacks.models) == ("miss", "rules", 2) and words in seen["memory_detail"]


def test_that_memory_needs_its_own_investigator(lab, callbacks, monkeypatch):
    monkeypatch.setenv("EXHIBIT_V2_INVESTIGATOR", "app.v2.investigator:member3")
    with pytest.raises(ConfigError, match="belongs to it"):
        lab.start()


# --- what a model was really asked ---


@pytest.mark.parametrize("usage,model,expected", [
    (Usage(provider="google", model="m", requests=1, status="timeout"), None, ("rules", 1, "timeout")),
    (Usage(provider="google", model="m", requests=2, status="ok"), "m", ("model", 2, "")),
    (None, None, ("rules", None, "")),  # nobody said, so nobody may show zero
    (None, "m", ("model", None, "")),
])
def test_only_reported_requests_are_shown(lab, brain, usage, model, expected):
    brain.usage, brain.model = usage, model
    lab.incident()
    seen = brain.look()["analysis"]
    assert (seen["decision_source"], seen["model_requests"], seen["fallback_reason"]) == expected


def test_a_model_that_was_not_asked_has_no_answer():
    with pytest.raises(ValueError, match="not asked"):
        Report(incident_id="i", model="m", usage=Usage(requests=0))


def test_a_failed_investigation_claims_nothing(lab, brain):
    brain.usage = "nonsense"
    lab.incident()
    seen = brain.look()
    assert seen["investigation"]["status"] == "failed"
    assert (seen["analysis"]["decision_source"], seen["analysis"]["model_requests"]) == ("none", None)


def test_the_local_rules_say_that_they_asked_no_model(lab, monkeypatch):
    monkeypatch.setenv("EXHIBIT_V2_INVESTIGATOR", "app.v2.investigator:member3")
    lab.start()
    lab.incident()
    lab.ahead += timedelta(seconds=20)
    lab.api.app.state.v2_incidents.investigate()
    seen = lab.get("/incidents").json()["items"][0]["analysis"]
    assert (seen["decision_source"], seen["model_requests"], seen["memory"]) == ("rules", 0, "off")


# --- the sandbox ---


class Box:
    """Member 4's adapter as the contract describes it."""

    def __init__(self, lab, monkeypatch, roles="alice:operator,alice:lab_operator,alice:reviewer,carol:operator,carol:reviewer,bob:operator"):
        self.lab, self.known, self.calls, self.healthy, self.mode = lab, {}, [], True, "fine"
        monkeypatch.setenv("EXHIBIT_V2_SANDBOX", str(lab.folder / "sandbox.yaml"))
        monkeypatch.setenv("EXHIBIT_V2_SANDBOX_TOKEN", ADAPTER)
        monkeypatch.setenv("EXHIBIT_ROLES", roles)
        monkeypatch.setattr(sandbox, "transport", httpx.MockTransport(self.adapter))
        self.allow()
        lab.start()

    def allow(self, **changes):
        (self.lab.folder / "sandbox.yaml").write_text(yaml.safe_dump([{
            "workspace": "acme", "environment": "staging", "scenarios": ["CONFIG_PORT_MISMATCH"], "max_duration_s": 120,
            "adapter": {"url": "http://127.0.0.1:8780", "token_env": "EXHIBIT_V2_SANDBOX_TOKEN"}, **changes}]))

    def adapter(self, request):
        assert request.headers["Authorization"] == f"Bearer {ADAPTER}"
        path = request.url.path.removeprefix("/v2/sandbox/")
        self.calls.append((request.method, path.replace(path.split("/")[1], "ID") if "/" in path else path))
        if self.mode == "down":
            raise httpx.ConnectError("down")
        if path == "scenarios":
            return httpx.Response(200, json={"scenarios": [
                {"scenario_id": name, "title": name, "description": "password=hunter2", "baseline_healthy": self.healthy}
                for name in ("CONFIG_PORT_MISMATCH", "DROP_EVERYTHING")]})
        if path == "experiments":
            self.order = json.loads(request.content)
            if self.mode == "refuse":
                return httpx.Response(409)
            self.known[self.order["experiment_id"]] = "running"
            if self.mode == "lost":
                raise httpx.ReadTimeout("lost")
            return self.say(self.order["experiment_id"])
        name = path.split("/")[1]
        if name not in self.known:
            return httpx.Response(404)
        if path.endswith("/stop"):
            self.known[name] = "cleanup_failed" if self.mode == "stuck" else "cleaned_up"
        return self.say(name)

    def say(self, name):
        return httpx.Response(200, json={"experiment_id": name, "state": self.known[name], "detail": ""})

    def start(self, who="alice", **changes):
        return self.lab.post("/sandbox/experiments", {"environment": "staging", "scenario_id": "CONFIG_PORT_MISMATCH", "duration_s": 60,
                                                      "reason": "Rehearsal", "authorize": True, **changes}, who)

    def follow(self, seconds):
        self.lab.ahead += timedelta(seconds=seconds)
        self.lab.api.app.state.v2_experiments.follow_up()

    def show(self, name):
        return self.lab.get(f"/sandbox/experiments/{name}").json()


@pytest.fixture
def box(lab, monkeypatch):
    return Box(lab, monkeypatch)


def test_without_a_file_there_is_no_sandbox(lab, monkeypatch):
    assert lab.get("/sandbox").json() == {"enabled": False, "may_start": False, "environments": []}
    monkeypatch.setenv("EXHIBIT_ROLES", "alice:operator,alice:lab_operator")
    refused(lab.post("/sandbox/experiments", {"environment": "staging", "scenario_id": "CONFIG_PORT_MISMATCH", "duration_s": 60,
                                              "reason": "Rehearsal", "authorize": True}), "not registered")


def test_an_experiment_from_the_start_to_the_cleanup(lab, box):
    offered, = lab.get("/sandbox").json()["environments"]
    assert [s["scenario_id"] for s in offered["scenarios"]] == ["CONFIG_PORT_MISMATCH"] and "hunter2" not in json.dumps(offered)
    made = box.start()
    assert (made.status_code, made.json()["state"], made.json()["authorized_by"]) == (202, "running", "alice")
    assert sorted(box.order) == ["duration_s", "ends_at", "environment", "experiment_id", "scenario_id", "workspace"]
    refused(box.start(), "not finished")
    lab.ahead += timedelta(seconds=1)
    incident = lab.incident()
    name = made.json()["experiment_id"]
    assert box.show(name)["incident_ids"] == [incident]
    box.follow(30)
    assert box.calls[-1] == ("GET", "experiments/ID") and box.show(name)["state"] == "running"
    box.follow(31)  # its time is over, and nobody clicked
    assert box.calls[-1] == ("POST", "experiments/ID/stop")
    done = box.show(name)
    assert (done["state"], bool(done["finished_at"])) == ("cleaned_up", True)
    assert [r for a, k, r in lab.audit() if k == "sandbox"] == ["authorized", "running", "cleaned_up"]
    assert box.start().status_code == 202


def test_the_investigator_never_learns_about_an_experiment(lab, monkeypatch):
    box, brain = Box(lab, monkeypatch), Brain(lab, monkeypatch)
    name = box.start().json()["experiment_id"]
    lab.ahead += timedelta(seconds=1)
    lab.incident()
    brain.look()
    handed = brain.job.model_dump_json()
    assert not any(word in handed for word in (name, "CONFIG_PORT_MISMATCH", "Rehearsal", "sandbox", "experiment"))


@pytest.mark.parametrize("who", ["carol", "bob"])
def test_starting_a_fault_needs_its_own_role(lab, box, who):
    refused(box.start(who), "lab_operator", 403)
    assert box.calls == [] and lab.get("/sandbox", who).json()["may_start"] is False


@pytest.mark.parametrize("change", [
    {"authorize": False}, {"authorize": None}, {"command": "rm -rf /"}, {"url": "http://example.com"}, {"scenario_id": "drop; ls"},
    {"duration_s": 5}, {"duration_s": 100000}, {"reason": ""}, {"environment": "../x"},
])
def test_nothing_but_a_registered_name_can_be_sent(box, change):
    assert box.start(**change).status_code == 422 and box.calls == []


@pytest.mark.parametrize("change,words", [
    ({"scenario_id": "DROP_EVERYTHING"}, "not registered"), ({"environment": "production"}, "not registered"), ({"duration_s": 300}, "120 seconds")])
def test_the_file_is_the_limit(box, change, words):
    refused(box.start(**change), words)
    assert box.calls == []


def test_an_unhealthy_baseline_starts_nothing(box):
    box.healthy = False
    refused(box.start(), "not healthy")
    assert box.known == {}


def test_a_refused_or_unreachable_start_is_over(lab, box):
    box.mode = "refuse"
    assert box.start().json()["state"] == "refused"
    box.mode = "down"
    refused(box.start(), "does not answer", 503)
    assert lab.get("/sandbox").json()["environments"][0]["available"] is False
    box.mode = "fine"
    assert box.start().json()["state"] == "running"


def test_a_lost_answer_blocks_the_next_one_until_it_is_known(box):
    box.mode = "lost"
    made = box.start().json()
    assert made["state"] == "unknown"
    refused(box.start(), "not finished")
    box.mode = "fine"
    box.follow(25)
    assert box.show(made["experiment_id"])["state"] == "running"


def test_a_failed_cleanup_is_not_called_clean(lab, box):
    name = box.start().json()["experiment_id"]
    box.mode = "stuck"
    assert lab.post(f"/sandbox/experiments/{name}/stop", who="carol").json()["state"] == "cleanup_failed"
    refused(box.start(), "not finished")
    box.mode = "down"
    box.follow(70)
    assert box.show(name)["state"] == "unknown"
    box.mode = "fine"
    box.follow(15)
    assert box.show(name)["state"] == "cleaned_up"


def test_an_order_that_never_arrived_ends(box):
    box.mode = "lost"
    name = box.start().json()["experiment_id"]
    box.known.clear()
    box.follow(25)
    assert box.show(name)["state"] == "unknown"
    box.follow(60)
    assert box.show(name)["state"] == "refused"


def test_other_workspaces_see_no_experiment(lab, box):
    name = box.start().json()["experiment_id"]
    assert lab.get(f"/sandbox/experiments/{name}", "bob").status_code == 404
    assert lab.post(f"/sandbox/experiments/{name}/stop", who="bob").status_code == 404
    assert lab.get("/sandbox/experiments", "bob").json()["total"] == 0 and lab.get("/sandbox", "bob").json()["enabled"] is False


@pytest.mark.parametrize("change,words", [
    ({"environment": "production"}, "production"), ({"environment": "live-shop"}, "production"), ({"scenarios": []}, "scenarios"),
    ({"max_duration_s": 9999}, "max_duration_s"), ({"command": "s3cret"}, "command"),
    ({"adapter": {"url": "http://example.com", "token_env": "EXHIBIT_V2_SANDBOX_TOKEN"}}, "https"),
    ({"adapter": {"url": "http://127.0.0.1:1", "token_env": "EXHIBIT_V2_EXECUTOR_TOKEN"}}, "another token"),
])
def test_a_wrong_sandbox_file_stops_the_start(lab, box, change, words):
    box.allow(**change)
    with pytest.raises(ConfigError, match=words) as error:
        lab.start()
    assert "s3cret" not in str(error.value)
