from __future__ import annotations

import importlib
from typing import List, Tuple

import pytest
from fastapi.testclient import TestClient

from app.action_gate import ActionRunner
from app.auth import identify, load_reviewers
from app.cases import CaseError, CaseService, Conflict, Forbidden, build_proposed_action
from app.remediation import CommandRejected, parse_command
from app.schemas import AlertIn, Cause, Claim, GeminiActionOut, ProposedAction, ReviewIn
from app.store import CaseStore
from app.tools.jaeger import get_traces
from app.tools.logs import get_logs
from app.tools.prometheus import get_metrics

NS = "default"
ALICE = "alice-token-0123456789"
BOB = "bob-token-0123456789ab"


# -- strict command parsing --------------------------------------------------


@pytest.mark.parametrize(
    "command, argv",
    [
        (
            "kubectl rollout undo deployment/paymentservice -n default --to-revision=13",
            ["kubectl", "rollout", "undo", "deployment/paymentservice", "-n", "default", "--to-revision=13"],
        ),
        ("kubectl rollout undo deploy/paymentservice", ["kubectl", "rollout", "undo", "deployment/paymentservice", "-n", "default"]),
        ("kubectl rollout restart deployment/cartservice --namespace default", ["kubectl", "rollout", "restart", "deployment/cartservice", "-n", "default"]),
        ("kubectl scale deployment/frontend --replicas 3", ["kubectl", "scale", "deployment/frontend", "-n", "default", "--replicas=3"]),
        (
            "kubectl set resources deployment/recommendationservice -n default --limits=memory=512Mi",
            ["kubectl", "set", "resources", "deployment/recommendationservice", "-n", "default", "--limits=memory=512Mi"],
        ),
    ],
)
def test_parser_rebuilds_allowed_commands(command, argv):
    assert parse_command(command, NS).argv() == argv


@pytest.mark.parametrize(
    "command",
    [
        "rm -rf /",
        "kubectl delete deployment/frontend",
        "kubectl get secrets",
        "kubectl rollout undo deployment/x --kubeconfig=/tmp/evil",
        "kubectl rollout undo deployment/x --context prod",
        "kubectl rollout undo deployment/x --server=https://evil:6443",
        "kubectl rollout undo deployment/x --token=abc",
        "kubectl rollout undo deployment/x --insecure-skip-tls-verify",
        "kubectl rollout undo deployment/x -s https://evil",
        "kubectl rollout restart deployment/x --all-namespaces",
        "kubectl rollout restart deployment/x -A",
        "kubectl rollout restart --all",
        "kubectl rollout undo deployment/x -n kube-system",
        "kubectl rollout undo deployment/x --namespace=kube-system",
        "kubectl rollout undo deployment/x deployment/y",
        "kubectl rollout undo daemonset/x",
        "kubectl rollout undo deployment/Bad_Name",
        "kubectl scale deployment/x",
        "kubectl scale deployment/x --replicas=500",
        "kubectl set resources deployment/x --limits=cpu=4",
        "kubectl set resources deployment/x --limits=memory=1Gi",
        "kubectl rollout undo deployment/x; cat /etc/passwd",
        "kubectl rollout undo deployment/x --to-revision=1 --to-revision=2",
        "",
    ],
)
def test_parser_rejects_everything_else(command):
    with pytest.raises(CommandRejected):
        parse_command(command, NS)


def test_kubeconfig_comes_from_server_config_only():
    cmd = parse_command("kubectl rollout restart deployment/cartservice", NS)
    assert cmd.argv(dry_run=True, kubeconfig="/etc/exhibit/remediation.kubeconfig")[-2:] == [
        "--dry-run=server",
        "--kubeconfig=/etc/exhibit/remediation.kubeconfig",
    ]


def test_build_proposed_action_drops_rejected_commands():
    bad = build_proposed_action("ACT-1", GeminiActionOut(description="x", command="kubectl get secrets -A"), NS)
    assert bad.command is None and bad.status == "none" and "refused" in bad.rejected_reason

    good = build_proposed_action("ACT-1", GeminiActionOut(description="x", command="kubectl rollout undo deploy/a"), NS)
    assert good.status == "pending"
    assert good.command == "kubectl rollout undo deployment/a -n default"


# -- lifecycle ---------------------------------------------------------------


class FakeExecutor:
    def __init__(self, code: int = 0) -> None:
        self.calls: List[List[str]] = []
        self.code = code

    def __call__(self, argv: List[str], timeout: int) -> Tuple[int, str]:
        self.calls.append(argv)
        return self.code, "deployment.apps/paymentservice rolled back"


@pytest.fixture
def svc(tmp_path):
    executor = FakeExecutor()
    service = CaseService(CaseStore(str(tmp_path / "t.db")), ActionRunner(executor, kubeconfig=""), namespace=NS)
    service.executor = executor
    return service


def diagnosed(svc: CaseService, submitted_by=None, command="kubectl rollout undo deployment/paymentservice --to-revision=13"):
    inc = svc.create_incident(AlertIn(alert_name="CheckoutErrors", service="checkoutservice"), submitted_by=submitted_by)
    inc.status = "diagnosed"
    inc.causes = [
        Cause(rank=1, service="paymentservice", cause_type="bad_config", summary="Bad port", confidence=0.9,
              claims=[Claim(text="Port changed", exhibits=["CHG-1"], status="supported")])
    ]
    inc.proposed_action = build_proposed_action("ACT-1", GeminiActionOut(description="Roll back", command=command), NS)
    svc.store.update_incident(inc)
    return inc


def accept(svc: CaseService, inc) -> None:
    svc.record_review(inc.id, ReviewIn(decision="accept", reason="Matches the change"), "alice")


def test_review_requires_diagnosis_and_reason(svc):
    inc = svc.create_incident(AlertIn(alert_name="A", service="frontend"))
    with pytest.raises(Conflict):
        svc.record_review(inc.id, ReviewIn(decision="accept", reason="ok"), "alice")

    inc = diagnosed(svc)
    with pytest.raises(CaseError):
        svc.record_review(inc.id, ReviewIn(decision="accept", reason="  "), "alice")
    with pytest.raises(CaseError):
        svc.record_review(inc.id, ReviewIn(decision="correct", reason="wrong service"), "alice")

    assert svc.record_review(inc.id, ReviewIn(decision="accept", reason="Matches CHG-1"), "alice").status == "confirmed"
    rejected = svc.record_review(inc.id, ReviewIn(decision="reject", reason="Changed my mind"), "bob")
    assert rejected.status == "rejected"
    assert [r.reviewer for r in rejected.reviews] == ["bob", "alice"]


def test_action_needs_dry_run_before_approval(svc):
    inc = diagnosed(svc)
    accept(svc, inc)
    with pytest.raises(Conflict, match="dry run"):
        svc.approve(inc.id, "ACT-1", "alice")
    assert svc.executor.calls == []

    act = svc.dry_run(inc.id, "ACT-1", "alice")
    assert act.status == "dry_run_ready" and act.dry_run_by == "alice"
    assert svc.executor.calls[-1][-1] == "--dry-run=server"

    act = svc.approve(inc.id, "ACT-1", "bob")
    assert act.status == "approved" and act.approved_by == "bob"
    assert svc.executor.calls[-1] == ["kubectl", "rollout", "undo", "deployment/paymentservice", "-n", "default", "--to-revision=13"]

    with pytest.raises(Conflict):
        svc.block(inc.id, "ACT-1", "alice", "too late")
    log = svc.get(inc.id).action_log
    assert [(e.event, e.actor) for e in log] == [("dry_run", "alice"), ("approved", "bob")]


CORRECTION = {"service": "redis-cart", "cause_type": "oom", "summary": "Redis was evicted"}


@pytest.mark.parametrize("verdict", [{"decision": "reject"}, {"decision": "correct", "corrected_cause": CORRECTION}])
def test_action_of_an_overruled_diagnosis_cannot_run(svc, verdict):
    inc = diagnosed(svc)
    svc.dry_run(inc.id, "ACT-1", "alice")
    svc.record_review(inc.id, ReviewIn(reason="Wrong service", **verdict), "alice")
    for step in (svc.dry_run, svc.approve):
        with pytest.raises(Conflict, match="diagnosis behind this action"):
            step(inc.id, "ACT-1", "bob")
    assert len(svc.executor.calls) == 1  # only the dry run from before the review

    # The reviewer can change their mind, and can always block.
    svc.record_review(inc.id, ReviewIn(decision="accept", reason="It was right after all"), "alice")
    assert svc.approve(inc.id, "ACT-1", "bob").status == "approved"


def test_action_of_an_overruled_diagnosis_can_still_be_blocked(svc):
    inc = diagnosed(svc)
    svc.record_review(inc.id, ReviewIn(decision="reject", reason="Wrong service"), "alice")
    assert svc.block(inc.id, "ACT-1", "alice", "Wrong fix").status == "blocked"


def test_memory_uses_the_corrected_cause(svc):
    inc = diagnosed(svc)
    svc.record_review(inc.id, ReviewIn(decision="correct", reason="Wrong service", corrected_cause=CORRECTION), "alice")
    found = svc.store.find_similar_incidents("checkoutservice", "", exclude_id="other")
    assert [(m.service, m.cause_type, m.summary) for m in found] == [("redis-cart", "oom", "Redis was evicted")]
    assert svc.store.find_similar_incidents("redis-cart", "", exclude_id="other")
    assert not svc.store.find_similar_incidents("paymentservice", "", exclude_id="other")  # the cause that was wrong


def test_rerun_drops_the_old_correction_but_keeps_the_review(svc):
    inc = diagnosed(svc)
    svc.record_review(inc.id, ReviewIn(decision="correct", reason="Wrong service", corrected_cause=CORRECTION), "alice")
    rerun = svc.start_investigation(inc.id)
    assert rerun.corrected_cause is None and rerun.reviews[0].corrected_cause.service == "redis-cart"


def test_submitter_cannot_approve_their_own_alert(svc):
    inc = diagnosed(svc, submitted_by="alice")
    svc.dry_run(inc.id, "ACT-1", "alice")
    with pytest.raises(Forbidden):
        svc.approve(inc.id, "ACT-1", "alice")
    accept(svc, inc)
    with pytest.raises(Forbidden):
        svc.approve(inc.id, "ACT-1", "alice")
    assert svc.approve(inc.id, "ACT-1", "bob").status == "approved"


def test_tampered_stored_command_is_refused(svc):
    inc = diagnosed(svc)
    inc.proposed_action = ProposedAction(id="ACT-1", description="x", command="kubectl get secrets -A", status="dry_run_ready")
    svc.store.update_incident(inc)
    accept(svc, inc)
    with pytest.raises(Forbidden):
        svc.approve(inc.id, "ACT-1", "bob")
    assert svc.executor.calls == []


def test_failed_dry_run_keeps_action_pending(svc):
    inc = diagnosed(svc)
    svc.executor.code = 1
    with pytest.raises(CaseError):
        svc.dry_run(inc.id, "ACT-1", "alice")
    assert svc.get(inc.id).proposed_action.status == "pending"


def test_block_needs_reason(svc):
    inc = diagnosed(svc)
    with pytest.raises(CaseError):
        svc.block(inc.id, "ACT-1", "alice", "")
    act = svc.block(inc.id, "ACT-1", "alice", "Chaos experiment, remove it instead")
    assert act.status == "blocked" and act.blocked_by == "alice"
    with pytest.raises(Conflict):
        svc.dry_run(inc.id, "ACT-1", "alice")


# -- auth --------------------------------------------------------------------


def test_reviewer_tokens():
    reviewers = load_reviewers(f"alice:{ALICE}, bob:{BOB}, eve:short")
    assert set(reviewers.values()) == {"alice", "bob"}
    assert identify(f"Bearer {ALICE}", reviewers) == "alice"
    assert identify("Bearer wrong-token-0123456789", reviewers) is None
    assert identify(ALICE, reviewers) is None


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("EXHIBIT_DB_PATH", str(tmp_path / "api.db"))
    monkeypatch.setenv("EXHIBIT_REVIEWERS", f"alice:{ALICE},bob:{BOB}")
    import app.main as main_mod

    importlib.reload(main_mod)
    main_mod.cases.runner = ActionRunner(FakeExecutor(), kubeconfig="")
    return TestClient(main_mod.app), main_mod


def test_api_requires_reviewer_for_decisions_and_actions(client):
    http, main_mod = client
    inc = diagnosed(main_mod.cases, submitted_by="alice")
    urls = [
        (f"/api/incidents/{inc.id}/review", {"decision": "accept", "reason": "ok"}),
        (f"/api/incidents/{inc.id}/actions/ACT-1/dry-run", None),
        (f"/api/incidents/{inc.id}/actions/ACT-1/approve", None),
        (f"/api/incidents/{inc.id}/actions/ACT-1/block", {"reason": "no"}),
    ]
    for url, body in urls:
        assert http.post(url, json=body).status_code == 401
        assert http.post(url, json=body, headers={"Authorization": "Bearer nope-nope-nope-nope"}).status_code == 401

    alice = {"Authorization": f"Bearer {ALICE}"}
    bob = {"Authorization": f"Bearer {BOB}"}
    assert http.post(f"/api/incidents/{inc.id}/actions/ACT-1/approve", headers=bob).status_code == 409
    assert http.post(f"/api/incidents/{inc.id}/actions/ACT-1/dry-run", headers=alice).json()["status"] == "dry_run_ready"
    assert http.post(f"/api/incidents/{inc.id}/actions/ACT-1/approve", headers=alice).status_code == 403
    assert http.post(f"/api/incidents/{inc.id}/actions/ACT-1/approve", headers=bob).status_code == 409  # not reviewed yet
    assert http.post(f"/api/incidents/{inc.id}/review", json={"decision": "accept", "reason": "ok"}, headers=bob).status_code == 200
    res = http.post(f"/api/incidents/{inc.id}/actions/ACT-1/approve", headers=bob)
    assert res.status_code == 200 and res.json()["approved_by"] == "bob"


def test_api_fails_closed_without_reviewers(client, monkeypatch):
    http, main_mod = client
    monkeypatch.setenv("EXHIBIT_REVIEWERS", "")
    inc = diagnosed(main_mod.cases)
    res = http.post(f"/api/incidents/{inc.id}/actions/ACT-1/dry-run", headers={"Authorization": f"Bearer {ALICE}"})
    assert res.status_code == 503


def test_alert_submitter_is_recorded(client):
    http, _ = client
    res = http.post("/api/alerts", json={"alert_name": "A", "service": "frontend"}, headers={"Authorization": f"Bearer {ALICE}"})
    assert res.json()["submitted_by"] == "alice"
    assert http.post("/api/alerts", json={"alert_name": "A", "service": "frontend"}).status_code == 401


# -- service names -------------------------------------------------------------


@pytest.mark.parametrize("bad", ['frontend"} or {app=~".+', "Frontend", "a b", "x" * 64, "-lead", "trail-", ""])
def test_alert_rejects_bad_service_names(client, bad):
    http, _ = client
    assert http.post("/api/alerts", json={"alert_name": "A", "service": bad}, headers={"Authorization": f"Bearer {ALICE}"}).status_code == 422


def test_tools_refuse_bad_service_names_without_querying():
    evil = 'frontend"} |~ ".*" or {app=~".+'
    assert get_logs(evil, "s", "e", "ERROR", "LOG-1")["status"] == "invalid_request"
    assert get_metrics(evil, "p95_latency", "s", "e", "MET-1")["status"] == "invalid_request"
    assert get_traces(evil, "s", "e", 10, "TRACE-1")["status"] == "invalid_request"


def test_whoami(client):
    http, _ = client
    assert http.get("/api/me").status_code == 401
    assert http.get("/api/me", headers={"Authorization": f"Bearer {BOB}"}).json() == {"reviewer": "bob"}


def test_a_pasted_command_or_a_shared_token_signs_nobody_in():
    pasted = "$(openssl rand -hex 16)"
    assert load_reviewers(f"alice:{pasted},bob:{pasted}") == {}
    assert load_reviewers(f"alice:{ALICE},bob:{ALICE}") == {}
    assert load_reviewers(f"alice:{ALICE},bob:{pasted}") == {ALICE: "alice"}
