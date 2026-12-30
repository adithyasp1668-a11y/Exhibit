"""Offline tests must never consume the operator's local request budget."""

import pytest

from intelligence import quota


@pytest.fixture(autouse=True)
def isolate_budget(monkeypatch, tmp_path):
    monkeypatch.setattr(quota, "DB", tmp_path / "test-guard" / "quota.sqlite3")
