import json
import shutil
from uuid import uuid4

import pytest

from evaluation.phase3 import prepare
from evaluation.phase6 import build, scan
from intelligence.recovery_advice import advise


def case(tmp_path, name="rejection"):
    folder = tmp_path / "first"
    data, _ = prepare(folder, "gemini-test", name)
    events = [
        json.loads(x) for x in (folder / "journal.jsonl").read_text().splitlines()
    ]
    return data, events


@pytest.mark.parametrize(
    "name,state",
    [
        ("rejection", "incomplete"),
        ("slow-payment", "confirmed"),
        ("healthy", "confirmed"),
        ("payment-down", "no_receipt_observed"),
        ("bad-route", "no_receipt_observed"),
    ],
)
def test_outcomes(tmp_path, name, state):
    data, events = case(tmp_path, name)
    r = advise(data, events + [events[0]])
    assert (
        r["state"] == state
        and not r["execution_authorized"]
        and not r["repeat_payment_allowed"]
    )
    assert r["amount_minor"] is None and events[0]["event_id"] not in str(r)


def test_missing_receipt(tmp_path):
    data, events = case(tmp_path)
    events[1]["reference"] = None
    assert advise(data, events)["state"] == "manual_review"


def test_unknown(tmp_path):
    data, events = case(tmp_path)
    events[2]["event"] = "SHIPPING_OUTCOME_UNKNOWN"
    assert advise(data, events)["state"] == "manual_review"


def test_conflict(tmp_path):
    data, events = case(tmp_path)
    with pytest.raises(ValueError):
        advise(data, events + [dict(events[0], http_status=500)])
    events[1]["transaction_id"] = str(uuid4())
    with pytest.raises(ValueError):
        advise(data, events)


def test_exclusion(tmp_path):
    case(tmp_path, "ambiguous")
    assert scan(tmp_path)[0] == []


def test_unique(tmp_path):
    data, events = case(tmp_path)
    shutil.copytree(tmp_path / "first", tmp_path / "copy")
    out = build(tmp_path)
    assert len(json.loads((out / "advice.json").read_text())["transactions"]) == 1
    assert events[1]["reference"] not in (out / "index.html").read_text()
