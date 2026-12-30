"""Gemini may compose an explanation only from locally verified clauses."""

import asyncio
import json
import os
import re

import httpx
from google import genai
from google.genai import types
from pydantic import BaseModel, ConfigDict, ValidationError

from intelligence import quota

from .provider import claim


class Choice(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    cause: str
    citations: list[str]
    check: str
    explanation: str


async def generate(model, packet, usage):
    async def dispatched(request):
        if usage.requests:
            raise ResponseFailure("duplicate_dispatch_blocked")
        usage.requests += 1

    async with httpx.AsyncClient(
        timeout=12, event_hooks={"request": [dispatched]}
    ) as http:
        return await _generate(model, packet, usage, http)


async def _generate(model, packet, usage, http):
    async with genai.Client(
        api_key=os.environ["GOOGLE_API_KEY"],
        http_options=types.HttpOptions(
            httpx_async_client=http,
            retry_options=types.HttpRetryOptions(attempts=1),
            timeout=12000,
        ),
    ).aio as client:
        response = await client.models.generate_content(
            model=model,
            contents=json.dumps(packet),
            config=types.GenerateContentConfig(
                temperature=0,
                max_output_tokens=512,
                response_mime_type="application/json",
                response_json_schema=Choice.model_json_schema(),
                system_instruction="Explain this failed call by selecting the most relevant supplied candidate and the best next diagnostic check from its allowed choices. Return its exact cause, all its citation aliases, one exact explanation from explanations and one check key. Use the cautious explanation if the mechanism does not fit the failure. No extra text.",
            ),
        )
    if response.usage_metadata:
        usage.input_tokens = response.usage_metadata.prompt_token_count
        usage.output_tokens = response.usage_metadata.candidates_token_count
    if not response.candidates:
        raise ResponseFailure("empty_or_blocked")
    reason = response.candidates[0].finish_reason
    if reason == types.FinishReason.MAX_TOKENS:
        raise ResponseFailure("output_truncated")
    if reason != types.FinishReason.STOP:
        raise ResponseFailure("incomplete_response")
    return Choice.model_validate_json(response.text or "")


class ResponseFailure(Exception):
    """Only raised with fixed internal status labels."""


def category(exc):
    """Do not serialize SDK exception messages, URLs, headers or response bodies."""
    if isinstance(exc, httpx.ConnectTimeout):
        return "connect_timeout"
    if isinstance(exc, httpx.ReadTimeout):
        return "read_timeout"
    if isinstance(exc, (TimeoutError, httpx.TimeoutException)):
        return "timeout"
    if isinstance(exc, (httpx.TransportError, ConnectionError)):
        return "connection_failed"
    code = getattr(exc, "code", None) or getattr(
        getattr(exc, "response", None), "status_code", None
    )
    if isinstance(code, (str, int)) and str(code).isdigit() and len(str(code)) == 3:
        return {
            400: "request_rejected",
            401: "authentication_failed",
            403: "access_denied",
            404: "model_or_endpoint_not_found",
            408: "timeout",
            429: "rate_or_quota_limit",
            504: "timeout",
        }.get(
            int(code),
            "provider_unavailable" if int(code) >= 500 else "provider_http_error",
        )
    if isinstance(exc, (ValueError, TypeError, AttributeError, ImportError)):
        return "sdk_or_configuration_error"
    return "provider_runtime_error"


async def select(job, packet, seconds, usage):
    model = os.getenv("EXHIBIT_V2_GEMINI_MODEL", "")
    scope = os.getenv("EXHIBIT_V2_GEMINI_SCOPE", "")
    if not model:
        return None, "disabled"
    if scope != f"{job.workspace}/{job.environment}":
        return None, "scope_not_authorized"
    if not re.fullmatch(r"gemini-[a-zA-Z0-9.-]{1,64}", model):
        return None, "invalid_model_id"
    if not os.getenv("GOOGLE_API_KEY", "").strip():
        return None, "missing_api_key"
    if seconds <= 1:
        return None, "deadline"
    usage.provider = "google"
    usage.model = model
    key, blocked = claim(job)
    if blocked:
        return None, blocked["status"]
    choice = None
    try:
        quota.reserve()
        async with asyncio.timeout(min(15, seconds - 1)):
            answer = await generate(model, packet, usage)
        if usage.requests == 1 and any(
            answer.cause == item["cause"]
            and sorted(answer.citations) == sorted(item["citations"])
            and answer.check in item["checks"]
            and answer.explanation in item["explanations"]
            for item in packet["candidates"]
        ):
            choice = answer
            status = model
        else:
            status = "invalid_output"
    except quota.Blocked:
        status = "quota_blocked"
    except quota.BudgetError:
        status = "ledger_unavailable"
    except ResponseFailure as exc:
        status = exc.args[0]
    except ValidationError:
        status = "invalid_output"
    except TimeoutError:
        status = "timeout"
    except Exception as exc:  # noqa: BLE001 - accept no raw SDK error text
        status = category(exc)
    try:
        with quota.transaction() as db:
            db.execute(
                "UPDATE m3_v2_calls SET status=? WHERE incident=?",
                ("explained" if choice else status, key),
            )
    except quota.BudgetError:
        pass
    return choice, status
