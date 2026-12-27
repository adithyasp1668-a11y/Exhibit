"""Failed requests during an incident, checked against the simulator's own numbers and against awkward metrics."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import impact
from app.cases import CaseService, Conflict, Unavailable, build_proposed_action
from app.factory import create_app
from app.schemas import AlertIn, AlertmanagerAlert, GeminiActionOut, Incident, RecoveryCheck
from app.store import CaseStore

FIRED = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)


# -- against the simulator, which knows how many requests really failed ---------------


def inject(sim, monkeypatch, scenario, cases=None):
    """A fault that lasts five more minutes and ended five minutes ago."""
    real = sim.cluster.clock()
    monkeypatch.setattr(sim.cluster, "clock", lambda: real)
    alert = sim.inject(sim.Inject(scenario_id=scenario))["alert"]
    monkeypatch.setattr(sim.cluster, "clock", lambda: real + 300)
    sim.cluster.end_faults()
    monkeypatch.setattr(sim.cluster, "clock", lambda: real + 600)
    now = datetime.fromtimestamp(real + 600, timezone.utc)
    cases.now = now.isoformat
    return cases.receive_alertmanager([AlertmanagerAlert(**alert)])[0]


def really_failed(sim, service):
    fault = sim.cluster.faults[0]
    seconds = range(int(fault.start), int(fault.end) + 30)
    return sum(sim.cluster.request_rate(service, t) * sim.cluster.error_share(service, t) for t in seconds)


@pytest.fixture
def cases(tmp_path):
    return CaseService(CaseStore(str(tmp_path / "impact.db")))


@pytest.mark.parametrize("scenario, services", [
    ("S04", ["frontend"]),
    ("S05", ["checkoutservice", "frontend"]),
    ("S10", ["checkoutservice", "frontend"]),
    ("S12", ["frontend"]),
])
def test_counts_match_what_really_failed(simulator, monkeypatch, cases, scenario, services):
    inc = inject(simulator, monkeypatch, scenario, cases)
    found = cases.measure_impact(inc.id)
    assert [s.service for s in found.services] == services
    for s in found.services:
        assert s.status == "recovered"
        assert s.failed_requests == pytest.approx(really_failed(simulator, s.service), rel=0.05)
        assert s.failed_requests <= s.total_requests
        lasted = datetime.fromisoformat(s.failing_until) - datetime.fromisoformat(s.failing_from)
        assert lasted == pytest.approx(timedelta(minutes=9), abs=timedelta(minutes=1))


def test_slow_requests_are_not_failed_requests(simulator, monkeypatch, cases):
    found = cases.measure_impact(inject(simulator, monkeypatch, "S01", cases).id)
    assert [(s.status, s.failed_requests, s.failing_from) for s in found.services] == [("no_extra_failures", 0, None)]


def test_no_answer_is_not_zero(simulator, monkeypatch, cases):
    inc = inject(simulator, monkeypatch, "S10", cases)
    simulator.cluster.down_sources = ["prometheus"]
    with pytest.raises(Unavailable, match="cannot be counted"):
        cases.measure_impact(inc.id)
    cases.refresh_impact(inc.id)  # the automatic one only logs it
    assert cases.get(inc.id).impact is None
    assert "impact_measured" not in [row["event"] for row in cases.audit(inc.id)]


def test_a_saved_count_survives_metrics_that_forgot(simulator, monkeypatch, cases):
    inc = inject(simulator, monkeypatch, "S10", cases)
    saved = cases.measure_impact(inc.id, "alice")
    simulator.cluster.reset()
    with pytest.raises(Conflict, match="saved measurement was kept"):
        cases.measure_impact(inc.id, "alice")
    assert cases.get(inc.id).impact == saved


# -- awkward metrics ------------------------------------------------------------------


def measure(monkeypatch, error_pct, until=20, rate=10.0, firing_time=None):
    """error_pct(minute) for each minute around the alert; None means no traffic in that step."""
    now = FIRED + timedelta(minutes=until)

    def read_range(service, metric, start, end, step):
        at, points = datetime.fromisoformat(start), []
        while at <= datetime.fromisoformat(end):
            value = error_pct((at - FIRED).total_seconds() / 60)
            if value is not None:
                points.append((at.timestamp(), value if metric == "error_rate" else rate))
            elif metric == "request_rate":
                points.append((at.timestamp(), 0.0))
            at += timedelta(seconds=int(step.rstrip("s")))
        return points

    monkeypatch.setattr(impact, "read_range", read_range)
    inc = Incident(id="INC-1", alert_name="A", service="frontend", metric="error_rate", threshold="> 5%", observed_value="",
                   firing_time=firing_time or FIRED.isoformat(), summary="")
    return impact.measure(inc, now).services[0]


def minute(text):
    return (datetime.fromisoformat(text) - FIRED).total_seconds() / 60


def test_ongoing_failures_have_no_end(monkeypatch):
    found = measure(monkeypatch, lambda m: 50.0 if m >= -2 else 0.0)
    assert found.status == "failing" and found.failing_until is None and minute(found.failing_from) == -2
    assert (found.total_requests, found.failed_requests) == (13300, 6650)  # 133 samples of 10 s at 10 requests a second


def test_the_end_is_noticed_within_seconds(monkeypatch):
    found = measure(monkeypatch, lambda m: 50.0 if -2 <= m < 19.8 else 0.0)  # it stopped 12 seconds ago
    assert found.status == "recovered"


def test_other_incidents_on_the_service_are_left_out(monkeypatch):
    bursts = [(-14, -11), (-1, 4), (12, 18)]
    found = measure(monkeypatch, lambda m: 40.0 if any(a <= m < b for a, b in bursts) else 0.1, until=30)
    assert found.status == "recovered"
    assert (minute(found.failing_from), minute(found.failing_until)) == (-1, pytest.approx(4, abs=0.2))


def test_short_pauses_belong_to_one_incident(monkeypatch):
    found = measure(monkeypatch, lambda m: 40.0 if -1 <= m < 4 or 7 <= m < 9 else 0.0)
    assert (minute(found.failing_from), minute(found.failing_until)) == (-1, pytest.approx(9, abs=0.2))
    assert found.error_rate_pct < found.peak_error_rate_pct == 40


def test_an_outage_older_than_the_alert_is_not_called_usual(monkeypatch):
    found = measure(monkeypatch, lambda m: 50.0)  # reported by hand, long after it began
    assert found.status == "failing" and found.usual_error_rate_pct == 50 and found.failed_requests > 0


def test_a_usual_error_rate_is_not_an_incident(monkeypatch):
    found = measure(monkeypatch, lambda m: 2.5)
    assert (found.status, found.failed_requests, found.usual_error_rate_pct) == ("no_extra_failures", 0, 2.5)


@pytest.mark.parametrize("error_pct", [lambda m: None, lambda m: 0.0 if m > 10 else None])
def test_no_readings_around_the_alert_means_no_answer(monkeypatch, error_pct):
    found = measure(monkeypatch, error_pct)
    assert found.status == "no_data" and found.failed_requests is None


def test_silence_does_not_end_an_incident(monkeypatch):
    found = measure(monkeypatch, lambda m: None if 2 <= m < 14 else (60.0 if m >= -1 else 0.0))
    assert found.status == "failing" and minute(found.failing_from) == -1
    assert found.total_requests == 55 * 10 * 10  # only the 55 steps that had traffic


# -- HTTP -----------------------------------------------------------------------------


@pytest.fixture
def web(simulator, monkeypatch, tmp_path):
    monkeypatch.setenv("EXHIBIT_REVIEWERS", "alice:alice-token-0123456789")
    store = CaseStore(str(tmp_path / "web.db"))

    def investigate(incident_id):
        inc = store.get_incident(incident_id)
        inc.status = "diagnosed"
        store.update_incident(inc)

    app = create_app(store=store, orchestrator=SimpleNamespace(investigate=investigate))
    return SimpleNamespace(http=TestClient(app), cases=app.state.cases, auth={"Authorization": "Bearer alice-token-0123456789"})


def test_measured_by_itself_after_an_investigation(web, simulator, monkeypatch):
    inc = inject(simulator, monkeypatch, "S10", web.cases)
    assert web.http.get(f"/api/incidents/{inc.id}", headers=web.auth).json()["impact"] is None
    assert web.http.post(f"/api/incidents/{inc.id}/investigate", headers=web.auth).status_code == 200
    case = web.http.get(f"/api/incidents/{inc.id}", headers=web.auth).json()
    assert case["status"] == "diagnosed" and case["impact"]["services"][0]["failed_requests"] > 1000
    entry = web.http.get(f"/api/incidents/{inc.id}/audit", headers=web.auth).json()[-1]
    assert entry["event"] == "impact_measured" and "actor" not in entry["payload"]


def test_measured_by_itself_after_a_recovery_check(web, simulator, monkeypatch):
    inc = inject(simulator, monkeypatch, "S10", web.cases)
    action = build_proposed_action("ACT-1", GeminiActionOut(description="x", command="kubectl rollout undo deployment/checkoutservice"), "default")
    inc.proposed_action = action.model_copy(update={"status": "approved", "executed_at": inc.firing_time})
    web.cases.store.update_incident(inc)
    check = RecoveryCheck(service="checkoutservice", metric="error_rate", unit="%", limit=5, checked_at="2026", values=[1], request_rates=[1], below_limit=True)
    monkeypatch.setattr("app.recovery.observe", lambda *_: check)
    assert web.http.post(f"/api/incidents/{inc.id}/actions/ACT-1/recovery", headers=web.auth).status_code == 200
    case = web.http.get(f"/api/incidents/{inc.id}", headers=web.auth).json()
    assert case["proposed_action"]["recovery"]["below_limit"] and case["impact"]["services"][0]["status"] == "recovered"


def test_measuring_on_request(web, simulator, monkeypatch):
    inc = inject(simulator, monkeypatch, "S10", web.cases)
    url = f"/api/incidents/{inc.id}/impact"
    assert web.http.post(url).status_code == 401
    assert web.http.post("/api/incidents/INC-NONE/impact", headers=web.auth).status_code == 404
    found = web.http.post(url, headers=web.auth)
    assert found.status_code == 200 and found.json() == web.http.get(f"/api/incidents/{inc.id}", headers=web.auth).json()["impact"]
    assert web.http.get(f"/api/incidents/{inc.id}/audit", headers=web.auth).json()[-1]["payload"]["actor"] == "alice"

    web.cases.start_investigation(inc.id)
    assert web.http.post(url, headers=web.auth).status_code == 409


def test_an_alert_without_a_usable_time_is_refused(web, simulator):
    inc = web.cases.create_incident(AlertIn(alert_name="A", service="frontend", firing_time="yesterday"))
    refused = web.http.post(f"/api/incidents/{inc.id}/impact", headers=web.auth)
    assert refused.status_code == 400 and "is not a time" in refused.json()["detail"]
