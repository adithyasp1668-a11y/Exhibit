"""Gemini may compose an explanation only from locally verified clauses."""

import asyncio
import json
import os
import re

from google import genai
from google.genai import types
from intelligence import quota
from pydantic import BaseModel, ConfigDict

from .provider import claim


class Choice(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    cause: str
    citations: list[str]
    check: str
    explanation: str


async def generate(model, packet):
    async with genai.Client(
        api_key=os.environ["GOOGLE_API_KEY"],
        http_options=types.HttpOptions(
            retry_options=types.HttpRetryOptions(attempts=1), timeout=12000
        ),
    ).aio as client:
        response = await client.models.generate_content(
            model=model,
            contents=json.dumps(packet),
            config=types.GenerateContentConfig(
                temperature=0,
                max_output_tokens=512,
                response_mime_type="application/json",
                response_schema=Choice,
                system_instruction="Explain this failed call by selecting the most relevant supplied candidate and the best next diagnostic check from its allowed choices. Return its exact cause, all its citation aliases, one exact explanation from explanations and one check key. Use the cautious explanation if the mechanism does not fit the failure. No extra text.",
            ),
        )
    return Choice.model_validate_json(response.text or "")


async def select(job, packet, seconds):
    model = os.getenv("EXHIBIT_V2_GEMINI_MODEL", "")
    scope = os.getenv("EXHIBIT_V2_GEMINI_SCOPE", "")
    if not model or scope != f"{job.workspace}/{job.environment}":
        return None, "disabled"
    if not re.fullmatch(r"gemini-[a-zA-Z0-9.-]{1,64}", model) or not os.getenv(
        "GOOGLE_API_KEY"
    ):
        return None, "unconfigured"
    if seconds <= 1:
        return None, "deadline"
    key, blocked = claim(job)
    if blocked:
        return None, blocked["status"]
    choice = None
    try:
        quota.reserve()
        async with asyncio.timeout(min(15, seconds - 1)):
            answer = await generate(model, packet)
        if any(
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
    except quota.BudgetError:
        status = "quota_blocked"
    except TimeoutError:
        status = "timeout"
    except Exception as exc:  # noqa: BLE001 - accept no raw SDK error text
        status = (
            "quota_exhausted" if getattr(exc, "code", None) == 429 else "provider_error"
        )
    try:
        with quota.transaction() as db:
            db.execute(
                "UPDATE m3_v2_calls SET status=? WHERE incident=?",
                ("explained" if choice else status, key),
            )
    except quota.BudgetError:
        pass
    return choice, status
