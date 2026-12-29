"""Exercise the pinned SDK serializer and parser without contacting Google."""

import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest

from intelligence import quota
from v2_investigation import explain


@pytest.mark.parametrize(
    "finish,text,status",
    [
        ("STOP", None, "gemini-test"),
        ("STOP", "SECRET", "invalid_output"),
        ("MAX_TOKENS", "SECRET", "output_truncated"),
        ("SAFETY", "", "incomplete_response"),
    ],
)
def test_sdk(monkeypatch, tmp_path, finish, text, status):
    monkeypatch.setattr(quota, "DB", tmp_path / "quota.db")
    monkeypatch.setenv("GOOGLE_API_KEY", "fixture")
    monkeypatch.setenv("EXHIBIT_V2_GEMINI_MODEL", "gemini-test")
    monkeypatch.setenv("EXHIBIT_V2_GEMINI_SCOPE", "demo/test")
    monkeypatch.setenv("GOOGLE_GENAI_USE_VERTEXAI", "false")
    job = SimpleNamespace(workspace="demo", environment="test", incident_id="incident")
    packet = {
        "candidates": [
            {
                "cause": "dns_ok",
                "checks": {"name": "Review name"},
                "citations": ["e0"],
                "explanations": ["Check failed"],
            }
        ]
    }
    sent = []

    async def transport(self, request):
        method, path, body = (
            request.method,
            request.url.path,
            json.loads(request.content),
        )
        sent.append(path)
        assert method.lower() == "post"
        assert (
            body["generationConfig"]["responseJsonSchema"]["additionalProperties"]
            is False
        )
        assert json.loads(body["contents"][0]["parts"][0]["text"]) == packet
        content = (
            text
            if text is not None
            else json.dumps(
                {
                    "cause": "dns_ok",
                    "citations": ["e0"],
                    "check": "name",
                    "explanation": "Check failed",
                }
            )
        )
        return httpx.Response(
            200,
            content=json.dumps(
                {
                    "candidates": [
                        {
                            "finishReason": finish,
                            "content": {"role": "model", "parts": [{"text": content}]},
                        }
                    ]
                }
            ),
        )

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", transport)
    usage = SimpleNamespace(requests=0)
    answer, actual = asyncio.run(explain.select(job, packet, 20, usage))
    assert usage.requests == 1
    assert actual == status and bool(answer) == (text is None)
    assert sent == ["/v1beta/models/gemini-test:generateContent"]
