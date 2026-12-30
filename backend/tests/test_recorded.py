"""A recorded test run is replayed as it was, and through Exhibit's own tools."""
import re

import pytest
from simulator import recorded

RUN = {"service": "shop", "commit": "a" * 40, "seconds": 100, "requests": [
    {"offset_ms": 1000, "method": "POST", "route": "/checkout", "status": 200, "duration_ms": 12.0, "key": "k1",
     "requested_quantity": 10, "order": "CW-1", "order_quantity": 10, "code": None},
    {"offset_ms": 3000, "method": "POST", "route": "/checkout", "status": 200, "duration_ms": 9.0, "key": "k1",
     "requested_quantity": 100, "order": "CW-1", "order_quantity": 10, "code": None},
    {"offset_ms": 5000, "method": "POST", "route": "/checkout", "status": 400, "duration_ms": 2.0, "key": "k2",
     "requested_quantity": 10, "order": None, "order_quantity": None, "pincode_characters": 7, "code": "INVALID_CHECKOUT"}]}


@pytest.fixture(autouse=True)
def run(monkeypatch):
    monkeypatch.setitem(recorded.RUNS, "shop", RUN)


def test_a_wrong_order_and_a_refusal_are_the_only_errors():
    lines = [line for _, line in recorded.logs("shop", 1000, 1010, re.compile("(?i)(error|refused)"), 50)[0]["values"]]
    assert lines == ["WARN checkout refused: code=INVALID_CHECKOUT pincode_characters=7 requested_quantity=10 status=400", "ERROR order check failed: 100 requested, order CW-1 has 10. request_key=k1 status=200"]
    everything = recorded.logs("shop", 1000, 1010, None, 50)[0]
    assert len(everything["values"]) == 4 and "test-run" in everything["stream"]["pod"]


def test_metrics_and_traces_are_the_recorded_ones():
    assert recorded.metric("shop", "calls_total", 1010, 1010, 30)[0]["values"][0][1] == f"{3 / 60:.4f}"
    assert float(recorded.metric("shop", "STATUS_CODE_ERROR", 1010, 1010, 30)[0]["values"][0][1]) == 0
    assert recorded.metric("shop", "memory_working_set", 1010, 1010, 30) == []
    newest = recorded.traces("shop", 1000, 1010, 1)[0]["spans"][0]
    assert newest["duration"] == 2000 and newest["startTime"] == 1005_000_000


def test_the_published_recording_says_what_it_is():
    run = recorded.load()["customworks-checkout"]
    assert re.fullmatch("[0-9a-f]{40}", run["commit"]) and run["recorded_at"] and run["requests"]
    wrong = [r for r in run["requests"] if recorded._wrong(r)]
    assert wrong and all(r["status"] == 200 for r in wrong)
