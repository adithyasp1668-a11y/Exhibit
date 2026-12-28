"""Optional, narrow Gemini second opinion. The caller owns consent and policy."""

import asyncio
import hashlib
import json
import os
import re
from uuid import uuid4

from intelligence import engine, quota


async def review(snapshot, rows, model):
    result = {
        "provider": "Gemini/ADK",
        "model": None,
        "status": "disabled",
        "calls": 0,
        "input_tokens": None,
        "output_tokens": None,
        "mode": "deterministic_fallback",
        "supporting_ids": [],
    }
    if model is None:
        return result
    if not re.fullmatch(r"gemini-[a-zA-Z0-9.-]{1,64}", model) or not os.getenv(
        "GOOGLE_API_KEY"
    ):
        return result | {"status": "unconfigured"}
    result["model"] = model
    # Only normalized endpoint health has exact semantics in V1's closed vocabulary.
    checks = [r for r in rows if r.kind == "endpoints_ready"]
    if not checks or not any(
        r.kind in {"call_failed", "connection_refused"} for r in rows
    ):
        return result | {"status": "insufficient_input"}
    aliases = {str(uuid4()): r for r in checks}
    packet = [
        {
            "service": "dependency",
            "query": "ready",
            "status": "ok",
            "value": r.value,
            "unit": "bool",
            "evidence_id": k,
        }
        for k, r in aliases.items()
    ]
    key, blocked = claim(snapshot)
    if blocked:
        return result | blocked
    usage = {"input_tokens": None, "output_tokens": None}
    try:
        quota.reserve()
        result["calls"] = 1
        async with asyncio.timeout(30):
            answer = await engine.gemini(model, json.dumps(packet), usage)
        if answer.unknown and not answer.candidates and not answer.checks:
            status = "abstained"
        elif len(answer.candidates) == 1 and not answer.unknown and not answer.checks:
            h = answer.candidates[0]
            if (
                (h.service, h.fault_type) != ("dependency", "unavailable")
                or any(r.value for r in checks)
                or not all(i in aliases for i in h.citations)
            ):
                raise ValueError("Unsupported model citation")
            result["supporting_ids"] = [aliases[i].evidence_id for i in h.citations]
            result["mode"] = "deterministic_with_model_corroboration"
            status = "corroborated"
        else:
            status = "invalid_output"
    except quota.Blocked:
        status = "quota_blocked"
    except quota.BudgetError:
        status = "ledger_unavailable"
    except TimeoutError:
        status = "timeout"
    except ValueError:
        status = "invalid_output"
    except Exception as exc:  # noqa: BLE001 - isolate SDK failures without returning raw exceptions
        status = (
            "quota_exhausted"
            if str(getattr(exc, "code", "")) == "429"
            else "provider_error"
        )
    try:
        with quota.transaction() as db:
            db.execute(
                "UPDATE m3_v2_calls SET status=? WHERE incident=?", (status, key)
            )
    except quota.BudgetError:
        result["ledger_warning"] = True
    return result | usage | {"status": status}


def claim(snapshot):
    key = hashlib.sha256(
        json.dumps(
            [snapshot.workspace, snapshot.environment, snapshot.incident_id]
        ).encode()
    ).hexdigest()
    try:
        with quota.transaction() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS m3_v2_calls (incident TEXT PRIMARY KEY, status TEXT)"
            )
            if not db.execute(
                "INSERT OR IGNORE INTO m3_v2_calls VALUES (?, 'reserved')", (key,)
            ).rowcount:
                prior = db.execute(
                    "SELECT status FROM m3_v2_calls WHERE incident=?", (key,)
                ).fetchone()[0]
                return key, {"status": "deduplicated", "prior_status": prior}
    except quota.BudgetError:
        return key, {"status": "ledger_unavailable"}
    return key, None
