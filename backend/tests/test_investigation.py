"""The investigation loop and tools, run for real against the simulator with a scripted Gemini."""

from __future__ import annotations

import asyncio
import importlib
import json
import threading
from types import SimpleNamespace
from typing import Any, Dict, List

import pytest
from fastapi.testclient import TestClient
from google.genai import types

from app import gemini_client as gc
from app.cases import CaseService, build_proposed_action
from app.gemini_client import GeminiClient, GeminiUnavailable
from app.orchestrator import InvestigationOrchestrator, _publish, subscribe, unsubscribe, window_for
from app.remediation import parse_command
from app.schemas import AdversarialCheck, AlertIn, AlertmanagerAlert, GeminiActionOut, ReviewIn
from app.store import CaseStore
from app.tools.changes import get_recent_changes
from app.tools.jaeger import _trace_edges, get_service_graph, get_traces
from app.tools.k8s import get_k8s_events
from app.tools.logs import get_logs
from app.tools.prometheus import canonical_metric, get_metrics
from app.tools.redact import redact_text

# -- scripted Gemini -----------------------------------------------------------


def says(*parts: types.Part, prompt: int = 100, total: int = 120, model: str = "gemini-test-001") -> Any:
    content = types.Content(role="model", parts=list(parts))
    return SimpleNamespace(
        candidates=[SimpleNamespace(content=content)],
        text="".join(p.text or "" for p in parts),
        usage_metadata=SimpleNamespace(prompt_token_count=prompt, total_token_count=total),
        model_version=model,
    )


def call(name: str, **args: Any) -> types.Part:
    return types.Part(function_call=types.FunctionCall(name=name, args=args))


def text(value: str) -> types.Part:
    return types.Part(text=value)


def diagnosis(exhibits: List[str], confidence: float = 0.9, command: Any = None, **extra: Any) -> Any:
    cause = {
        "rank": 1, "service": "checkoutservice", "cause_type": "bad_config", "summary": "Wrong payment port", "confidence": confidence,
        "claims": [{"text": "The port changed", "exhibits": exhibits}],
    }
    return says(text(json.dumps({"causes": [cause], "unknowns": [], "timeline": [], "proposed_action": {"description": "Roll back", "command": command}, **extra})))


class ScriptedGemini:
    """Plays back replies in order. An exception in the script is raised."""

    def __init__(self, *script: Any) -> None:
        self.script = list(script)
        self.requests: List[Dict[str, Any]] = []
        self.models = self

    def generate_content(self, model: str, contents: Any, config: Any = None) -> Any:
        self.requests.append({"model": model, "contents": list(contents) if isinstance(contents, list) else contents})
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


@pytest.fixture(autouse=True)
def _no_cooldown(monkeypatch):
    monkeypatch.setenv("EXHIBIT_AI_MODE", "agent")
    gc._cooling_down.clear()
    yield
    gc._cooling_down.clear()


@pytest.fixture
def lab(tmp_path, simulator):
    """Inject a scenario, take its alert, and investigate it with a script."""
    store = CaseStore(str(tmp_path / "t.db"))
    cases = CaseService(store)

    def run(scenario: str, *script: Any, models=("gemini-test",)):
        alert = simulator.inject(simulator.Inject(scenario_id=scenario))["alert"]
        inc = cases.receive_alertmanager([AlertmanagerAlert(**{**alert, "fingerprint": f"{scenario}-{len(cases.list())}"})])[0]
        fake = ScriptedGemini(*script)
        orch = InvestigationOrchestrator(store, lambda: GeminiClient(models=list(models), client=fake, sleep=lambda _: None))
        return orch.investigate(inc.id), fake

    return SimpleNamespace(run=run, store=store, cases=cases, sim=simulator)


# -- tools against the simulator -----------------------------------------------


def window(sim: Any, scenario: str):
    alert = sim.inject(sim.Inject(scenario_id=scenario))["alert"]
    return window_for(alert["startsAt"])


def test_change_tool_shows_the_diff_to_gemini(simulator):
    start, end = window(simulator, "S10")
    res = get_recent_changes("default", start, end, "CHG-1")
    assert "PAYMENT_SERVICE_ADDR 'paymentservice:50051' -> 'paymentservice:50052'" in res["summary"]
    assert res["exhibit"]["diff"][0]["after"] == "paymentservice:50052"


def test_change_tool_ignores_old_rollouts(simulator):
    simulator.cluster.roll_out("adservice", simulator.cluster.clock() - 3 * 3600, env={"X": "1"})
    start, end = window_for(simulator.iso(simulator.cluster.clock()))
    assert get_recent_changes("default", start, end, "CHG-1")["exhibit_id"] is None


def test_event_tool_reports_oom_kills(simulator):
    start, end = window(simulator, "S07")
    res = get_k8s_events("default", start, end, "EVT-1")
    assert "OOMKilled" in res["summary"] and "recommendationservice" in res["summary"]


def test_traces_locate_the_slow_service_not_the_caller(simulator):
    start, end = window(simulator, "S01")
    res = get_traces("frontend", start, end, 20, "TRACE-1")
    assert "Most self time: productcatalogservice" in res["summary"]


def test_metrics_report_onset_and_healthy_services(simulator):
    start, end = window(simulator, "S01")
    assert "ANOMALY from" in get_metrics("productcatalogservice", "p95_latency", start, end, "MET-1")["summary"]
    assert "no anomaly" in get_metrics("paymentservice", "p95_latency", start, end, "MET-2")["summary"]
    assert "DROPPED" in get_metrics("cartservice", "request_rate", *window(simulator, "S04"), "MET-3")["summary"]


def test_logs_fall_back_to_pods_when_loki_is_down(simulator):
    start, end = window(simulator, "S10")
    assert "connection refused" in get_logs("checkoutservice", start, end, "ERROR", "LOG-1")["summary"]
    simulator.cluster.down_sources = ["loki"]
    res = get_logs("checkoutservice", start, end, "ERROR", "LOG-2")
    assert "connection refused" in res["summary"] and "kubernetes-pod-logs" in res["summary"]


@pytest.mark.parametrize(
    "source, query",
    [
        ("prometheus", lambda: get_metrics("frontend", "p95_latency", "", "", "MET-1")),
        ("jaeger", lambda: get_traces("frontend", "", "", 5, "TRACE-1")),
        ("jaeger", get_service_graph),
        ("kubernetes", lambda: get_k8s_events("default", "", "", "EVT-1")),
        ("kubernetes", lambda: get_recent_changes("default", "", "", "CHG-1")),
    ],
)
def test_a_source_that_is_down_is_reported_unavailable(simulator, source, query):
    simulator.cluster.down_sources = [source]
    assert query()["status"] == "unavailable"


def test_metric_names():
    assert canonical_metric("http_request_duration_p95_ms") == "p95_latency"
    assert canonical_metric("kube_pod_container_status_restarts_total") == "restarts"
    assert get_metrics("frontend", "vibes", "", "", "MET-1")["status"] == "invalid_request"


def test_redaction_covers_json_logs():
    cleaned = redact_text('{"password":"hunter2","api_key": "abc123","user":"x"}')
    assert "hunter2" not in cleaned and "abc123" not in cleaned and '"user":"x"' in cleaned


# -- the loop ------------------------------------------------------------------


def test_investigation_links_evidence_and_counts_every_call(lab):
    inc, fake = lab.run(
        "S10",
        says(call("get_recent_changes"), call("get_logs", service="checkoutservice")),
        says(text("The payment port changed.")),
        diagnosis(
            ["CHG-1", "MET-99"],
            command="kubectl rollout undo deployment/checkoutservice",
            timeline=[
                {"time": "2026-12-12T14:00:00Z", "text": "Port changed", "exhibits": ["CHG-1"]},
                {"time": "2026-12-12T14:01:00Z", "text": "Uncited", "exhibits": []},
            ],
        ),
    )
    assert inc.status == "diagnosed" and inc.data_source == "simulated"
    assert inc.causes[0].claims[0].exhibits == ["CHG-1"]  # the invented MET-99 is gone
    assert [t.tool for t in inc.tool_log] == ["get_recent_changes", "get_logs"]
    assert inc.metrics.tokens_total == 360 and inc.metrics.tool_calls == 2 and inc.metrics.model == "gemini-test-001"
    assert inc.proposed_action.status == "pending"
    assert [t.text for t in inc.timeline if t.source == "gemini"] == ["Port changed"]
    # Gemini is sent the tool results, including the actual diff.
    sent = fake.requests[1]["contents"][-1].parts[0].function_response.response
    assert "50052" in sent["summary"]


def test_unproven_diagnosis_triggers_another_attempt(lab):
    inc, fake = lab.run(
        "S10",
        says(call("get_logs", service="checkoutservice")),
        says(text("Not sure.")),
        diagnosis([], confidence=0.4),
        says(call("get_recent_changes")),
        says(text("Found it.")),
        diagnosis(["CHG-1"]),
    )
    assert [t.kind for t in inc.tool_log] == ["tool", "attempt", "tool"]
    assert inc.tool_log[1].attempt == 2 and "no verified exhibit" in inc.tool_log[1].summary
    assert inc.metrics.attempts == 2 and inc.causes[0].confidence == 0.9


def test_tool_call_limit(lab, monkeypatch):
    monkeypatch.setenv("MAX_TOOL_CALLS", "2")
    calls = [call("get_metrics", service=s, metric="p95_latency") for s in ("frontend", "cartservice", "adservice")]
    inc, _ = lab.run("S10", says(*calls), diagnosis(["MET-1"]))
    assert inc.metrics.tool_calls == 2 and inc.status == "diagnosed"


def test_repeated_call_is_not_run_twice(lab):
    inc, _ = lab.run("S10", says(call("get_service_graph")), says(call("get_service_graph"), call("get_recent_changes")), says(text("ok")), diagnosis(["CHG-1"]))
    assert inc.metrics.tool_calls == 2


@pytest.mark.parametrize("command,expected", [(None, "Roll back"), ("kubectl delete namespace default", None)])
def test_unavailable_source_caps_confidence_and_is_listed(lab, command, expected):
    lab.sim.cluster.down_sources = ["jaeger"]
    inc, _ = lab.run("S10", says(call("get_service_graph"), call("get_recent_changes")), says(text("ok")), diagnosis(["CHG-1"], command=command))
    assert inc.inconclusive and inc.proposed_action is None
    assert inc.initial_suggestion == expected
    assert lab.store.get_incident(inc.id).initial_suggestion == expected
    assert inc.causes[0].confidence == 0.65
    assert any("jaeger" in u for u in inc.unknowns)
    assert inc.tool_log[0].status == "unavailable"
    assert lab.cases.start_investigation(inc.id).initial_suggestion is None


def blames(service: str, cause_type: str, exhibits: List[str]) -> Any:
    cause = {"rank": 1, "service": service, "cause_type": cause_type, "summary": "s", "confidence": 0.9, "claims": [{"text": "t", "exhibits": exhibits}]}
    return says(text(json.dumps({"causes": [cause]})))


def test_adversarial_check_catches_a_healthy_metric_on_the_blamed_service(lab):
    """S01 slows productcatalogservice. Blaming adservice contradicts adservice's own normal latency."""
    tools = (says(*[call("get_metrics", service=s, metric="latency") for s in ("adservice", "productcatalogservice")]), says(text("ok")))
    wrong, _ = lab.run("S01", *tools, blames("adservice", "latency", ["MET-1"]))
    assert wrong.adversarial_check.status == "warning"
    assert "its own p95_latency metric looks normal (MET-1)" in wrong.adversarial_check.note

    right, _ = lab.run("S01", *tools, blames("productcatalogservice", "latency", ["MET-4"]))
    assert right.adversarial_check.status == "passed"


def test_adversarial_check_warns_when_a_source_was_down(lab):
    lab.sim.cluster.down_sources = ["jaeger"]
    inc, _ = lab.run("S10", says(call("get_service_graph"), call("get_recent_changes")), says(text("ok")), diagnosis(["CHG-1"]))
    assert inc.adversarial_check.status == "warning" and "get_service_graph" in inc.adversarial_check.note


def test_old_case_files_with_a_verified_check_still_load():
    assert AdversarialCheck(status="verified", note="old").status == "passed"


def test_alert_text_is_redacted_in_every_prompt(lab):
    inc = lab.cases.create_incident(AlertIn(alert_name="Slow", service="frontend", summary="Failing for jane@example.com, password=hunter2"))
    fake = ScriptedGemini(says(call("get_recent_changes")), says(text("ok")), diagnosis(["CHG-1"]))
    InvestigationOrchestrator(lab.store, lambda: GeminiClient(models=["m"], client=fake, sleep=lambda _: None)).investigate(inc.id)
    sent = str([r["contents"] for r in fake.requests])
    assert "[REDACTED_EMAIL]" in sent
    assert "jane@example.com" not in sent and "hunter2" not in sent
    assert "jane@example.com" in lab.cases.get(inc.id).summary  # the engineer still sees the original


def test_invalid_output_is_repaired_once_then_fails_with_the_raw_text_kept(lab):
    tools = (says(call("get_recent_changes")), says(text("ok")))
    inc, _ = lab.run("S10", *tools, says(text("not json")), diagnosis(["CHG-1"]))
    assert inc.status == "diagnosed"

    inc, _ = lab.run("S10", *tools, says(text("not json")), says(text("still not json")))
    assert inc.status == "failed" and "invalid output twice" in inc.error
    kept = [row["payload"] for row in lab.store.list_audit(inc.id) if row["event"] == "invalid_model_output"]
    assert "still not json" in str(kept[0])


OVERLOADED = RuntimeError("503 UNAVAILABLE. {'error': {'code': 503, 'message': 'High demand.'}}")


def test_api_failure_keeps_partial_evidence(lab):
    inc, _ = lab.run("S10", says(call("get_recent_changes")), *[OVERLOADED] * 4)
    assert inc.status == "failed" and "API unavailable after 3 retries" in inc.error and "High demand" in inc.error
    assert inc.tool_log[0].exhibits and lab.store.get_exhibit(inc.tool_log[0].exhibits[0])
    assert inc.metrics.retries == 3
    entries = lab.cases.get(inc.id).tool_log
    retries = [t for t in entries if t.kind == "retry"]
    assert len(retries) == 3
    assert all(t.stream_event()["type"] == "retry" and t.retry_delay_s > 0 for t in retries)
    assert inc.metrics.tool_calls == len([t for t in entries if t.kind == "tool"])
    assert [t.step for t in entries] == list(range(1, len(entries) + 1))


def test_overloaded_model_falls_back_and_says_so(lab):
    inc, fake = lab.run(
        "S10", says(call("get_recent_changes")), OVERLOADED, OVERLOADED, says(text("ok"), model="backup-001"), diagnosis(["CHG-1"]),
        models=("main", "backup"),
    )
    assert inc.status == "diagnosed"
    assert [r["model"] for r in fake.requests] == ["main", "main", "main", "backup", "backup"]
    assert next(t for t in inc.tool_log if t.kind == "fallback").tool == "backup"
    assert "backup-001" in inc.metrics.model


NO_QUOTA = RuntimeError("429 RESOURCE_EXHAUSTED. {'error': {'message': 'Quota exceeded', 'quotaId': 'GenerateRequestsPerDayPerProjectPerModel-FreeTier', 'retryDelay': '55001s'}}")


def test_used_up_daily_quota_switches_model_without_retrying(lab):
    inc, fake = lab.run("S10", NO_QUOTA, says(call("get_recent_changes")), says(text("ok")), diagnosis(["CHG-1"]), models=("main", "backup"))
    assert [r["model"] for r in fake.requests] == ["main", "backup", "backup", "backup"]
    assert inc.status == "diagnosed" and "quota" in inc.tool_log[0].summary
    assert GeminiClient(models=["main", "backup"]).model == "backup"  # the next investigation starts there


def test_used_up_daily_quota_without_fallback_says_when_it_resets(lab):
    inc, fake = lab.run("S10", NO_QUOTA)
    assert len(fake.requests) == 1
    assert inc.status == "failed" and "daily request quota" in inc.error and "midnight Pacific" in inc.error


def test_a_refused_request_is_not_retried():
    fake = ScriptedGemini(RuntimeError("400 INVALID_ARGUMENT. {'error': {'message': 'API key not valid'}}"))
    with pytest.raises(GeminiUnavailable, match="API key not valid"):
        GeminiClient(models=["m", "n"], client=fake, sleep=lambda _: None).generate("hi")
    assert len(fake.requests) == 1


def test_exhibits_of_different_incidents_do_not_collide(lab):
    script = lambda: (says(call("get_recent_changes")), says(text("ok")))
    first, _ = lab.run("S10", *script(), diagnosis(["CHG-1"]))
    second, _ = lab.run("S11", *script(), diagnosis(["CHG-2"]))
    a, b = first.tool_log[0].exhibits[0], second.tool_log[0].exhibits[0]
    assert a != b
    assert "PAYMENT" in json.dumps(lab.store.get_exhibit(a)) and "PRODUCT_CATALOG" in json.dumps(lab.store.get_exhibit(b))


def test_events_reach_a_waiting_subscriber_from_another_thread():
    async def go() -> Dict[str, Any]:
        q = subscribe("INC-1")
        try:
            threading.Thread(target=_publish, args=("INC-1", {"type": "complete"})).start()
            return await asyncio.wait_for(q.get(), timeout=2)
        finally:
            unsubscribe("INC-1", q)

    assert asyncio.run(go()) == {"type": "complete"}


# -- alerts, actions and the API -------------------------------------------------


def test_alertmanager_webhook(lab):
    firing = {
        "status": "firing", "fingerprint": "abc", "startsAt": "2026-12-12T14:03:00.123456789Z",
        "labels": {"alertname": "FrontendHighLatency", "service": "frontend", "severity": "critical"}, "annotations": {"summary": "Slow"},
    }
    got = lab.cases.receive_alertmanager(
        [
            AlertmanagerAlert(**firing),
            AlertmanagerAlert(**firing),  # Alertmanager repeats itself
            AlertmanagerAlert(**{**firing, "status": "resolved", "fingerprint": "b"}),
            AlertmanagerAlert(**{**firing, "labels": {"alertname": "Watchdog"}, "fingerprint": "c"}),
        ]
    )
    assert [i.service for i in got] == ["frontend"]
    assert got[0].firing_time == "2026-12-12T14:03:00.123456Z"
    assert lab.cases.receive_alertmanager([AlertmanagerAlert(**firing)]) == []


def test_compact_investigation_requires_review(lab, monkeypatch):
    from app.cases import Conflict

    monkeypatch.setenv("EXHIBIT_AI_MODE", "compact")
    inc, fake = lab.run("S10", diagnosis(["CHG-1"], command="kubectl rollout undo deployment/checkoutservice"))
    assert len(fake.requests) == 1
    assert inc.status == "diagnosed"
    action = inc.proposed_action.id
    with pytest.raises(Conflict, match="accept the diagnosis"):
        lab.cases.dry_run(inc.id, action, "alice")
    lab.cases.record_review(inc.id, ReviewIn(decision="accept", reason="Matches CHG-1"), "alice")
    assert lab.cases.dry_run(inc.id, action, "alice").status == "dry_run_ready"


def test_compact_failure_does_not_retry(lab, monkeypatch):
    monkeypatch.setenv("EXHIBIT_AI_MODE", "compact")
    inc, fake = lab.run("S10", OVERLOADED)
    assert len(fake.requests) == 1
    assert inc.status == "failed" and inc.tool_log


def test_openai_diagnosis(monkeypatch):
    import httpx
    from app.schemas import GeminiDiagnosisOut

    monkeypatch.setenv("EXHIBIT_AI_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-test")
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    for name in ("OPENAI_MODEL", "OPENAI_PRICE_INPUT_PER_1M", "OPENAI_PRICE_OUTPUT_PER_1M"):
        monkeypatch.delenv(name, raising=False)
    def post(url, **kwargs):
        assert kwargs["headers"]["Authorization"] == "Bearer test"
        assert kwargs["json"]["store"] is False
        assert kwargs["json"]["response_format"] == {"type": "json_object"}
        assert kwargs["json"]["model"] == "gpt-6-luna"
        assert kwargs["json"]["reasoning_effort"] == "none" and "temperature" not in kwargs["json"]
        return httpx.Response(200, json={
            "model": "gpt-6-luna",
            "choices": [{"finish_reason": "stop", "message": {"content": diagnosis(["CHG-1"]).text}}],
            "usage": {"prompt_tokens": 100, "total_tokens": 120},
        })

    monkeypatch.setattr(httpx, "post", post)
    client = GeminiClient(provider="openai")
    result = client.generate("Diagnose", types.GenerateContentConfig(
        response_mime_type="application/json", response_schema=GeminiDiagnosisOut, temperature=0.1))
    assert GeminiDiagnosisOut.model_validate_json(result.text).causes
    assert client.calls == 1 and client.total_tokens == 120
    assert client.cost_usd == pytest.approx((100 * 0.10 + 20 * 0.50) / 1_000_000)


def test_approved_rollback_fixes_the_simulated_fault_and_a_dry_run_does_not(lab):
    inc, _ = lab.run("S10", says(call("get_recent_changes")), says(text("ok")), diagnosis(["CHG-1"], command="kubectl rollout undo deployment/checkoutservice"))
    act = inc.proposed_action.id
    out = lab.cases.dry_run(inc.id, act, "alice").dry_run_output
    assert "rolled back (server dry run)" in out and lab.sim.state()["injected"]["active"]
    lab.cases.record_review(inc.id, ReviewIn(decision="accept", reason="Matches CHG-1"), "alice")
    done = lab.cases.approve(inc.id, act, "bob")
    assert "rolled back" in done.execution_output and not lab.sim.state()["injected"]["active"]
    assert "simulated" in lab.cases.get(inc.id).action_log[-1].note


def test_restart_is_dry_run_as_a_patch():
    cmd = parse_command("kubectl rollout restart deployment/cartservice", "default")
    argv = cmd.argv(dry_run=True)
    assert argv[1] == "patch" and argv[-1] == "--dry-run=server" and "restartedAt" in argv[-2]
    assert cmd.argv() == ["kubectl", "rollout", "restart", "deployment/cartservice", "-n", "default"]


def test_interrupted_investigation_can_be_run_again(lab):
    inc = lab.cases.receive_alertmanager([AlertmanagerAlert(labels={"alertname": "A", "service": "frontend"})])[0]
    lab.cases.start_investigation(inc.id)
    assert lab.cases.recover_interrupted() == 1
    assert lab.cases.get(inc.id).status == "failed"
    assert lab.cases.start_investigation(inc.id).status == "investigating"


def test_rerun_does_not_replay_old_steps(lab):
    inc, _ = lab.run("S10", says(call("get_recent_changes")), says(text("ok")), diagnosis(["CHG-1"]))
    assert inc.tool_log
    assert lab.cases.start_investigation(inc.id).tool_log == []


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("EXHIBIT_REVIEWERS", "alice:alice-token-0123456789")
    def start() -> TestClient:
        monkeypatch.setenv("EXHIBIT_DB_PATH", str(tmp_path / "api.db"))
        import app.main as main_mod

        importlib.reload(main_mod)
        return TestClient(main_mod.app)

    return start


def test_simulator_controls_are_not_mounted(api, simulator, monkeypatch):
    http = api()
    http.headers.update({"Authorization": "Bearer alice-token-0123456789"})
    assert http.get("/api/config").json()["data_source"] == "simulated"
    assert http.get("/api/sim/state").status_code == 404

    # An explicit empty value prevents load_dotenv from restoring a local simulator URL.
    monkeypatch.setenv("EXHIBIT_SIMULATOR_URL", "")
    http = api()
    http.headers.update({"Authorization": "Bearer alice-token-0123456789"})
    assert http.get("/api/config").json()["data_source"] == "cluster"
    assert http.post("/api/sim/inject", json={"scenario_id": "S10"}).status_code == 404


def test_stream_of_a_failed_investigation_says_why(api):
    http = api()
    http.headers.update({"Authorization": "Bearer alice-token-0123456789"})
    import app.main as main_mod

    inc_id = http.post("/api/alerts", json={"alert_name": "A", "service": "frontend"}).json()["id"]
    inc = main_mod.cases.get(inc_id)
    inc.status, inc.error = "failed", "Investigation failed: API unavailable"
    main_mod.store.update_incident(inc)
    body = http.get(f"/api/incidents/{inc_id}/stream").text
    assert '"type": "error"' in body and "API unavailable" in body


# -- scenarios and scoring -------------------------------------------------------


def test_every_scenario_is_complete_and_breaks_what_its_alert_says(simulator):
    from app.schemas import CauseType
    from typing_extensions import get_args

    scenarios = simulator.load_scenarios()
    assert len(scenarios) == 12 and len({s["fault_type"] for s in scenarios.values()}) == 4
    for sid, s in scenarios.items():
        assert (simulator.ROOT / s["inject"]).exists(), sid
        assert s["ground_truth"]["cause_type"] in get_args(CauseType)
        alert = simulator.inject(simulator.Inject(scenario_id=sid))["alert"]
        limit = float(s["alert"]["threshold"].lstrip(">= ").split("ms")[0].split("%")[0].split(" ")[0])
        seen = float(alert["annotations"]["observed_value"].rstrip("ms%").split(" ")[0])
        assert seen >= limit, (sid, seen, limit)
        # The alert must not give the answer away.
        assert s["ground_truth"]["cause_type"] not in json.dumps(alert)


def test_scoring_needs_service_and_cause_type():
    from eval.evaluate import score

    truth = {"service": "cartservice", "cause_type": "pod_crash"}
    right, wrong = {"service": "cartservice", "cause_type": "pod_crash"}, {"service": "cartservice", "cause_type": "oom"}
    assert score([right, wrong], truth)["top1"] is True
    assert score([wrong, right], truth)["top1"] is False and score([wrong, right], truth)["top3"] is True
    assert score([], truth)["top3"] is False


def test_failed_runs_count_as_misses():
    from eval.evaluate import summarise

    row = {"scenario": "S01", "run": 1, "top1": True, "top3": True, "time_s": 5, "tokens": 10, "cost_usd": 0.1, "claims": 2, "supported_claims": 1, "actions_refused": 0, "ranked": "", "model": "m", "error": ""}
    bad = {**row, "run": 2, "top1": False, "top3": False, "tokens": 0, "error": "API unavailable"}
    meta = [{"id": "S01", "name": "n", "fault_type": "latency", "target_service": "t"}]
    out = summarise([{**row, "system": "exhibit"}, {**bad, "system": "exhibit"}], meta, "r", "simulated", "m")
    ex = out["summary"]["exhibit"]
    assert ex["top1_accuracy"] == 0.5 and ex["failed_runs"] == 1 and ex["tokens_per_incident"] == 10
    assert "API unavailable" in out["scenarios"][0]["note"]


def test_rejected_command_is_explained():
    act = build_proposed_action("A", GeminiActionOut(description="x", command="kubectl delete pod x"), "default")
    assert act.status == "none" and act.command is None and act.rejected_reason


def test_preflight_picks_the_first_model_that_answers(monkeypatch, capsys):
    import google.genai

    from app import preflight

    fake = ScriptedGemini(NO_QUOTA, says(text("OK")))
    monkeypatch.setattr(google.genai, "Client", lambda **_: fake)
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setenv("GEMINI_MODEL", "main")
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "backup")
    assert preflight.pick_model() == "backup"
    assert "main: no answer" in capsys.readouterr().err


def test_dependencies_are_persisted_and_streamed(lab):
    inc, _ = lab.run("S10", says(call("get_service_graph"), call("get_recent_changes")),
                     says(text("ok")), diagnosis(["CHG-1"]))
    entry = next(t for t in lab.cases.get(inc.id).tool_log if t.tool == "get_service_graph")
    assert entry.edges
    assert entry.stream_event()["edges"][0] == entry.edges[0].model_dump()


def test_trace_edges_require_explicit_cross_service_parent():
    ref = {"refType": "CHILD_OF", "spanID": "a"}
    trace = {
        "traceID": "t",
        "processes": {"p": {"serviceName": "web"}, "q": {"serviceName": "catalog"}},
        "spans": [
            {"spanID": "a", "processID": "p"},
            {"spanID": "b", "processID": "q", "references": [ref, ref]},
            {"spanID": "c", "processID": "p", "references": [ref]},
        ],
    }
    assert _trace_edges(trace) == [{"caller": "web", "callee": "catalog"}]
    trace["spans"][1]["references"] = [dict(ref, traceID="other"), dict(ref, refType="FOLLOWS_FROM")]
    assert _trace_edges(trace) == []


def test_lab_flow(api, simulator, monkeypatch):
    import secrets
    token = secrets.token_hex(20)
    monkeypatch.setenv("EXHIBIT_REVIEWERS", "operator:" + token)
    http = api()
    monkeypatch.setenv("EXHIBIT_ROLES", "operator:lab_operator")
    assert http.post("/api/lab/start/blind").status_code == 401
    http.headers["Authorization"] = "Bearer " + token
    options = http.get("/api/lab").json()["options"]
    assert len(options) == 17
    assert http.post("/api/lab/start/unknown").status_code == 422
    from app import main
    from app.schemas import Cause
    for key in [*options, "blind"]:
        created = http.post("/api/lab/start/" + key)
        assert created.status_code == 200, created.text
        case = created.json()["incident"]
        path = "/api/lab/" + case
        try:
            assert http.post("/api/lab/start/blind").status_code == 409
            assert http.get(path + "/result").status_code == 409
            assert http.get("/api/lab").json()["incident"] == case
            inc = main.cases.get(case)
            assert simulator.cluster.scenario["id"] not in inc.alert_fingerprint
            assert "ground_truth" not in inc.model_dump_json()
            assert simulator.cluster.scenario["name"] not in inc.model_dump_json()
            assert "truth" not in simulator.lab_state()
            assert not any("truth" in row for row in main.store.list_audit(case))
            if key == "V03":
                assert not simulator.cluster.faults
            if key == "V05":
                assert "jaeger" in simulator.cluster.down_sources
            if key == "V04":
                assert "no anomaly" in get_metrics("productcatalogservice", "p95_latency",
                    *window_for(inc.firing_time), "MET-1")["summary"]
            inc.status = "diagnosed"
            inc.causes = [Cause(rank=1, service="frontend", cause_type="latency", confidence=.8, summary="test")]
            main.store.update_incident(inc)
            truth = http.get(path + "/result").json()
            assert truth["service"] == simulator.cluster.scenario["ground_truth"]["service"]
            if key == "V01":
                assert truth["rank"] == 1
        finally:
            assert http.post(path + "/clear").status_code == 200
            assert not simulator.cluster.faults and not simulator.cluster.down_sources
            assert http.get(path + "/result").status_code == 409
