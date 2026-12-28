"""V2 changes: a person approves exactly what was tested, it is sent once, and only later readings prove it."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest

from app.v2 import base, policy
from app.v2.access import ConfigError
from v2_lab import EXECUTOR, FIX, NEW, OLD, SOURCES, Lab


@pytest.fixture
def lab(monkeypatch, tmp_path):
    return Lab(monkeypatch, tmp_path)


def refused(answer, words, status=409):
    assert answer.status_code == status and words in answer.json()["message"], answer.text


def later(lab, seconds):
    lab.ahead += timedelta(seconds=seconds)


def allowed(lab, plan, who="carol"):
    """The same in all three places that show a plan."""
    one = lab.get(f"/plans/{plan['plan_id']}", who).json()
    listed, = [p for p in lab.get("/plans", who).json()["items"] if p["plan_id"] == plan["plan_id"]]
    shown, = [p for p in lab.get(f"/incidents/{plan['incident_id']}", who).json()["plans"] if p["plan_id"] == plan["plan_id"]]
    assert one["allowed_actions"] == listed["allowed_actions"] == shown["allowed_actions"]
    return one["allowed_actions"]


def test_the_whole_way_from_a_refused_order_to_a_closed_incident(lab):
    plan = lab.proposed()
    assert (plan["state"], plan["tests"][0]["ok"], lab.sent) == ("proposed", True, [])
    assert all(c["ok"] for c in plan["checks"]) and "hunter2" not in json.dumps(plan)
    assert lab.decide(plan).json()["state"] == "approved" and lab.sent == []  # approving sends nothing
    done = lab.execute(plan, who="alice")
    assert (done.status_code, done.json()["state"], done.json()["verification"]) == (202, "applied", None)
    order = lab.sent[0]
    assert (order["change"], order["base_revision"], order["plan_digest"]) == (FIX, OLD, plan["plan_digest"])
    assert "carol" not in json.dumps(order)

    check = lambda: lab.post(f"/plans/{plan['plan_id']}/verify").json()  # noqa: E731
    assert check()["state"] == "applied"  # the executor's word is not proof
    later(lab, 5)
    fixed = dict(healthy=True, config={"DB_PORT": "5432"})
    lab.reading(**fixed)
    assert check()["state"] == "applied"  # one lucky answer is not proof either
    later(lab, 5)
    lab.reading(**fixed)
    assert (check()["state"], len(lab.plan(plan)["verification"]["evidence_ids"])) == ("verified", 2)

    incident = lab.get(f"/incidents/{plan['incident_id']}").json()
    assert (incident["service_state"], incident["business_state"], incident["status"]) == ("healthy", "open", "open")
    refused(lab.post(f"/incidents/{plan['incident_id']}/close", {"reason": "It is green"}), "1 of 1 affected")
    seen = lab.get("/transactions/checkout/tx-1").json()["updated_at"]
    lab.post("/transactions/checkout/tx-1/review", {
        "outcome": "completed", "evidence_ref": "receipt://tx-1/shipment", "reason": "The parcel was handed over", "seen_updated_at": seen})
    assert lab.post(f"/incidents/{plan['incident_id']}/close", {"reason": "The customer has the order"}).json()["status"] == "closed"
    assert [row for row in lab.audit() if row[2] != "not_confirmed"] == [
        ("Exhibit", "incident", "opened"), ("alice", "diagnosis", "corrected"), ("alice", "proposal", "proposed"),
        ("carol", "approval", "approved"), ("alice", "execution", "started"), ("alice", "execution", "applied"),
        ("alice", "verification", "verified"), ("alice", "transaction", "completed"), ("alice", "incident", "closed")]


def test_the_whole_way_from_a_failing_monitor_to_a_closed_incident(lab):
    """Without any order: nobody invents one, and nobody claims that customers are fine."""
    lab.evidence = lab.reading()
    lab.reading()
    found, = lab.get("/incidents").json()["items"]
    incident = found["incident_id"]
    assert lab.review(incident).status_code == 200
    plan = lab.propose(incident).json()
    assert lab.decide(plan).json()["state"] == "approved"
    with ThreadPoolExecutor(6) as pool:
        assert {a.status_code for a in pool.map(lambda _: lab.execute(plan, who="alice"), range(6))} == {202}
    assert len(lab.sent) == 1 and lab.sent[0]["service"] == "catalog"
    refused(lab.post(f"/incidents/{incident}/close", {"reason": "It is applied"}), "still under way")
    for _ in range(2):
        later(lab, 5)
        lab.reading(healthy=True, config={"DB_PORT": "5432"})
    lab.api.app.state.v2_plans.follow_up()
    assert lab.plan(plan)["state"] == "verified"
    seen = lab.get(f"/incidents/{incident}").json()
    assert (seen["service_state"], seen["business_state"], seen["transactions"]) == ("healthy", "open", [])
    assert "not known" in next(c["detail"] for c in seen["close_checks"] if c["check"] == "customers")
    assert lab.post(f"/incidents/{incident}/close", {"reason": "Requests work again"}).json()["status"] == "closed"
    assert lab.get("/transactions").json()["total"] == 0


def test_a_tested_revision_can_be_deployed(lab):
    incident = lab.incident()
    lab.review(incident)
    plan = lab.propose(incident, change={"type": "deploy_revision", "revision": NEW}).json()
    lab.decide(plan), lab.execute(plan)
    for _ in range(2):
        later(lab, 5)
        lab.reading(healthy=True, deployed_sha=NEW)
    lab.api.app.state.v2_plans.follow_up()  # nobody has to click
    assert lab.plan(plan)["state"] == "verified"
    assert ("Exhibit", "verification", "verified") in lab.audit()


# --- proposing ---


@pytest.mark.parametrize("change", [
    {"change": {"type": "shell", "command": "kubectl delete ns x"}}, {"change": "rollback"},
    {"change": {**FIX, "to_value": "5432; rm -rf /"}}, {"change": {**FIX, "to_value": "$(id)"}}, {"change": {**FIX, "to_value": "5433"}},
    {"change": {"type": "set_config", "key": "API_TOKEN", "from_value": "a", "to_value": "b"}}, {"base_revision": "main"},
    {"evidence_ids": []}, {"evidence_ids": ["observation:monitor/invented"]}, {"reason": "x"}, {"approved": True},
    {"environment": "production"},
])
def test_only_a_typed_change_with_evidence_can_be_proposed(lab, change):
    answer = lab.propose(lab.incident(), **change)
    assert answer.status_code == 422 and lab.previews == []
    assert not any(sent in answer.text for sent in ("shell", "kubectl", "rm -rf", "$(id)"))


@pytest.mark.parametrize("setting,change,words", [
    ({"mode": "observe"}, {}, "read-only"), ({"services": ["cart"]}, {}, "changes of catalog"),
    ({"config_keys": []}, {}, "DB_PORT"), ({"changes": ["deploy_revision"]}, {}, "set_config"),
    ({"environment": "production"}, {}, "read-only"), ({"executor": None}, {}, "No executor"),
    ({}, {"base_revision": NEW}, "another revision"), ({}, {"check_service": "cart"}, "No source repeated"),
    ({}, {"change": {**FIX, "from_value": "1"}}, "no longer has the value"),
])
def test_a_proposal_outside_the_policy_or_the_facts_is_refused(lab, setting, change, words):
    incident = lab.incident()
    lab.policy(**setting)
    refused(lab.propose(incident, **change), words)
    assert lab.previews == [] and lab.get("/plans").json()["total"] == 0


def test_without_a_policy_everything_is_read_only(lab, monkeypatch):
    incident = lab.incident()
    monkeypatch.setenv("EXHIBIT_V2_POLICY", "")
    refused(lab.propose(incident), "read-only")
    assert lab.get("/policy/staging").json()["mode"] == "observe"


def test_a_failed_test_can_never_be_approved(lab):
    lab.passes = False
    plan = lab.proposed()
    assert plan["state"] == "blocked"
    refused(lab.decide(plan), "test catalogue failed")


# --- approving ---


def test_nobody_approves_their_own_change(lab):
    plan = lab.proposed()
    refused(lab.decide(plan, who="alice"), "Somebody else", 403)
    assert ("alice", "approval", "refused") in lab.audit(f"?plan_id={plan['plan_id']}")
    lab.policy(separate_approver=False)  # a looser policy needs a new plan
    refused(lab.decide(plan, who="alice"), "policy changed")


def test_a_diagnosis_comes_before_an_approval(lab):
    incident = lab.incident()
    plan = lab.propose(incident).json()
    refused(lab.decide(plan), "No person has confirmed the cause")
    lab.review(incident, service="cart")
    refused(lab.decide(plan), "named cart as the cause")
    lab.review(incident)
    assert lab.decide(plan).status_code == 200


def world(name):
    """What can change between a proposal and the moment it counts."""
    return {
        "expired": (lambda lab: later(lab, 901), "ran out"),
        "paused": (lambda lab: lab.policy(mode="recommend"), "policy changed"),
        "policy": (lambda lab: lab.policy(plan_valid_s=60), "policy changed"),
        "revision": (lambda lab: (later(lab, 1), lab.reading(deployed_sha=NEW)), "another revision"),
        "setting": (lambda lab: (later(lab, 1), lab.reading(config={"DB_PORT": "1"})), "no longer has the value"),
        "stale": (lambda lab: later(lab, 301), "too old"),
        "old request": (lambda lab: (later(lab, 301), lab.reading(kind="deployment", healthy=None)), "last request check of catalog is too old"),
        "works": (lambda lab: (later(lab, 1), lab.reading(healthy=True)), "work again"),
        "diagnosis": (lambda lab: lab.review(lab.get("/incidents").json()["items"][0]["incident_id"], decision="reject", cause=None),
                      "No person has confirmed"),
        "unreadable": (lambda lab: (lab.folder / "policy.yaml").write_text("- ["), "cannot be used"),
    }[name]


CHANGES = ["expired", "paused", "policy", "revision", "setting", "stale", "old request", "works", "diagnosis", "unreadable"]


@pytest.mark.parametrize("name", CHANGES)
def test_an_approval_needs_the_world_as_it_was_tested(lab, name):
    plan = lab.proposed()
    change, words = world(name)
    assert "approve" in allowed(lab, plan)
    change(lab)
    assert "approve" not in allowed(lab, plan)
    refused(lab.decide(plan), words, 503 if name == "unreadable" else 409)
    assert lab.plan(plan)["approved_by"] is None


@pytest.mark.parametrize("name", CHANGES)
def test_a_dispatch_checks_everything_again(lab, name):
    plan = lab.approved()
    change, words = world(name)
    assert "execute" in allowed(lab, plan)
    change(lab)
    assert "execute" not in allowed(lab, plan)
    refused(lab.execute(plan), words, 503 if name == "unreadable" else 409)
    assert lab.sent == [] and ("carol", "execution", "refused") in lab.audit()


def test_a_paused_policy_that_returns_does_not_revive_an_approval(lab):
    plan = lab.approved()
    lab.policy(mode="observe")
    lab.api.app.state.v2_plans.follow_up()
    lab.policy()
    refused(lab.execute(plan), "policy changed")
    assert lab.plan(plan)["state"] == "invalidated" and lab.sent == []


def test_a_revoked_approver_takes_the_approval_along(lab, monkeypatch):
    plan = lab.approved()
    monkeypatch.setenv("EXHIBIT_ROLES", "alice:operator,alice:reviewer,carol:viewer")
    assert (lab.plan(plan)["state"], allowed(lab, plan, "alice")) == ("invalidated", [])
    refused(lab.execute(plan, who="alice"), "no longer")
    monkeypatch.setenv("EXHIBIT_ROLES", "")
    refused(lab.execute(plan, who="alice"), "no longer")
    assert lab.sent == [] and lab.plan(plan)["state"] == "invalidated"


def test_the_digest_binds_a_decision_to_what_the_person_saw(lab):
    plan = lab.proposed()
    refused(lab.decide(plan, plan_digest="0" * 64), "not the plan")
    lab.decide(plan)
    refused(lab.execute(plan, plan_digest="0" * 64), "not the plan")
    assert lab.sent == []


def test_a_rejected_or_undecided_plan_is_never_sent(lab):
    plan = lab.proposed()
    refused(lab.execute(plan), "not approved")
    assert lab.decide(plan, "reject", who="alice").json()["state"] == "rejected"  # withdrawing one's own is fine
    refused(lab.execute(plan), "The test passed")
    refused(lab.decide(plan), "The test passed")
    assert lab.sent == []


def test_ids_of_another_workspace_are_unknown(lab):
    plan = lab.approved()
    assert lab.get(f"/plans/{plan['plan_id']}", "bob").status_code == 404 and lab.get("/plans", "bob").json()["items"] == []
    assert lab.propose(plan["incident_id"], who="bob").status_code == 404
    for step in (lab.decide(plan, who="bob"), lab.execute(plan, who="bob"), lab.post(f"/plans/{plan['plan_id']}/verify", who="bob")):
        assert step.status_code == 404
    assert lab.sent == []


def test_a_plan_names_only_what_the_person_may_do_now(lab, monkeypatch):
    plan = lab.proposed()
    assert (plan["allowed_actions"], allowed(lab, plan, "alice"), allowed(lab, plan)) == (["reject"], ["reject"], ["approve", "reject"])
    lab.policy(separate_approver=False)
    assert allowed(lab, plan, "alice") == []  # the policy changed, so this plan is over
    lab.policy()
    monkeypatch.setenv("EXHIBIT_ROLES", "alice:operator,carol:reviewer")
    assert (allowed(lab, plan, "alice"), allowed(lab, plan)) == ([], ["approve", "reject"])
    lab.decide(plan)
    assert (allowed(lab, plan, "alice"), allowed(lab, plan)) == (["execute"], ["reject"])
    lab.answers = "lost"
    assert lab.execute(plan, who="alice").json()["allowed_actions"] == ["reconcile"] and allowed(lab, plan) == []
    lab.record[plan["plan_id"]] = "applied"
    lab.api.app.state.v2_plans.follow_up()
    assert (lab.plan(plan)["state"], allowed(lab, plan, "alice"), allowed(lab, plan)) == ("applied", ["verify", "reconcile"], [])
    for _ in range(2):
        later(lab, 5)
        lab.reading(healthy=True, config={"DB_PORT": "5432"})
    assert lab.post(f"/plans/{plan['plan_id']}/verify").json()["allowed_actions"] == []


def test_one_person_may_do_both_when_the_policy_says_so(lab):
    lab.policy(separate_approver=False)
    plan = lab.proposed()
    assert plan["allowed_actions"] == ["approve", "reject"] and lab.decide(plan, who="alice").status_code == 200


def test_roles_are_enforced(lab, monkeypatch):
    plan = lab.proposed()
    monkeypatch.setenv("EXHIBIT_ROLES", "alice:operator,carol:reviewer")
    assert lab.decide(plan, who="alice").status_code == 403
    assert lab.decide(plan).status_code == 200
    assert lab.execute(plan).status_code == 403 and lab.sent == []
    assert lab.execute(plan, who="alice").status_code == 202


# --- one dispatch ---


def test_simultaneous_clicks_send_it_once(lab):
    plan = lab.approved()
    with ThreadPoolExecutor(8) as pool:
        answers = list(pool.map(lambda n: lab.execute(plan, who=("alice", "carol")[n % 2]).status_code, range(8)))
    assert answers == [202] * 8 and len(lab.sent) == 1
    lab.start()  # nor after a restart
    assert lab.execute(plan).json()["state"] == "applied" and len(lab.sent) == 1


def test_simultaneous_approvals_of_two_changes_leave_one(lab):
    first = lab.proposed()
    second = lab.propose(first["incident_id"]).json()
    with ThreadPoolExecutor(2) as pool:
        answers = list(pool.map(lab.decide, (first, second)))
    assert sorted(a.status_code for a in answers) == [200, 409]
    refused(next(a for a in answers if a.status_code == 409), "Another change of catalog")


@pytest.mark.parametrize("recorded,seconds,state", [
    ("applied", 0, "applied"), ("unknown", 0, "unknown"), (None, 0, "unknown"), (None, 1000, "failed"), ("refused", 0, "failed")])
def test_a_lost_answer_blocks_until_somebody_knows(lab, recorded, seconds, state):
    first = lab.proposed()
    second = lab.propose(first["incident_id"]).json()
    lab.decide(first)
    lab.answers = "lost"
    assert lab.execute(first).json()["state"] == "unknown"
    refused(lab.decide(second), "Another change of catalog")
    assert lab.execute(first).json()["state"] == "unknown" and len(lab.sent) == 1
    if recorded:
        lab.record[first["plan_id"]] = recorded
    later(lab, seconds)
    lab.api.app.state.v2_plans.follow_up()
    assert lab.plan(first)["state"] == state and len(lab.sent) == 1


def test_a_person_settles_an_unknown_change_with_later_evidence(lab):
    plan = lab.approved()
    lab.answers = "lost"
    lab.execute(plan)
    settle = lambda proof, outcome="applied": lab.post(  # noqa: E731
        f"/plans/{plan['plan_id']}/reconcile", {"outcome": outcome, "evidence_id": proof, "reason": "Seen on the server"})
    refused(settle(lab.evidence), "after the change was sent", 422)
    refused(settle("observation:monitor/invented"), "after the change was sent", 422)
    before = lab.plan(plan)["dispatched_at"]
    ahead = lab.reading(observed_at=(base.now() + timedelta(seconds=20)).isoformat())
    later(lab, 5)
    proof = lab.reading(healthy=True, config={"DB_PORT": "5432"})
    seen = {e["evidence_id"]: e for e in lab.get(f"/incidents/{plan['incident_id']}").json()["evidence"]}
    # What the page can offer: received after it was sent, whatever the source's own clock says.
    assert {i for i, e in seen.items() if e["kind"] != "event" and e["received_at"] > before} == {ahead, proof}
    assert seen[ahead]["received_at"] < seen[ahead]["observed_at"] and all(e["received_at"] for e in seen.values())
    refused(settle(proof, "not_recovered"), "can't be settled")
    assert settle(proof).json()["state"] == "applied"
    refused(settle(proof), "can't be settled")
    assert ("alice", "reconciliation", "applied") in lab.audit() and len(lab.sent) == 1


def test_a_refusal_by_the_executor_changes_nothing(lab):
    plan = lab.approved()
    lab.answers = "refused"
    assert lab.execute(plan).json()["state"] == "failed"
    refused(lab.post(f"/plans/{plan['plan_id']}/verify"), "not applied")


def test_readings_from_before_the_change_prove_nothing(lab):
    plan = lab.approved()
    fixed = dict(healthy=True, config={"DB_PORT": "5432"})
    before = base.now()
    later(lab, 1)
    lab.reading(evidence_id="failing", observed_at=(base.now() + timedelta(seconds=25)).isoformat())
    lab.execute(plan)
    later(lab, 5)
    for _ in range(2):  # delivered late
        lab.reading(observed_at=before.isoformat(), **fixed)
    assert lab.post(f"/plans/{plan['plan_id']}/verify").json()["verification"]["evidence_ids"] == []


def test_a_change_that_did_not_help_leaves_the_incident_open(lab):
    plan = lab.approved()
    lab.execute(plan)
    for _ in range(2):
        later(lab, 5)
        lab.reading(config={"DB_PORT": "5432"})
    lab.api.app.state.v2_plans.follow_up()
    assert lab.plan(plan)["state"] == "applied"  # it may still be starting
    later(lab, 60)
    lab.api.app.state.v2_plans.follow_up()
    assert lab.plan(plan)["state"] == "not_recovered"
    assert lab.get(f"/incidents/{plan['incident_id']}").json()["service_state"] == "failing"


# --- settings ---


@pytest.mark.parametrize("change,words", [
    ({"executor": {"url": "http://example.com", "token_env": "EXHIBIT_V2_EXECUTOR_TOKEN"}}, "https"),
    ({"executor": {"url": "http://127.0.0.1:1", "token_env": "NOWHERE"}}, "NOWHERE"), ({"mode": "auto"}, "mode"),
    ({"plan_valid_s": 86400}, "plan_valid_s"), ({"separate_approver": "no"}, "separate_approver"), ({"secret": "s3cret"}, "secret"),
])
def test_a_wrong_policy_stops_the_start(lab, change, words):
    lab.policy(**change)
    with pytest.raises(ConfigError, match=words) as error:
        lab.start()
    assert "s3cret" not in str(error.value)


@pytest.mark.parametrize("token", ["short", SOURCES["billing"], "alice-token-0123456789"])
def test_the_executor_never_gets_a_credential_with_another_use(lab, monkeypatch, token):
    monkeypatch.setenv("EXHIBIT_V2_EXECUTOR_TOKEN", token)
    with pytest.raises(ConfigError, match="separate token") as error:
        policy.read()
    assert token not in str(error.value) or token == "short"
    assert EXECUTOR not in str(error.value)


def test_the_published_contract_is_what_the_code_does():
    """docs/contracts/v2-openapi.json is what the team builds against. Refresh it with `python -m app.v2.publish`."""
    from app.v2.publish import OPENAPI, SAMPLES, samples, schema

    def shape(doc):
        routes = {(path, method): sorted(item["responses"]) for path, methods in doc["paths"].items() for method, item in methods.items()}
        models = {name: (sorted(m.get("properties", {})), sorted(m.get("required", []))) for name, m in doc["components"]["schemas"].items()}
        return routes, models

    assert shape(json.loads(OPENAPI.read_text(encoding="utf-8"))) == shape(json.loads(json.dumps(schema())))
    for name, model in samples().items():
        model.model_validate(json.loads((SAMPLES / name).read_text(encoding="utf-8")))
    assert base.canonical({"b": 1, "a": "é"}) == '{"a":"\\u00e9","b":1}'  # what the executor has to rebuild
