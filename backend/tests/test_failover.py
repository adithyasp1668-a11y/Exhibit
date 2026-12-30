"""Switching between the two AI providers. No test contacts either one."""

import asyncio
from types import SimpleNamespace

import httpx
import pytest
from google.genai import types

import app.gemini_client as gc
from app.gemini_client import GeminiClient, GeminiUnavailable
from intelligence import engine, failover, handoff
from intelligence.tests import test_module as sample

SPENT = {"error": {"type": "insufficient_quota", "code": "credit_balance_exhausted"}}
GEMINI_SPENT = RuntimeError("429 RESOURCE_EXHAUSTED {'quotaId': 'GenerateRequestsPerDayPerProjectPerModel-FreeTier'}")


@pytest.fixture(autouse=True)
def both(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "openai-test")
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-test")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-6-luna")
    monkeypatch.setenv("EXHIBIT_AI_PROVIDER", "openai")
    monkeypatch.setenv("EXHIBIT_AI_MODE", "compact")
    monkeypatch.delenv("GEMINI_FALLBACK_MODELS", raising=False)
    monkeypatch.delenv("EXHIBIT_AI_FAILOVER", raising=False)
    monkeypatch.setattr(engine.quota, "DB", tmp_path / "quota.sqlite3")
    monkeypatch.setattr(failover, "_resting", {})
    monkeypatch.setattr(gc, "_cooling_down", {})


@pytest.fixture
def wire(monkeypatch):
    """Both providers, faked. Set .openai to (status, body) or an exception, and .gemini to None or an exception."""
    w = SimpleNamespace(openai=(200, None), gemini=None, asked=[], sent=[])

    def post(url, **kwargs):
        w.asked.append("openai")
        w.sent.append(kwargs["json"])
        if isinstance(w.openai, Exception):
            raise w.openai
        status, body = w.openai
        return httpx.Response(status, request=httpx.Request("POST", url), json=body or {
            "model": "gpt-6-luna", "choices": [{"finish_reason": "stop", "message": {"content": "from openai"}}],
            "usage": {"prompt_tokens": 1, "total_tokens": 2}})

    def generate_content(model, contents, config=None):
        w.asked.append("gemini")
        w.sent.append(contents)
        if w.gemini:
            raise w.gemini
        return types.GenerateContentResponse(model_version=model, candidates=[
            types.Candidate(content=types.Content(role="model", parts=[types.Part(text="from gemini")]))])

    monkeypatch.setattr(httpx, "post", post)
    monkeypatch.setattr(GeminiClient, "_get_client", lambda self: SimpleNamespace(models=SimpleNamespace(generate_content=generate_content)))
    return w


@pytest.mark.parametrize("failure", [(429, SPENT), (401, {}), (503, {}), httpx.ReadTimeout("slow")])
def test_openai_failure_switches_to_gemini_and_stays_there(wire, failure):
    wire.openai = failure
    client, notes = GeminiClient(), []
    client.on_switch = lambda *args: notes.append(" ".join(args))
    assert client.generate("hi").text == "from gemini"
    assert wire.asked == ["openai", "gemini"] and client.served == ["gemini-3.5-flash-lite"]
    assert len(notes) == 1 and not any(name in notes[0].lower() for name in ("gpt", "openai", "gemini"))
    GeminiClient().generate("hi")  # the next case does not wait for the provider that ran out
    assert wire.asked == ["openai", "gemini", "gemini"]


def test_gemini_quota_switches_to_openai(wire, monkeypatch):
    monkeypatch.setenv("EXHIBIT_AI_PROVIDER", "gemini")
    wire.gemini = GEMINI_SPENT
    client = GeminiClient()
    assert client.generate("hi").text == "from openai" and client.openai
    assert wire.asked == ["gemini", "openai"]


def test_agent_mode_does_not_wait_long_before_switching(wire, monkeypatch):
    monkeypatch.setenv("EXHIBIT_AI_PROVIDER", "gemini")
    monkeypatch.setenv("EXHIBIT_AI_MODE", "agent")
    wire.gemini = RuntimeError("503 UNAVAILABLE")
    assert GeminiClient(sleep=lambda _: None).generate("hi").text == "from openai"
    assert wire.asked == ["gemini", "gemini", "openai"]


def test_selected_provider_returns_after_its_rest(wire):
    wire.openai = (429, SPENT)
    GeminiClient().generate("hi")
    assert GeminiClient().provider == "gemini"
    failover._resting.clear()
    assert GeminiClient().provider == "openai"


def test_both_down_asks_each_once(wire):
    wire.openai, wire.gemini = (429, SPENT), GEMINI_SPENT
    with pytest.raises(GeminiUnavailable):
        GeminiClient().generate("hi")
    assert wire.asked == ["openai", "gemini"]


def test_no_switch_when_off_chosen_or_answered(wire, monkeypatch):
    wire.openai = (200, {"choices": [{"finish_reason": "length", "message": {"content": "cut"}}]})
    with pytest.raises(GeminiUnavailable):
        GeminiClient().generate("hi")
    wire.openai = (429, SPENT)
    with pytest.raises(GeminiUnavailable):
        GeminiClient(provider="openai").generate("hi")
    failover._resting.clear()
    monkeypatch.setenv("EXHIBIT_AI_FAILOVER", "off")
    with pytest.raises(GeminiUnavailable):
        GeminiClient().generate("hi")
    assert set(wire.asked) == {"openai"}


def test_missing_key_uses_the_other_provider(wire, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "")
    assert GeminiClient().generate("hi").text == "from gemini"


def test_tool_results_survive_a_switch(wire, monkeypatch):
    monkeypatch.setenv("EXHIBIT_AI_PROVIDER", "gemini")
    wire.gemini = GEMINI_SPENT
    history = [
        types.Content(role="user", parts=[types.Part(text="Alert")]),
        types.Content(role="model", parts=[types.Part(function_call=types.FunctionCall(name="get_logs", args={"service": "cart"}))]),
        types.Content(role="user", parts=[types.Part(function_response=types.FunctionResponse(name="get_logs", response={"summary": "LOG-1"}))]),
    ]
    GeminiClient().generate(history)
    messages = wire.sent[-1]["messages"]
    assert [m["role"] for m in messages] == ["user", "user"]
    assert all(word in messages[1]["content"] for word in ("get_logs", "cart", "LOG-1"))
    assert history[1].parts[0].function_call  # the caller's history is untouched


def test_plain_rate_limit_is_a_short_rest():
    def error(body, **headers):
        response = httpx.Response(429, request=httpx.Request("POST", "https://x"), json=body, headers=headers)
        return httpx.HTTPStatusError("limited", request=response.request, response=response)

    assert failover.cooldown(error({"error": {"code": "rate_limit_exceeded"}})) == failover.RATE_LIMIT_S
    assert failover.cooldown(error({}, **{"Retry-After": "120"})) == 120
    assert failover.cooldown(error(SPENT)) == failover.EXHAUSTED_S


def order_case(monkeypatch, first, second):
    """An order investigation through the public handoff. Each argument answers or raises."""
    row, asked = sample.row(), []
    job = sample.job.model_copy(update=dict(model_id="gpt-6-luna", max_calls=1, evidence_ids=[row.evidence_id]))

    def provider(name, step):
        async def ask(model, payload, usage):
            asked.append(model)
            if isinstance(step, Exception):
                raise step
            return sample.proposal(row)
        monkeypatch.setattr(engine, name, ask)

    async def progress(event):
        pass

    provider("openai", first)
    provider("gemini", second)
    return asyncio.run(handoff.investigate(job, [row], progress)), asked


def spent_error():
    response = httpx.Response(429, request=httpx.Request("POST", "https://api.openai.com/x"), json=SPENT)
    return httpx.HTTPStatusError("429", request=response.request, response=response)


def test_order_investigation_switches_and_names_who_answered(monkeypatch):
    finding, asked = order_case(monkeypatch, spent_error(), None)
    assert asked == ["gpt-6-luna", "gemini-3.5-flash-lite"]
    assert finding.outcome == "provisional" and finding.model_id == "gemini-3.5-flash-lite"
    assert finding.usage.calls == 2 and finding.usage.retries == 1
    assert engine.quota.status()["cooldown_seconds"] == 0
    _, asked = order_case(monkeypatch, spent_error(), None)
    assert asked == ["gemini-3.5-flash-lite"]


def test_order_investigation_reports_failure_of_both(monkeypatch):
    finding, asked = order_case(monkeypatch, spent_error(), httpx.ConnectError("down"))
    assert len(asked) == 2 and finding.outcome == "unavailable" and finding.usage.calls == 2


def test_order_investigation_respects_off(monkeypatch):
    monkeypatch.setenv("EXHIBIT_AI_FAILOVER", "off")
    finding, asked = order_case(monkeypatch, spent_error(), None)
    assert asked == ["gpt-6-luna"] and finding.model_status == "quota_exhausted"
