import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest

from evaluation.phase5 import metrics
from intelligence import engine, quota
from intelligence.models import InvestigationInput, stamp


def test_race():
    quota.configure(3, 100)

    def attempt(i):
        try:
            quota.reserve()
        except quota.Blocked:
            return 0
        return 1

    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(attempt, range(15))) == 3
    assert quota.status()["day_used"] == 3


def test_demo_expiry(monkeypatch):
    now = [100000.0]
    monkeypatch.setattr(quota, "time", SimpleNamespace(time=lambda: now[0]))
    quota.configure(10, 5)
    for _ in range(3):
        quota.reserve()
    with pytest.raises(quota.Blocked):
        quota.reserve()
    quota.demo(1)
    quota.reserve()
    now[0] += 61
    with pytest.raises(quota.Blocked):
        quota.reserve()
    quota.demo(1)
    quota.reserve()
    with pytest.raises(quota.Blocked):
        quota.reserve()
    now[0] += 86400
    assert quota.status()["day_used"] == 0


def test_retry_after():
    error = SimpleNamespace(response=SimpleNamespace(headers={"retry-after": "77"}))
    assert engine.retry_delay(error) == 77
    error.response.headers = {"Retry-After": "bad"}
    assert engine.retry_delay(error) == 1


def test_quota_reconfiguration():
    quota.reserve()
    quota.configure(2, 4)
    assert quota.status()["day_left"] == 2
    quota.pause(30)
    with pytest.raises(quota.Blocked):
        quota.reserve()
    assert quota.status()["day_used"] == 1


def test_storage_error():
    quota.DB.parent.write_text("blocked")
    with pytest.raises(quota.BudgetError):
        quota.reserve()


def test_invalid():
    with pytest.raises(ValueError):
        quota.configure(0, 10)
    with pytest.raises(quota.BudgetError):
        quota.demo(30)


def test_missing_usage():
    info = metrics([dict(finding=None)])
    assert info["input_tokens"] is None and info["unknown_input_tokens"] == 1


def test_provider_cooldown(monkeypatch):
    calls = []

    async def submit(*args):
        calls.append(True)
        error = RuntimeError()
        error.code = 429
        error.response = SimpleNamespace(headers={"Retry-After": "90"})
        raise error

    async def progress(event):
        pass

    monkeypatch.setenv("GOOGLE_API_KEY", "offline")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test")
    monkeypatch.setattr(engine, "gemini", submit)
    now = datetime.now(UTC)
    job = InvestigationInput(
        incident_id=str(uuid4()),
        job_id=str(uuid4()),
        environment_id="exibit-lab",
        window_start=stamp(now - timedelta(minutes=5)),
        window_end=stamp(now),
        alert_ids=[],
        evidence_version=1,
        evidence_ids=[],
        model_id="gemini-test",
        max_calls=3,
        deadline_at=stamp(now + timedelta(seconds=45)),
    )
    first, second = [
        asyncio.run(engine.investigate(job, [], progress)) for _ in range(2)
    ]
    assert first.model_status == second.model_status == "quota_exhausted"
    assert len(calls) == 1 and first.usage.calls == 1 and second.usage.calls == 0
