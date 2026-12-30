"""A failure that was solved once is solved the same way again, without a model. And each issue type can have its own model."""

from datetime import datetime
from types import SimpleNamespace

import pytest
from test_simulation import UNDO
from test_watch import Ward

from app import autopilot_policy
from app.gemini_client import GeminiClient
from app.orchestrator import InvestigationOrchestrator
from app.runbooks import issue_type
from app.schemas import AlertmanagerAlert, Automation, GeminiDiagnosisOut, ReviewIn, SettleIn
from intelligence import failover


class Shop(Ward):
    """The checkout incident, investigated in compact mode with a stand-in model that counts how often it is asked."""

    def __init__(self, *args):
        super().__init__(*args)
        self.asked = 0

    def investigate(self, scenario="S10", blind=False):
        self.sim.cluster.reset()
        self.at += 400  # the second time is later, so it is a rollout of its own
        self.wait(self.at)
        alert = self.sim.inject(self.sim.Inject(scenario_id=scenario))["alert"]
        alert = {**alert, "fingerprint": f"run-{len(self.svc.list())}"}
        self.sim.cluster.alert_id = alert["fingerprint"]
        case = self.svc.receive_alertmanager([AlertmanagerAlert(**alert)])[0].id
        self.svc.store.save_lab_answer(case, {"service": "x"} if blind else {"service": "x", "picked": "1"})
        shop = self

        class Counted(InvestigationOrchestrator):
            def _diagnose(self, gemini, incident, evidence, notes):
                shop.asked += 1
                gemini.calls += 1
                cited = [e for t in incident.tool_log if t.tool in ("get_recent_changes", "get_logs") for e in t.exhibits]
                return GeminiDiagnosisOut.model_validate({
                    "causes": [{"rank": 1, "service": incident.service, "cause_type": "bad_config", "summary": "Wrong payment port",
                                "confidence": 0.9, "claims": [{"text": "The port changed", "exhibits": cited}]}],
                    "proposed_action": {"description": "Roll back.", "command": UNDO if scenario == "S10" else None}, "unknowns": []})

        stats = dict(total_tokens=0, peak_prompt_tokens=0, calls=0, retries=0, cost_usd=0, model_label="test")
        self.orchestrator = Counted(self.svc.store, lambda: SimpleNamespace(**stats))
        return self.orchestrator.investigate(case)

    def again(self, case):
        self.svc.start_investigation(case)
        return self.orchestrator.investigate(case)

    def solve(self, case, recovered="recovered"):
        action = self.svc.get(case).proposed_action.id
        self.svc.record_review(case, ReviewIn(decision="accept", reason="Matches the change"), "alice")
        self.svc.dry_run(case, action, "alice")
        self.svc.approve(case, action, "bob", "Go")
        if recovered:
            tx = next(t for t in self.svc.transactions(case) if t.kind == "execute")
            self.svc.settle(tx.id, SettleIn(result=recovered, note="Placed an order"), "alice")


@pytest.fixture
def shop(tmp_path, simulator, monkeypatch):
    monkeypatch.setenv("EXHIBIT_AI_MODE", "compact")
    return Shop(tmp_path / "recall.db", simulator, monkeypatch)


def test_the_demo_first_with_ai_then_from_memory(shop):
    first = shop.investigate()
    assert first.decision_source == "model" and first.metrics.api_requests == 1
    shop.solve(first.id)

    second = shop.investigate()
    assert shop.asked == 1  # the model was not asked again
    assert second.status == "diagnosed" and second.decision_source == "memory" and second.solved_like == first.id
    assert second.metrics.api_requests == 0 and second.metrics.cost_usd == 0 and second.metrics.model == ""
    assert second.proposed_action.command == first.proposed_action.command
    assert second.proposed_action.status == "pending"  # it still needs a person
    cited = {e for claim in second.causes[0].claims for e in claim.exhibits}
    assert cited and cited <= {e for step in second.tool_log for e in step.exhibits}  # its own evidence, not the old one
    shop.solve(second.id)
    assert shop.investigate().decision_source == "memory"


def test_a_fix_without_a_known_result_is_no_proof(shop):
    first = shop.investigate()
    shop.solve(first.id, recovered=None)
    assert shop.investigate().decision_source == "model"  # nobody knows yet whether it helped


def test_a_recovery_that_the_checks_saw_is_proof(shop):
    first = shop.investigate()
    shop.solve(first.id, recovered=None)
    shop.until(shop.at + 330)
    assert shop.watch(first.id).status == "recovered"
    assert shop.investigate().decision_source == "memory"


def test_a_fix_that_did_not_hold_is_not_repeated(shop):
    shop.solve(shop.investigate().id)
    repeat = shop.investigate()
    assert repeat.decision_source == "memory"
    shop.solve(repeat.id, recovered="not_recovered")
    assert shop.investigate().decision_source == "model"


def test_a_rejected_repeat_stops_the_reuse(shop):
    shop.solve(shop.investigate().id)
    shop.svc.record_review(shop.investigate().id, ReviewIn(decision="reject", reason="Something else"), "alice")
    assert shop.investigate().decision_source == "model"


@pytest.mark.parametrize("decision", ["reject", "correct"])
def test_changing_ones_mind_after_the_recovery_stops_the_reuse(shop, decision):
    first = shop.investigate()
    shop.solve(first.id)
    cause = {"service": "paymentservice", "cause_type": "latency", "summary": "It was this"} if decision == "correct" else None
    shop.svc.record_review(first.id, ReviewIn(decision=decision, reason="On reflection", corrected_cause=cause), "alice")
    assert shop.investigate().decision_source == "model"


def test_a_blocked_repeat_stops_the_reuse(shop):
    shop.solve(shop.investigate().id)
    repeat = shop.investigate()
    shop.svc.block(repeat.id, repeat.proposed_action.id, "alice", "Not this time")
    assert shop.investigate().decision_source == "model"


def test_investigating_again_does_not_erase_a_block(shop):
    shop.solve(shop.investigate().id)
    repeat = shop.investigate()
    shop.svc.block(repeat.id, repeat.proposed_action.id, "alice", "Not this time")
    assert shop.again(repeat.id).decision_source == "model"  # nor on the incident itself
    assert shop.investigate().decision_source == "model"


def test_a_failure_counts_even_if_a_later_repeat_worked(shop):
    first, second = shop.investigate(), None
    shop.solve(first.id)
    second = shop.investigate()
    shop.solve(second.id)
    tx = next(t for t in shop.svc.transactions(first.id) if t.kind == "execute")
    shop.svc.settle(tx.id, SettleIn(result="not_recovered", note="Orders still fail"), "alice")
    assert shop.investigate().decision_source == "model"


def test_doubts_carry_over_and_automatic_fixes_do_not_inherit_a_persons_approval(shop):
    first = shop.investigate()
    shop.solve(first.id)
    saved = shop.svc.get(first.id)
    saved.causes.append(saved.causes[0].model_copy(update={"rank": 2, "service": "paymentservice", "confidence": 0.85}))
    saved.unknowns = ["Why the port changed"]
    shop.svc.store.update_incident(saved)
    repeat = shop.investigate()
    assert repeat.decision_source == "memory" and repeat.causes[1].confidence == 0.85 and "Why the port changed" in repeat.unknowns
    now = datetime.fromisoformat(shop.svc.now())
    failing = {c.label for c in autopilot_policy.judge(shop.svc.store, repeat, "default", now) if not c.ok}
    assert {"One clear cause", "Remembered fix"} <= failing


def test_a_failed_repeat_counts_after_its_evidence_changed(shop):
    shop.solve(shop.investigate().id)
    repeat = shop.investigate()
    shop.solve(repeat.id, recovered="not_recovered")
    shop.again(repeat.id)  # its newest rollout is now the rollback
    assert shop.investigate().decision_source == "model"


def test_automatic_fixes_notice_that_another_repeat_failed(shop):
    first = shop.investigate()
    shop.solve(first.id)
    saved = shop.svc.get(first.id)
    saved.automation = Automation(status="fixed", step="Fixed", started_at=shop.svc.now())
    shop.svc.store.update_incident(saved)
    other, repeat = shop.investigate(), shop.investigate()
    assert repeat.decision_source == "memory"
    shop.svc.block(other.id, other.proposed_action.id, "alice", "Not this time")
    checks = autopilot_policy.judge(shop.svc.store, repeat, "default", datetime.fromisoformat(shop.svc.now()))
    assert "Remembered fix" in {c.label for c in checks if not c.ok}


def test_automatic_fixes_check_the_source_again(shop):
    first = shop.investigate()
    shop.solve(first.id)
    saved = shop.svc.get(first.id)
    saved.automation = Automation(status="fixed", step="Fixed", started_at=shop.svc.now())
    shop.svc.store.update_incident(saved)
    repeat = shop.investigate()
    check = lambda: next(c.ok for c in autopilot_policy.judge(  # noqa: E731
        shop.svc.store, repeat, "default", datetime.fromisoformat(shop.svc.now())) if c.label == "Remembered fix")
    assert check()
    shop.svc.record_review(first.id, ReviewIn(decision="reject", reason="It was something else"), "alice")
    assert not check()


def test_another_failure_and_a_blind_exercise_ask_the_model(shop):
    shop.solve(shop.investigate().id)
    assert shop.investigate("S11").decision_source == "model"
    assert shop.investigate("S04").decision_source == "model"
    assert shop.investigate(blind=True).decision_source == "model"


def test_missing_evidence_asks_the_model(shop, simulator):
    shop.solve(shop.investigate().id)
    simulator.cluster.down_sources = ["jaeger"]
    assert shop.investigate().decision_source == "model"


# -- a model for each type of issue ---------------------------------------------------


@pytest.fixture
def keys(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "a-test")
    monkeypatch.setenv("GEMINI_API_KEY", "b-test")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-6-luna")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setenv("EXHIBIT_AI_PROVIDER", "openai")
    monkeypatch.setenv("EXHIBIT_AI_ROUTES", "errors=openai, latency=gemini, memory=gemini/gemini-3.5-flash, crash=nonsense")
    monkeypatch.setattr(failover, "_resting", {})


def test_alerts_are_sorted_by_type():
    assert issue_type("CheckoutHighErrorRate", "error_rate_pct") == "errors"
    assert issue_type("FrontendHighLatency", "http_request_duration_p95_ms") == "latency"
    assert issue_type("PodRestarts", "kube_pod_container_status_restarts_total") == "crash"


@pytest.mark.parametrize("issue, model", [
    ("errors", "gpt-6-luna"), ("latency", "gemini-3.5-flash-lite"), ("memory", "gemini-3.5-flash"), ("crash", "gpt-6-luna")])
def test_each_type_gets_its_model_and_keeps_a_backup(keys, issue, model):
    client = GeminiClient()
    client.route(issue)
    assert client.model == model and len(client.providers) == 2


def test_route_gives_way_to_failover_and_to_an_explicit_choice(keys):
    failover.rest("gemini", 60)
    client = GeminiClient()
    client.route("memory")
    assert client.model == "gpt-6-luna"
    client = GeminiClient(provider="openai")
    client.route("latency")
    assert client.model == "gpt-6-luna" and client.providers == ["openai"]
