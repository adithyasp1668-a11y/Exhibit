from collections import deque
from datetime import datetime, timezone, timedelta

import pytest

from integration.hybrid import watch


def test_rolling_window_distinguishes_bad_results_and_monitor_outage():
    h = deque()
    assert watch.aggregate(h, 0, (200, True, 20))["error_percent"] == 0
    assert watch.aggregate(h, 10, (200, False, 40))["error_percent"] == 50
    missing = watch.aggregate(h, 12, (None, None, None))
    assert missing["unavailable"] and missing["error_percent"] is None
    assert watch.aggregate(h, 60, (None, False, 4000))["error_percent"] == 100
    point = watch.aggregate(h, 120, (200, True, 22))
    assert point["requests_per_second"] is None and point["p95_ms"] == 22
    assert point["error_percent"] == 0


def test_nearest_rank():
    h = deque()
    for i in range(1, 21):
        result = watch.aggregate(h, i, (200, True, i))
    assert result["p95_ms"] == 19


def test_sink_rejects_stale_and_excludes_unrelated_fields():
    point = watch.aggregate(deque(), 0, (200, True, 20))
    now = datetime.now(timezone.utc)
    row = dict(observation=dict(point, email="secret"), observed_at=now.isoformat(), deployed_sha=watch.SHA)
    assert watch.snapshot(row)["services"] == [point]
    with pytest.raises(ValueError):
        watch.snapshot(dict(row, observed_at=(now - timedelta(minutes=2)).isoformat()))
    with pytest.raises(ValueError):
        watch.snapshot(dict(row, observation=dict(point, p95_ms="secret")))


@pytest.mark.parametrize("bad", ["broken", "[400, true, 10, 20]", "[200, true, -1]", "[200, 1, 5]"])
def test_reject_bad_input(monkeypatch, bad):
    monkeypatch.setattr(watch, "invoke", lambda *a, **k: bad)
    assert watch.read([]) == (None, None, None)

def test_request_ingestion():
    from integration.hybrid.check_api import isolated_api
    with isolated_api() as (client, token, reader, _):
        for ok in (False, True, None):
            code = 200 if ok else None
            row = dict(observation=watch.aggregate(deque(), 0, (code, ok, 10)),
                       evidence_id="obs-" + watch.uuid4().hex, deployed_sha=watch.SHA,
                       observed_at=datetime.now(timezone.utc).isoformat(), http_status=code,
                       catalogue_ok=ok, secret="never forward")
            evidence = watch.request_evidence(row)
            if ok is None:
                assert evidence is None
                continue
            assert "never forward" not in str(evidence)
            assert evidence["healthy"] is ok
            assert not watch.submit(client, evidence, headers={"Authorization": "Bearer " + reader})
            auth = {"Authorization": "Bearer " + token}
            assert watch.submit(client, evidence, headers=auth)
            assert watch.submit(client, evidence, headers=auth)
            assert not watch.submit(client, dict(evidence, healthy=not ok), headers=auth)
