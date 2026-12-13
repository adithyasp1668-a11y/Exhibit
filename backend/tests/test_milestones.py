def test_health(monkeypatch):
    from app.main import service_health
    from app.tools import prometheus

    def fetch(service, metric, start, end, key):
        if metric == "cpu":
            return {"status": "unavailable"}
        return {"exhibit": {"sampled_at": start if metric == "memory" else end,
                            "series": [{"value": 0}], "unit": "ms"}}

    monkeypatch.setattr(prometheus, "get_metrics", fetch)
    data = service_health("frontend")["metrics"]
    assert data["cpu"]["status"] == "unavailable"
    assert data["memory"]["status"] == "stale"
    assert data["p95_latency"]["value"] == 0



def test_evidence_gap():
    from app.proof_linker import evidence_gap
    from app.schemas import ToolLogEntry
    steps = [ToolLogEntry(step=1, tool="get_metrics", summary="checkout peak 950ms", exhibits=["MET-1"])]
    for claim in ["never reached 950ms", "peak 800ms", "see LOG-1"]:
        assert evidence_gap(claim, ["MET-1"], steps)
    assert evidence_gap("peak 950 ms", ["MET-1"], steps) is None


def test_one_start_wins(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from app.cases import CaseService, Conflict
    from app.store import CaseStore
    from app.schemas import AlertIn
    store = CaseStore(str(tmp_path / "start.db"))
    service = CaseService(store)
    case = service.create_incident(AlertIn(alert_name="Slow", service="checkout"))
    barrier = Barrier(8)

    def start(_):
        barrier.wait(timeout=5)
        try:
            service.start_investigation(case.id)
            return True
        except Conflict:
            return False

    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(start, range(8))) == 1
    assert len(store.list_audit(case.id)) == 2


def test_context_overflow(tmp_path, monkeypatch):
    from app.orchestrator import Evidence
    from app.cases import CaseService
    from app.store import CaseStore
    from app.schemas import AlertIn
    store = CaseStore(str(tmp_path / "budget.db"))
    inc = CaseService(store).create_incident(AlertIn(alert_name="Slow", service="checkout"))
    ev = Evidence(store, inc, "default", 12, 50)
    monkeypatch.setattr(ev, "_plan", lambda n, a: ({}, lambda: {"summary": "x" * 500}))
    assert ev.call("get_logs", {}) == {"status": "budget_exhausted"}
    assert ev.exhausted and ev.context_used == 0 and not ev.known
    assert "xxx" not in inc.tool_log[-1].summary
