"""Which AI provider to ask, and which one to ask next when it runs out or stops answering."""

import os
import re
import time


DEFAULTS = {"gemini": "gemini-3.5-flash-lite", "openai": "gpt-6-luna"}
# How long a provider is skipped. Used-up credit or a refused key will not fix itself in a minute.
EXHAUSTED_S = 3600
OUTAGE_S = 300
RATE_LIMIT_S = 60
SPENT = {
    "insufficient_quota", "credit_balance_exhausted", "organization_spend_limit_exceeded", "project_spend_limit_exceeded",
    "api_key_spend_limit_exceeded", "organization_usage_limit_exceeded", "billing_hard_limit_reached",
}

_resting: dict[str, float] = {}


def model(provider):
    return os.getenv(provider.upper() + "_MODEL") or DEFAULTS[provider]


def configured(provider):
    names = ("GEMINI_API_KEY", "GOOGLE_API_KEY") if provider == "gemini" else ("OPENAI_API_KEY",)
    return any(os.getenv(name, "").strip() not in ("", "your-key-here") for name in names)


def order(selected, usable=configured):
    """Providers to try. The selected one leads unless it has no key or is resting."""
    if os.getenv("EXHIBIT_AI_FAILOVER", "on").strip().lower() in ("off", "0", "false", "no"):
        return [selected]
    names = [name for name in (selected, *(n for n in DEFAULTS if n != selected)) if usable(name)]
    now = time.monotonic()
    return sorted(names, key=lambda name: _resting.get(name, 0) > now) or [selected]


def route(issue):
    """(provider, model) that EXHIBIT_AI_ROUTES sets for this type of issue, for example errors=openai,memory=gemini/gemini-3.5-flash.

    None when nothing usable is set. model is None for the provider's usual one.
    """
    for item in os.getenv("EXHIBIT_AI_ROUTES", "").split(","):
        name, _, target = item.partition("=")
        if name.strip().lower() == issue:
            provider, _, wanted = target.strip().partition("/")
            return (provider.lower(), wanted or None) if provider.lower() in DEFAULTS else None
    return None


def rest(provider, seconds):
    if seconds:
        _resting[provider] = time.monotonic() + seconds


def _status(exc):
    code = getattr(exc, "code", None) or getattr(getattr(exc, "response", None), "status_code", None)
    if not str(code).isdigit():
        found = re.match(r"\s*([45]\d\d)\b", str(exc))
        code = found[1] if found else 0
    return int(code)


def _spent(exc):
    text = str(exc).lower()
    if "perday" in text or "per day" in text:
        return True
    try:
        error = exc.response.json()["error"]
        return bool({error.get("code"), error.get("type")} & SPENT)
    except (AttributeError, KeyError, TypeError, ValueError):
        return False


def cooldown(exc):
    """Seconds to skip the provider that raised this, or None when another provider is not the answer."""
    # The provider answered, but the answer was refused, cut off or unreadable.
    if isinstance(exc, (ValueError, KeyError, TypeError)) and not _status(exc):
        return None
    status = _status(exc)
    if status in (401, 402, 403) or "api key not valid" in str(exc).lower():
        return EXHAUSTED_S
    if status == 429:
        if _spent(exc):
            return EXHAUSTED_S
        try:
            return min(EXHAUSTED_S, max(RATE_LIMIT_S, float(exc.response.headers["Retry-After"])))
        except (AttributeError, KeyError, TypeError, ValueError):
            return RATE_LIMIT_S
    # A wrong model name or request fails at once, so there is nothing to wait out.
    return 0 if 400 <= status < 500 and status != 408 else OUTAGE_S
