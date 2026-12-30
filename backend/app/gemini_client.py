"""The AI model client: timeouts, bounded retries, model fallback, provider failover, token accounting."""

from __future__ import annotations

import json
import logging
import os
import random
import re
import time
from datetime import date
from typing import Any, Callable, Dict, List, Optional, Tuple

from intelligence import failover

from .tools.redact import redact_text

log = logging.getLogger("exhibit")

MAX_RETRIES = 3
# With a fallback configured, an overloaded model gets one retry before we move on.
RETRIES_BEFORE_FALLBACK = 1
# How long an overloaded model is skipped by later investigations in this process.
COOLDOWN_S = 300
MAX_RETRY_DELAY_S = 65.0
# A used-up daily quota will not come back soon. Check again after an hour, in case it has reset.
QUOTA_COOLDOWN_S = 3600

_cooling_down: Dict[str, float] = {}

_TRANSIENT = (
    "429",
    "500",
    "502",
    "503",
    "504",
    "timeout",
    "timed out",
    "deadline",
    "unavailable",
    "resource_exhausted",
    "connection",
    "disconnected",
    "eof",
    "ssl",
    "protocol",
)


class GeminiUnavailable(RuntimeError):
    """Gemini could not answer after the allowed retries and fallbacks."""


class DailyQuotaExhausted(GeminiUnavailable):
    """The project's requests for today are used up. Retrying cannot help."""


def price_per_1m(model: str, today: Optional[date] = None) -> Tuple[float, float]:
    """Published (input, output) USD per 1M tokens, checked 2026-12-12 at ai.google.dev/gemini-api/docs/pricing.

    GEMINI_PRICE_INPUT_PER_1M and GEMINI_PRICE_OUTPUT_PER_1M override it, e.g. for another model.
    """
    if model.startswith("gpt-"):
        default = (0.10, 0.50) if model.startswith("gpt-6-luna") else (0.40, 1.60)
        return (float(os.getenv("OPENAI_PRICE_INPUT_PER_1M") or default[0]),
                float(os.getenv("OPENAI_PRICE_OUTPUT_PER_1M") or default[1]))
    if "flash-lite" in model:
        default = (0.30, 2.50)
    elif (today or date.today()) < date(2027, 1, 1):
        default = (0.75, 3.75)  # Gemini 3.6 and 3.8 Flash
    else:
        default = (1.50, 7.50)
    return (
        float(os.getenv("GEMINI_PRICE_INPUT_PER_1M") or default[0]),
        float(os.getenv("GEMINI_PRICE_OUTPUT_PER_1M") or default[1]),
    )


def configured_models() -> List[str]:
    """GEMINI_MODEL first, then GEMINI_FALLBACK_MODELS (comma separated), without duplicates."""
    names = [os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")]
    names += os.getenv("GEMINI_FALLBACK_MODELS", "").split(",")
    out: List[str] = []
    for name in (n.strip() for n in names):
        if name and name not in out:
            out.append(name)
    return out


def provider_models() -> Dict[str, List[str]]:
    return {
        "gemini": configured_models(),
        "openai": [os.getenv("OPENAI_MODEL") or "gpt-6-luna"],
    }


def selected_provider() -> str:
    provider = os.getenv("EXHIBIT_AI_PROVIDER", "gemini").strip().lower()
    if provider not in ("gemini", "openai"):
        raise ValueError("EXHIBIT_AI_PROVIDER must be gemini or openai")
    return provider


def available_providers() -> Dict[str, List[str]]:
    return {name: models for name, models in provider_models().items()
            if os.getenv(name.upper() + "_API_KEY", "").strip() not in ("", "your-key-here")}


def _is_transient(exc: Exception) -> bool:
    text = f"{type(exc).__name__} {exc}".lower()
    return any(k in text for k in _TRANSIENT)


def _is_daily_quota(exc: Exception) -> bool:
    text = str(exc).lower()
    return "429" in text and ("perday" in text or "per day" in text)


def _server_retry_delay(exc: Exception) -> Optional[float]:
    """The wait a 429 asks for ("retryDelay: 23s" / "retry in 23.1s"), if it gives one."""
    m = re.search(r"(?:retryDelay\W+|retry in )(\d+(?:\.\d+)?)", str(exc))
    return float(m.group(1)) if m else None


def _short(exc: Exception) -> str:
    """One readable line. SDK errors carry the whole JSON body, which is noise in the UI."""
    m = re.search(r"'message': '([^']{1,300})", str(exc))
    text = m.group(1) if m else (str(exc) or type(exc).__name__)
    code = re.match(r"\s*(\d{3})\b", str(exc))
    text = text.split("\\n")[0].strip()[:220]
    return redact_text(f"HTTP {code.group(1)}: {text}" if code and m else text)


def _plain_history(contents: Any) -> Any:
    """Tool turns as text. Call IDs and thought signatures only mean something to the provider that made them."""
    if not isinstance(contents, list):
        return contents
    from google.genai import types

    out, calls = [], []
    for turn in contents:
        texts = []
        for part in turn.parts or []:
            if part.function_call:
                calls.append(part.function_call)
            elif part.function_response:
                args = dict(calls.pop(0).args or {}) if calls else {}
                texts.append(f"Result of {part.function_response.name} {json.dumps(args)}:\n{json.dumps(part.function_response.response)}")
            elif part.text and not part.thought:
                texts.append(part.text)
        if texts:
            out.append(types.Content(role=turn.role, parts=[types.Part(text=text) for text in texts]))
    return out


class GeminiClient:
    def __init__(
        self,
        models: Optional[List[str]] = None,
        client: Any = None,
        sleep: Callable[[float], None] = time.sleep,
        provider: Optional[str] = None,
    ) -> None:
        self.api_key = os.getenv("GEMINI_API_KEY", "").strip()
        if models is not None or client is not None:
            self.providers = ["gemini"]
        elif provider:
            self.providers = [provider]  # an explicit choice is never sent anywhere else
        else:
            self.providers = failover.order(selected_provider(), available_providers().__contains__)
        self._use(self.providers[0], models)
        self._switched = False
        self._routable = provider is None and models is None and client is None
        self.prompt_tokens = 0
        self.output_tokens = 0  # includes thinking tokens, which are billed as output
        self.cost_usd = 0.0
        self.calls = 0
        self.retries = 0
        self.peak_prompt_tokens = 0
        self.served: List[str] = []  # model versions that actually answered
        self.on_retry: Optional[Callable[[str, int, float], None]] = None
        self.on_switch: Optional[Callable[[str, str, str], None]] = None
        self.single_request = os.getenv("EXHIBIT_AI_MODE", "compact") == "compact" and client is None
        self._client = client
        self._sleep = sleep

    def _use(self, provider: str, models: Optional[List[str]] = None) -> None:
        self.provider = provider
        self.models = models or provider_models()[provider]
        self.model = self._first_healthy()

    def route(self, issue: str) -> None:
        """Start with the model that is set for this type of issue. The other provider stays as the backup."""
        chosen = failover.route(issue)
        if not chosen or not self._routable:
            return
        provider, model = chosen
        self.providers = failover.order(provider, available_providers().__contains__)
        models = provider_models()[provider]
        if model and self.providers[0] == provider:
            models = [model, *(name for name in models if name != model)]
            self._use(provider, models)
        else:
            self._use(self.providers[0])

    @property
    def openai(self) -> bool:
        return self.provider == "openai"

    def _first_healthy(self) -> str:
        now = time.monotonic()
        return next((m for m in self.models if _cooling_down.get(m, 0) <= now), self.models[-1])

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.output_tokens

    @property
    def model_label(self) -> str:
        """What to report: the version that answered. An alias can be served by a different model."""
        return " + ".join(self.served) if self.served else self.model

    def _get_client(self) -> Any:
        if self._client is None:
            if not self.api_key or self.api_key == "your-key-here":
                raise GeminiUnavailable("GEMINI_API_KEY is not configured")
            from google import genai
            from google.genai import types

            timeout_ms = int(float(os.getenv("GEMINI_TIMEOUT_S", "40")) * 1000)
            self._client = genai.Client(api_key=self.api_key, http_options=types.HttpOptions(
                timeout=timeout_ms, retry_options=types.HttpRetryOptions(attempts=1)))
        return self._client

    def _account(self, resp: Any) -> None:
        self.calls += 1
        version = getattr(resp, "model_version", None) or self.model
        usage = getattr(resp, "usage_metadata", None)
        if usage is not None:
            prompt = int(getattr(usage, "prompt_token_count", 0) or 0)
            total = int(getattr(usage, "total_token_count", 0) or 0)
            self.prompt_tokens += prompt
            output = max(0, total - prompt)
            self.output_tokens += output
            price_in, price_out = price_per_1m(version)
            self.cost_usd += (prompt * price_in + output * price_out) / 1_000_000.0
            self.peak_prompt_tokens = max(self.peak_prompt_tokens, prompt)
        if version not in self.served:
            self.served.append(version)

    def generate(self, contents: Any, config: Any = None) -> Any:
        """One answer. A provider that runs out or stops answering is replaced by the other configured one."""
        untried = [name for name in self.providers if name != self.provider]
        while True:
            try:
                sent = _plain_history(contents) if self._switched else contents
                return self._generate(sent, config, bool(untried))
            except GeminiUnavailable as exc:
                pause = failover.cooldown(exc.__cause__) if exc.__cause__ else None
                if pause is None:
                    raise
                failover.rest(self.provider, pause)
                if not untried:
                    raise
                log.warning("AI provider %s failed (%s). Switching to %s.", self.provider, exc, untried[0])
                self._use(untried.pop(0))
                self._switched = True
                if self.on_switch:
                    # Case activity reaches the website, so it does not name the provider.
                    self.on_switch("The AI model", "the backup AI model",
                                   "its quota is used up" if pause == failover.EXHAUSTED_S else "it is unavailable")

    def _generate(self, contents: Any, config: Any, backup: bool) -> Any:
        """One provider, with up to MAX_RETRIES retries, moving to a fallback model if one is set."""
        if self.openai:
            from .openai_client import generate
            if not os.getenv("OPENAI_API_KEY"):
                log.warning("OPENAI_API_KEY is not configured")
                raise GeminiUnavailable("The AI model is not configured")
            try:
                response = generate(self.model, contents, config)
            except Exception as exc:
                # Case messages reach the website, so only the server log names the provider.
                log.warning("OpenAI request failed: %s %s", type(exc).__name__,
                            getattr(getattr(exc, "response", None), "status_code", ""))
                if getattr(exc, "response", None) is not None:
                    raise GeminiUnavailable(f"AI model HTTP {exc.response.status_code}") from exc
                raise GeminiUnavailable(f"AI model request failed: {type(exc).__name__}") from exc
            self._account(response)
            return response
        client = self._get_client()
        retries_here = 0  # on the current model
        retries_left = 0 if self.single_request else MAX_RETRIES

        while True:
            try:
                resp = client.models.generate_content(model=self.model, contents=contents, config=config)
                self._account(resp)
                return resp
            except Exception as exc:
                if not _is_transient(exc):
                    raise GeminiUnavailable(f"Gemini refused the request: {_short(exc)}") from exc

                daily = _is_daily_quota(exc)
                reason = "today's request quota for this model is used up" if daily else _short(exc)
                fallback = None if self.single_request else self._next_model()
                hung = "timeout" in type(exc).__name__.lower() or "timed out" in str(exc).lower()
                if daily or (fallback and (hung or retries_here >= RETRIES_BEFORE_FALLBACK)):
                    _cooling_down[self.model] = time.monotonic() + (QUOTA_COOLDOWN_S if daily else COOLDOWN_S)
                if daily and not fallback:
                    raise DailyQuotaExhausted(
                        f"Gemini's daily request quota for {self.model} is used up. It resets at midnight Pacific time; "
                        "a paid API key removes the limit"
                    ) from exc
                if fallback and (daily or hung or retries_here >= RETRIES_BEFORE_FALLBACK):
                    previous, self.model = self.model, fallback
                    retries_here = 0
                    if self.on_switch:
                        self.on_switch(previous, fallback, reason)
                    continue
                if retries_left == 0 or (backup and (hung or retries_here >= RETRIES_BEFORE_FALLBACK)):
                    raise GeminiUnavailable(f"API unavailable after {self.retries} retries ({reason})") from exc

                delay = (2**retries_here) + random.uniform(0.1, 0.6)
                asked = _server_retry_delay(exc)
                if asked is not None and not fallback:
                    delay = min(asked + 1.0, MAX_RETRY_DELAY_S)
                self.retries += 1
                if self.on_retry:
                    self.on_retry(self.model, self.retries, delay)
                retries_left -= 1
                retries_here += 1
                self._sleep(delay)

    def _next_model(self) -> Optional[str]:
        i = self.models.index(self.model)
        return self.models[i + 1] if i + 1 < len(self.models) else None
