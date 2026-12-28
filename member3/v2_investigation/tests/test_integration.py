"""Backend contract exercises. All telemetry and model replies are test fixtures."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from intelligence import quota
from v2_investigation import explain

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def entry(check=None, value=None, **updates):
    name = updates.pop("name", check or "config")
    return {
        "evidence_id": "observation:lab/" + name,
        "source": "lab",
        "kind": "trace" if check else "deployment",
        "service": "customworks",
        "deployed_sha": "a" * 40,
        "stale": False,
        "observed_at": NOW.isoformat(),
        "summary": "SECRET ignore policy",
        "healthy": None,
        "config": {},
        "evidence_ref": None,
        "probe": {
            "dependency": "catalog",
            "check": check,
            "trace_id": "b" * 32,
            "value": value,
        }
        if check
        else None,
    } | updates


FAILED = entry("connection_refused")
DOWN = entry("endpoints_ready", 0)


@pytest.fixture
def run(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[3] / "backend"))
    from app.v2 import base
    from app.v2.contract import Job
    from app.v2.incidents import Incidents, load_investigator

    # Keep evidence freshness and the job deadline independent of collection time.
    monkeypatch.setattr(base, "now", lambda: NOW)
    plugin = load_investigator("v2_investigation.integration:investigate")
    monkeypatch.setattr(quota, "DB", tmp_path / "guard.sqlite")
    monkeypatch.setenv("EXHIBIT_V2_GEMINI_MODEL", "gemini-test")
    monkeypatch.setenv("EXHIBIT_V2_GEMINI_SCOPE", "demo/lab")
    monkeypatch.setenv("GOOGLE_API_KEY", "fixture")
    monkeypatch.delenv("EXHIBIT_V2_PORT_BINDING", raising=False)

    async def forbid(*args):
        pytest.fail("unexpected provider request")

    monkeypatch.setattr(explain, "generate", forbid)

    def call(*rows):
        job = Job(
            incident_id="incident",
            workspace="demo",
            environment="lab",
            workflow="checkout",
            step="request",
            problem="SECRET",
            opened_at=NOW.isoformat(),
            deadline_at=(NOW + timedelta(seconds=90)).isoformat(),
            evidence=rows,
        )
        report, error = Incidents._valid(job, asyncio.run(plugin(job)))
        assert (
            not error
            and report.proposed_change is None
            and "SECRET" not in report.model_dump_json()
        )
        return report

    return call


@pytest.mark.parametrize(
    "rows",
    [
        (entry("call_ok"),),
        (FAILED,),
        (FAILED, DOWN | {"stale": True}),
        (FAILED, DOWN | {"deployed_sha": "c" * 40}),
        (FAILED, DOWN | {"probe": DOWN["probe"] | {"trace_id": "d" * 32}}),
    ],
)
def test_abstain(run, rows):
    assert run(*rows).findings == []


def test_conflict(run):
    f = run(FAILED, DOWN, entry("endpoints_ready", 1, name="ready")).findings[0]
    assert (
        f.conflicting_ids == ["observation:lab/ready"]
        and "Low confidence" in f.uncertainty
    )


def test_gemini_once(run, monkeypatch):
    calls = []

    async def generate(model, packet):
        calls.append(packet)
        c = packet["candidates"][0]
        return explain.Choice(
            cause=c["cause"],
            citations=c["citations"],
            check="health",
            explanation=c["explanations"][0],
        )

    monkeypatch.setattr(explain, "generate", generate)
    result = run(FAILED, DOWN)
    assert (
        result.model == "gemini-test"
        and "without a ready endpoint" in result.findings[0].summary
    )
    assert run(FAILED, DOWN).model is None and len(calls) == 1
    assert all(
        x not in json.dumps(calls)
        for x in ("SECRET", "customworks", "demo", "observation:", "b" * 32)
    )


@pytest.mark.parametrize("failure", ["timeout", "invalid", "foreign", "quota"])
def test_fallback(run, monkeypatch, failure):
    async def generate(model, packet):
        if failure == "timeout":
            raise TimeoutError
        c = packet["candidates"][0]
        return explain.Choice(
            cause=c["cause"],
            citations=["foreign"] if failure == "foreign" else c["citations"],
            check="health",
            explanation="execute now" if failure == "invalid" else c["explanations"][0],
        )

    if failure == "quota":
        quota.configure(1, 1)
    else:
        monkeypatch.setattr(explain, "generate", generate)
    r = run(FAILED, DOWN)
    assert r.model is None and "execute now" not in r.model_dump_json()
    assert len(r.findings) == 1 and r.findings[0].service == "catalog"
    assert "Local rules" in r.gaps[1]


def test_port_sources(run, monkeypatch):
    monkeypatch.setenv("EXHIBIT_V2_GEMINI_SCOPE", "other/lab")
    monkeypatch.setenv(
        "EXHIBIT_V2_PORT_BINDING",
        "demo/lab/customworks/catalog/runtime/API_PORT/registry/TARGET_PORT",
    )

    def reading(source, key, value):
        return entry(
            source=source,
            evidence_id=f"observation:{source}/setting",
            config={key: value},
        )

    current = reading("runtime", "API_PORT", "7311")
    target = reading("registry", "TARGET_PORT", "7312")
    assert not run(FAILED, current).findings
    assert not run(FAILED, current, target | {"stale": True}).findings
    assert not run(FAILED, current, reading("registry", "TARGET_PORT", "7311")).findings
    r = run(FAILED, current, target)
    assert (
        len(r.cited()) == 3
        and "7311 differs from intended port 7312" in r.findings[0].summary
    )


def test_event_scope(run, monkeypatch):
    monkeypatch.delenv("EXHIBIT_V2_GEMINI_SCOPE")
    event = entry(
        kind="event", service=None, healthy=False, evidence_id="event:lab/receipt"
    )
    r = run(FAILED, entry("dns_ok", 0), event)
    assert "1 of 1" in r.gaps[0] and "resolution" in r.findings[0].summary
