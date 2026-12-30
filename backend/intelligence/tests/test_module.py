"""Synthetic fixtures exclusively for tests. No network, credentials or lab."""

import asyncio
import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from google.genai import types
from google.genai.models import AsyncModels

from intelligence import engine as e
from intelligence.dna import propagation, validate
from intelligence.models import Evidence, InvestigationInput, Proposal, stamp
from intelligence.sources import Lab


def uid():
    return str(uuid4())


now = datetime.now(timezone.utc)
job = InvestigationInput(
    incident_id=uid(),
    job_id=uid(),
    environment_id="exibit-lab",
    window_start=stamp(now - timedelta(minutes=5)),
    window_end=stamp(now),
    alert_ids=[uid()],
    evidence_version=1,
    evidence_ids=[],
    model_id="gemini-2.5-flash",
    max_calls=3,
    deadline_at=stamp(now + timedelta(minutes=10)),
)
s = "shippingservice"


def row(**kw):
    fields = dict(
        evidence_id=uid(),
        incident_id=job.incident_id,
        evidence_version=1,
        source="loki",
        service=s,
        namespace="boutique",
        query="rejection_log",
        window_start=job.window_start,
        window_end=job.window_end,
        observed_at=job.window_start,
        received_at=stamp(),
        status="ok",
        value=1,
        unit="bool",
        excerpt="SECRET",
        source_ref="test",
        trace_id="a" * 32,
        span_id=None,
    )
    return Evidence(**(fields | kw))


async def progress(event):
    assert set(event) == {"step", "status", "observed_at", "evidence_ids"}


def proposal(r):
    return Proposal(
        candidates=[
            dict(service=s, fault_type=f, citations=[r.evidence_id])
            for f in ["unavailable", "operation_rejected"]
        ],
        unknown=False,
        checks=[],
    )


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "test-only")
    monkeypatch.setenv("GEMINI_MODEL", job.model_id)
    monkeypatch.setenv("GOOGLE_GENAI_USE_VERTEXAI", "FALSE")


def test_adk_offline(monkeypatch):
    r = row()

    async def fake(self, **kw):
        assert "SECRET" not in str(kw["contents"])
        return types.GenerateContentResponse(
            candidates=[
                types.Candidate(
                    content=types.Content(
                        role="model",
                        parts=[types.Part(text=proposal(r).model_dump_json())],
                    ),
                    finish_reason="STOP",
                )
            ],
            usage_metadata=types.GenerateContentResponseUsageMetadata(
                prompt_token_count=20, candidates_token_count=5
            ),
        )

    monkeypatch.setattr(AsyncModels, "generate_content", fake)
    f = asyncio.run(e.investigate(job, [r], progress))
    assert (
        f.lead_id == "H2"
        and f.critical_ids == [r.evidence_id]
        and f.usage.input_tokens == 20
    ), f
    assert f.sensitivity[0].outcome == "inconclusive"


@pytest.mark.parametrize(
    "kw",
    [
        dict(value=3),
        dict(unit="ms"),
        dict(source="jaeger"),
        dict(evidence_version=2),
        dict(incident_id=uid()),
        dict(observed_at=job.window_end),
    ],
)
def test_bad(kw):
    with pytest.raises(ValueError):
        validate(job, [row(**kw)])


def test_invalid_citation(monkeypatch):
    async def fake(*a):
        return proposal(row())

    monkeypatch.setattr(e, "gemini", fake)
    assert (
        asyncio.run(e.investigate(job, [row()], progress)).model_status
        == "invalid_output"
    )


def test_failures(monkeypatch):
    async def down(*a):
        raise RuntimeError()

    monkeypatch.setattr(e, "gemini", down)
    assert (
        asyncio.run(e.investigate(job, [row()], progress)).model_status == "unavailable"
    )
    monkeypatch.delenv("GOOGLE_API_KEY")
    assert (
        asyncio.run(e.investigate(job, [row()], progress)).model_status
        == "unconfigured"
    )


def test_ambiguous_and_adaptive(monkeypatch):
    r = row(query="log_error")

    async def fake(*a):
        return proposal(r)

    monkeypatch.setattr(e, "gemini", fake)
    assert asyncio.run(e.investigate(job, [r], progress)).lead_id is None

    async def fetch(service, q):
        assert q == "rejected_before_dispatch"
        return [row(source="journal", query=q)]

    assert asyncio.run(e.investigate(job, [r], progress, fetch=fetch)).lead_id == "H2"


def test_cover(monkeypatch):
    r = row()

    async def fake(*a):
        return proposal(r)

    monkeypatch.setattr(e, "gemini", fake)
    f = asyncio.run(e.investigate(job, [r, row()], progress))
    assert len(f.critical_ids) == 1 and f.sensitivity[0].outcome == "stable"
    assert f.sensitivity[-1].outcome == "inconclusive"


def test_graph():
    a = dict(
        trace_id="a" * 32,
        span_id="1" * 16,
        parent_span_id=None,
        service="checkoutservice",
        status="error",
        evidence_id=uid(),
    )
    b = a | dict(
        span_id="2" * 16, parent_span_id=a["span_id"], service=s, evidence_id=uid()
    )
    assert propagation([a, b], s)[0]["services"] == [s, "checkoutservice"]


def test_lab(monkeypatch):
    async def save(d):
        return Evidence(evidence_id=uid(), **d)

    lab = Lab(job, save, progress, [s], ["a" * 32])

    async def request(self, path, **kw):
        import httpx

        data = {
            "data": {
                "result": [
                    {
                        "values": [
                            [
                                str(int(now.timestamp() - 1) * 10**9),
                                json.dumps(
                                    dict(
                                        operation="ShipOrder",
                                        outcome="rejected_before_dispatch",
                                        trace_id="a" * 32,
                                        message="SECRET",
                                    )
                                ),
                            ]
                        ]
                    }
                ]
            }
        }
        return httpx.Response(200, json=data, request=httpx.Request("GET", path))

    monkeypatch.setattr("httpx.AsyncClient.get", request)
    monkeypatch.setenv("LOKI_URL", "http://localhost")
    assert "SECRET" not in str(asyncio.run(lab.read(s, "rejection_log")))
    with pytest.raises(ValueError):
        asyncio.run(lab.read(s, "execute"))


def test_replay(tmp_path, monkeypatch):
    import hashlib

    from evaluation.predict import predict
    from evaluation.score import score

    r = row()

    async def fake(*args):
        return proposal(r)

    monkeypatch.setattr(e, "gemini", fake)
    k = uid()
    bundle = tmp_path / "bundle"
    out = tmp_path / "prediction"
    bundle.write_text(
        json.dumps(
            dict(
                run_id=k,
                rows=[r.model_dump()],
                alerts=[s],
                job=job.model_dump() | dict(evidence_ids=[r.evidence_id]),
            )
        )
    )
    asyncio.run(predict(bundle, out))
    truth = {
        k: dict(
            group="fault",
            expected=[s, "operation_rejected"],
            digest=hashlib.sha256(out.read_bytes()).hexdigest(),
        )
    }
    result = score(truth, [out])
    assert result["fault/exibit"]["top1"] == 1 and result["fault/baseline"]["top1"] == 0
    out.write_text(out.read_text() + " ")
    with pytest.raises(ValueError):
        score(truth, [out])


@pytest.mark.parametrize("query", ["p95", "ready", "server_rejected"])
def test_sources(monkeypatch, query):
    import httpx

    async def save(d):
        return Evidence(evidence_id=uid(), **d)

    trace = "a" * 32
    lab = Lab(job, save, progress, [s], [trace])

    async def request(self, path, **kw):
        if query == "p95":
            payload = dict(
                data=dict(result=[dict(value=[now.timestamp() - 1, "214.1"])])
            )
        elif query == "ready":
            payload = dict(
                items=[
                    dict(
                        service=s,
                        kind="readiness",
                        value=1,
                        observed_at=job.window_start,
                    )
                ]
            )
        else:
            span = dict(
                traceID=trace,
                processID="p",
                startTime=int((now.timestamp() - 1) * 1e6),
                operationName="ShipOrder",
                duration=2000,
                spanID="b" * 16,
                references=[],
                tags=[
                    dict(key=k, value=v)
                    for k, v in {
                        "error": True,
                        "span.kind": "server",
                        "exibit.outcome": "rejected_before_dispatch",
                    }.items()
                ],
            )
            payload = dict(
                data=[dict(processes={"p": dict(serviceName=s)}, spans=[span])]
            )
        return httpx.Response(200, json=payload, request=httpx.Request("GET", path))

    for key in ["PROMETHEUS_URL", "LAB_ADAPTER_URL", "JAEGER_URL"]:
        monkeypatch.setenv(key, "http://localhost")
    monkeypatch.setenv("LAB_READ_TOKEN", "test")
    monkeypatch.setattr("httpx.AsyncClient.get", request)
    rows = asyncio.run(lab.read(s, query))
    assert rows[0].status == "ok" and rows[0].value == (214.1 if query == "p95" else 1)


def test_retry_cap(monkeypatch):
    class Limited(Exception):
        code = 429

    async def limited(*a):
        raise Limited()

    monkeypatch.setattr(e, "gemini", limited)
    result = asyncio.run(e.investigate(job, [row()], progress))
    assert result.usage.calls == 2 and result.model_status == "quota_exhausted"


def test_no_key_control(monkeypatch):
    async def healthy(*a):
        return Proposal(candidates=[], unknown=True, checks=[])

    monkeypatch.setattr(e, "gemini", healthy)
    f = asyncio.run(e.investigate(job, [], progress))
    assert f.lead_id is None and f.model_status == "ok"


def test_openai_proposal(monkeypatch):
    import httpx
    from intelligence import engine

    monkeypatch.setenv("OPENAI_API_KEY", "test")
    async def fake(self, url, **kwargs):
        assert kwargs["headers"]["Authorization"] == "Bearer test"
        assert kwargs["json"]["store"] is False
        assert kwargs["json"]["reasoning_effort"] == "none"
        return httpx.Response(200, request=httpx.Request("POST", url), json={
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            "choices": [{"finish_reason": "stop", "message": {
                "content": '{"unknown":true,"checks":[],"candidates":[]}'
            }}],
        })

    monkeypatch.setattr(httpx.AsyncClient, "post", fake)
    usage = {}
    result = asyncio.run(engine.openai("gpt-6-luna", "{}", usage))
    assert result.unknown and not result.candidates
    assert usage == {"input_tokens": 10, "output_tokens": 5}
