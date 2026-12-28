import asyncio
import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from intelligence.models import stamp
from intelligence.telemetry12 import KEYS, collect, config, lineage

END = datetime(2026, 1, 1, tzinfo=UTC)
T = END.timestamp() - 5
TRACE = "a" * 32


def fixture():
    spans = []
    services = [
        "checkoutservice",
        "checkoutservice",
        "paymentservice",
        "shippingservice",
    ]
    for i, op in enumerate(["PlaceOrder", "Charge", "Charge", "GetQuote"]):
        spans.append(
            dict(
                traceID=TRACE,
                spanID=str(i + 1) * 16,
                startTime=int(T * 1e6),
                duration=2000,
                processID=str(i),
                operationName=op,
                tags=[dict(key="span.kind", value="client" if i == 1 else "server")],
                references=[]
                if not i
                else [
                    dict(
                        refType="CHILD_OF",
                        traceID=TRACE,
                        spanID="2" * 16 if i == 2 else "1" * 16,
                    )
                ],
            )
        )
    return dict(
        data=[
            dict(
                spans=spans,
                processes={str(i): dict(serviceName=s) for i, s in enumerate(services)},
            )
        ]
    )


def setup_env(monkeypatch):
    for i, k in enumerate(KEYS.values()):
        monkeypatch.setenv(k, "http://127.0.0.1:" + str(9000 + i))
    monkeypatch.setenv("LAB_READ_TOKEN", "private-test-only")


def test_config12(monkeypatch):
    monkeypatch.setenv("LAB_ADAPTER_URL", "http://127.0.0.1:8765@external")
    assert config()["LAB_ADAPTER_URL"] == "invalid"


def test_missing12(monkeypatch):
    for k in KEYS.values():
        monkeypatch.delenv(k, raising=False)
    data = asyncio.run(
        collect(TRACE, END, httpx.MockTransport(lambda r: pytest.fail("network")))
    )
    assert len(data["checks"]) == 22 and all(
        x["status"] == "unconfigured" for x in data["checks"].values()
    )


def test_coverage12(monkeypatch):
    setup_env(monkeypatch)

    def reply(r):
        assert r.method == "GET"
        p = r.url.params
        if r.url.path == "/observations":
            assert r.headers["Authorization"] == "Bearer private-test-only"
            return httpx.Response(
                200,
                json=dict(
                    items=[
                        dict(
                            service=p["service"],
                            kind=p["kind"],
                            observed_at=stamp(
                                END
                                - timedelta(
                                    seconds=90 if p["kind"] == "restarts" else 2
                                )
                            ),
                            value=1,
                        )
                    ]
                ),
            )
        assert "Authorization" not in r.headers
        if r.url.path.startswith("/api/traces"):
            return httpx.Response(200, json=fixture())
        if r.url.path.startswith("/loki"):
            s = p["query"].split('service="')[1].split('"')[0]
            line = json.dumps(
                dict(
                    trace_id=TRACE,
                    transaction_id="sensitive",
                    operation="Order",
                    severity="INFO",
                    outcome="ok",
                )
            )
            items = [dict(stream=dict(service=s), values=[[str(int(T * 1e9)), line]])]
        else:
            items = [dict(value=[T, "1"])]
        return httpx.Response(200, json=dict(status="success", data=dict(result=items)))

    result = asyncio.run(collect(TRACE, END, httpx.MockTransport(reply)))
    assert sum(v["status"] == "observed" for v in result["checks"].values()) == 19
    assert sum(v["status"] == "stale" for v in result["checks"].values()) == 3
    assert "sensitive" not in json.dumps(
        result
    ) and "private-test-only" not in json.dumps(result)


def test_trace12():
    data = fixture()
    assert lineage(data, TRACE, T - 1, T + 1)["links"][0]["path"] == [
        "1" * 16,
        "2" * 16,
        "3" * 16,
    ]
    data["data"][0]["spans"].pop()
    assert lineage(data, TRACE, T - 1, T + 1)["status"] == "partial"
    with pytest.raises(ValueError):
        lineage(data, "b" * 32, T - 1, T + 1)


def test_redirect12(monkeypatch):
    setup_env(monkeypatch)

    def reply(r):
        assert r.url.host == "127.0.0.1"
        return httpx.Response(302, headers={"location": "https://example.org"})

    checks = asyncio.run(collect(TRACE, END, httpx.MockTransport(reply)))["checks"]
    assert all(v.get("code") == 302 for v in checks.values())
