"""Actual V2 backend and SQLite. Synthetic observations and a simulated executor."""

import json
from datetime import timedelta
from pathlib import Path

import httpx
import pytest

from intelligence import quota
from v2_investigation import explain


def exercise(monkeypatch, tmp_path, live=False, failure=None):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tests"))
    from v2_lab import Lab

    monkeypatch.delenv("EXHIBIT_V2_MEMORY", raising=False)
    lab = Lab(monkeypatch, tmp_path)
    lab.policy(config_keys=["PORT"])
    monkeypatch.setenv("EXHIBIT_V2_MEMORY", "v2_investigation.memory")
    monkeypatch.setenv(
        "EXHIBIT_V2_INVESTIGATOR", "v2_investigation.integration:investigate"
    )
    monkeypatch.setenv(
        "EXHIBIT_V2_PORT_BINDING",
        "acme/staging/catalog/listener/monitor/LISTENER_PORT/billing/EXPECTED_PORT",
    )
    if not live:
        monkeypatch.setenv("EXHIBIT_V2_GEMINI_SCOPE", "acme/staging")
    sent = []
    if not live:
        monkeypatch.setattr(quota, "DB", tmp_path / "usage.sqlite")
        monkeypatch.setenv("GOOGLE_API_KEY", "fixture")
        monkeypatch.setenv("EXHIBIT_V2_GEMINI_MODEL", "gemini-test")

        async def transport(self, request):
            sent.append(request.url.path)
            if failure == "read_timeout":
                raise httpx.ReadTimeout("private")
            if failure == "connect_timeout":
                raise httpx.ConnectTimeout("private")
            if failure in (429, 404, 403):
                return httpx.Response(
                    failure,
                    json={
                        "error": {
                            "code": failure,
                            "message": "private",
                            "status": "ERROR",
                        }
                    },
                )
            if failure == "invalid_output":
                return httpx.Response(
                    200,
                    json={
                        "candidates": [
                            {
                                "finishReason": "STOP",
                                "content": {"role": "model", "parts": [{"text": "{}"}]},
                            }
                        ]
                    },
                )
            packet = json.loads(
                json.loads(request.content)["contents"][0]["parts"][0]["text"]
            )
            item = packet["candidates"][0]
            choice = {
                "cause": item["cause"],
                "citations": item["citations"],
                "check": "listener",
                "explanation": item["explanations"][0],
            }
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "finishReason": "STOP",
                            "content": {
                                "role": "model",
                                "parts": [{"text": json.dumps(choice)}],
                            },
                        }
                    ],
                    "usageMetadata": {
                        "promptTokenCount": 123,
                        "candidatesTokenCount": 40,
                    },
                },
            )

        monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", transport)
    lab.start()

    def investigate():
        config = lab.reading(
            kind="deployment",
            healthy=None,
            config={"PORT": "4001", "LISTENER_PORT": "4001"},
            summary="Running listener",
        )
        lab.reading(
            source="billing",
            kind="deployment",
            healthy=None,
            config={"EXPECTED_PORT": "4000"},
            summary="Intended listener",
        )
        for i in range(2):
            lab.ahead += timedelta(seconds=2)
            lab.reading(
                config={},
                probe={
                    "dependency": "listener",
                    "trace_id": f"{next(lab.numbers):032x}",
                    "check": "connection_refused",
                },
                summary="Connection refused",
            )
        lab.ahead += timedelta(seconds=20)
        lab.api.app.state.v2_incidents.investigate()
        (row,) = lab.get("/incidents?status=open").json()["items"]
        lab.evidence = config
        return lab.get("/incidents/" + row["incident_id"]).json()

    first = investigate()
    analysis = first["analysis"]
    print(
        "first",
        analysis["decision_source"],
        analysis["model_requests"],
        analysis.get("fallback_reason"),
    )
    if failure:
        expected = {
            429: "rate_or_quota_limit",
            404: "model_or_endpoint_not_found",
            403: "access_denied",
        }.get(failure, failure)
        assert (
            analysis["decision_source"] == "rules"
            and analysis["fallback_reason"] == expected
        )
        assert len(sent) == analysis["model_requests"] == 1
        assert first["report"]["findings"] and "private" not in json.dumps(first)
        return
    assert analysis["decision_source"] == "model" and analysis["model_requests"] == 1
    assert len(first["report"]["findings"][0]["supporting_ids"]) == 3
    if not live:
        assert first["report"]["usage"]["input_tokens"] == 123 and len(sent) == 1
    incident = first["incident_id"]
    assert lab.review(incident, decision="accept", cause=None).status_code == 200
    change = {
        "type": "set_config",
        "key": "PORT",
        "from_value": "4001",
        "to_value": "4000",
    }
    plan = lab.propose(incident, change=change).json()
    assert lab.decide(plan).json()["state"] == "approved"
    lab.execute(plan)
    lab.ahead += timedelta(seconds=70)
    for _ in range(2):
        lab.ahead += timedelta(seconds=5)
        lab.reading(healthy=True, config={"PORT": "4000"}, summary="Healthy")
    lab.api.app.state.v2_plans.follow_up()
    assert lab.plan(plan)["state"] == "verified"
    assert (
        lab.post(
            f"/incidents/{incident}/close", {"reason": "Healthy readings"}
        ).status_code
        == 200
    )
    lab.ahead += timedelta(minutes=31)
    calls = []

    async def forbid(*args):
        calls.append(1)
        raise RuntimeError

    monkeypatch.setattr(explain, "generate", forbid)
    second = investigate()
    result = second["analysis"]
    assert result["memory"] == "hit" and result["previous_incident_id"] == incident
    assert result["model_requests"] == 0 and not calls
    assert second["review"] is None and second["plans"] == []
    assert second["report"]["proposed_change"] == change
    new = lab.propose(second["incident_id"], change=change).json()
    assert lab.decide(new).status_code == 409 and len(lab.sent) == 1
    print("repeat verified memory hit, zero provider requests, fresh review required")


def test_verified_recurrence(monkeypatch, tmp_path):
    exercise(monkeypatch, tmp_path)


@pytest.mark.parametrize(
    "failure", ["connect_timeout", "read_timeout", 429, 403, 404, "invalid_output"]
)
def test_sdk_fallback(monkeypatch, tmp_path, failure):
    exercise(monkeypatch, tmp_path, failure=failure)
