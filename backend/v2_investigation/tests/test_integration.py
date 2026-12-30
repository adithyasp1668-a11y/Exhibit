"""Backend contract exercises. All telemetry and model replies are test fixtures."""

import asyncio
import json
from datetime import UTC, datetime, timedelta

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

    def call(*rows, **options):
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
        report, error = Incidents._valid(job, asyncio.run(plugin(job, **options)))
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

    async def generate(model, packet, usage):
        usage.requests += 1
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
    async def generate(model, packet, usage):
        usage.requests += 1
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


@pytest.mark.parametrize(
    "code,status",
    [
        (400, "request_rejected"),
        (401, "authentication_failed"),
        (403, "access_denied"),
        (404, "model_or_endpoint_not_found"),
        (429, "rate_or_quota_limit"),
        (503, "provider_unavailable"),
    ],
)
def test_sanitized_provider_failure(run, monkeypatch, code, status):
    async def fail(*args):
        error = RuntimeError("SECRET")
        error.code = code
        raise error

    monkeypatch.setattr(explain, "generate", fail)
    report = run(FAILED, DOWN)
    assert report.findings[0].confidence == "medium"
    assert status in report.gaps[1] and report.model is None
    assert "deduplicated" in run(FAILED, DOWN).gaps[1]


@pytest.mark.parametrize(
    "name,value,status",
    [
        ("EXHIBIT_V2_GEMINI_SCOPE", "other/test", "scope_not_authorized"),
        ("EXHIBIT_V2_GEMINI_MODEL", "models/gemini-test", "invalid_model_id"),
        ("GOOGLE_API_KEY", "", "missing_api_key"),
    ],
)
def test_config_refusals(run, monkeypatch, name, value, status):
    monkeypatch.setenv(name, value)
    assert status in run(FAILED, DOWN).gaps[1]


def test_monitoring_binding(monkeypatch, tmp_path):
    from app.v2 import base
    from app.v2.contract import Job
    from app.v2.incidents import Incidents, load_investigator

    monkeypatch.setattr(base, "now", lambda: NOW)
    monkeypatch.delenv("EXHIBIT_V2_GEMINI_MODEL", raising=False)
    monkeypatch.setenv(
        "EXHIBIT_V2_PORT_BINDING",
        "customworks/staging/customworks-api/catalogue-listener/probe/LISTENER_PORT/target/EXPECTED_PORT",
    )
    plugin = load_investigator("v2_investigation.integration:investigate")

    def observed(source, name, **kw):
        return entry(
            service="customworks-api",
            source=source,
            evidence_id=f"observation:{source}/{name}",
            **kw,
        )

    call = observed(
        "probe",
        "request",
        kind="request",
        healthy=False,
        probe=FAILED["probe"] | {"dependency": "catalogue-listener"},
    )
    running = observed(
        "probe", "listener", config={"PORT": "4001", "LISTENER_PORT": "4001"}
    )
    intended = observed("target", "target", config={"EXPECTED_PORT": "4000"})

    def check(*records):
        job = Job(
            incident_id="monitor",
            workspace="customworks",
            environment="staging",
            service="customworks-api",
            workflow=None,
            step=None,
            problem="monitor",
            opened_at=NOW.isoformat(),
            deadline_at=(NOW + timedelta(seconds=90)).isoformat(),
            evidence=[FAILED, DOWN, call, *records],
        )
        report, error = Incidents._valid(job, asyncio.run(plugin(job)))
        assert (
            not error
            and not report.proposed_change
            and "Business impact unknown." in report.gaps
        )
        return report

    assert not check(running).findings
    assert not check(running, intended | {"stale": True}).findings
    assert not check(
        running | {"config": {"PORT": "4000", "LISTENER_PORT": "4001"}}, intended
    ).findings
    report = check(running, intended)
    assert report.cited() == {r["evidence_id"] for r in [call, running, intended]}
    assert "4001 differs from intended port 4000" in report.findings[0].summary
    assert "repeat the failed request" in report.findings[0].uncertainty
    assert report.findings[0].confidence == "medium"


@pytest.mark.parametrize(
    "case",
    [
        "first",
        "hit",
        "workspace",
        "environment",
        "drift",
        "cause",
        "stale",
        "conflict",
        "failed",
        "unverified",
        "expired",
        "multiple",
        "denied",
        "offline",
        "action",
        "revision",
        "self",
        "missing_port",
    ],
)
def test_memory(run, monkeypatch, case):
    from dataclasses import replace

    from v2_investigation.memory import Resolution

    monkeypatch.setenv(
        "EXHIBIT_V2_PORT_BINDING",
        "demo/lab/customworks/catalog/lab/LISTENER_PORT/target/EXPECTED_PORT",
    )
    current = entry(config={"LISTENER_PORT": "4001", "PORT": "4001"})
    intended = entry(name="target", source="target", config={"EXPECTED_PORT": "4000"})
    calls = []

    async def timeout(*args):
        calls.append(1)
        raise TimeoutError

    monkeypatch.setattr(explain, "generate", timeout)
    reviews = []

    def lookup(sig):
        if case == "first":
            return []
        if case == "offline":
            raise RuntimeError("SECRET")
        changes = {
            "workspace": {"workspace": "another"},
            "environment": {"environment": "another"},
            "revision": {"revision": "b" * 40},
            "drift": {"intended": 5000},
        }
        rec = Resolution(
            replace(sig, **changes.get(case, {})),
            "incident" if case == "self" else "prior-1",
            NOW - timedelta(days=31 if case == "expired" else 1),
            case != "unverified",
            case != "failed",
            ("PORT", 4001, 5000 if case == "action" else 4000),
        )
        return [rec, rec] if case == "multiple" else [rec]

    rows = [FAILED, current, intended]
    if case == "stale":
        rows[1] = current | {"stale": True}
    if case == "missing_port":
        rows[1] = current | {"config": {"LISTENER_PORT": "4001"}}
    if case == "conflict":
        rows.append(entry("call_ok"))
    if case == "cause":
        rows.append(DOWN)
    report = run(
        *rows,
        memory_lookup=lookup,
        policy_allows=lambda *_: case != "denied",
        audit=reviews.append,
    )
    assert ("prior-1" in report.model_dump_json()) == (case == "hit")
    if case == "hit":
        assert calls == [] and not quota.DB.exists()
        assert reviews[0].prevention["must_equal"] == 4000
        assert "new approval" in str(report.gaps)
    elif case in ("stale", "conflict", "cause"):
        assert not reviews and not calls
    else:
        assert calls == [1] and "timeout" in str(report.gaps) and report.findings


def test_two_captures(run, monkeypatch):
    from v2_investigation.memory import Resolution

    monkeypatch.setenv(
        "EXHIBIT_V2_PORT_BINDING",
        "demo/lab/customworks/catalog/lab/LISTENER_PORT/target/EXPECTED_PORT",
    )
    monkeypatch.delenv("EXHIBIT_V2_GEMINI_MODEL")
    current = entry(config={"LISTENER_PORT": "4001", "PORT": "4001"})
    intended = entry(name="target", source="target", config={"EXPECTED_PORT": "4000"})
    reviews = []
    run(FAILED, current, intended, audit=reviews.append)
    sig = reviews[0].signature
    prior = Resolution(
        sig, "prior", NOW - timedelta(minutes=1), True, True, ("PORT", 4001, 4000)
    )
    monkeypatch.setenv("EXHIBIT_V2_GEMINI_MODEL", "gemini-test")
    for target in ("4000", "4002"):
        if target == "4002":
            monkeypatch.delenv("EXHIBIT_V2_GEMINI_MODEL")
        run(
            FAILED
            | {
                "probe": FAILED["probe"] | {"trace_id": "d" * 32},
                "evidence_id": "observation:lab/new",
                "summary": "changed",
            },
            current,
            intended | {"config": {"EXPECTED_PORT": target}},
            audit=reviews.append,
            memory_lookup=lambda key: [prior] if key == sig else [],
            policy_allows=lambda *_: True,
        )
    assert [r.reason for r in reviews] == ["disconnected", "verified_match", "miss"]


def test_timeout_labels():
    import httpx

    assert explain.category(httpx.ReadTimeout("SECRET")) == "read_timeout"
    assert explain.category(httpx.ConnectTimeout("SECRET")) == "connect_timeout"
