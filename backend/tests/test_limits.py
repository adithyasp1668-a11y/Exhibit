"""Regression tests for simultaneous starts across connections. No API calls."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from app.cases import CaseService, Conflict
from app.schemas import AlertIn
from app.store import CaseStore


def test_only_one_same_case_start(tmp_path):
    path = str(tmp_path / "case.db")
    service = CaseService(CaseStore(path))
    case = service.create_incident(AlertIn(alert_name="Slow", service="frontend"))
    clients = [CaseService(CaseStore(path)) for _ in range(8)]
    gate = Barrier(len(clients))

    def start(client):
        gate.wait(timeout=10)
        try:
            return client.start_investigation(case.id).status
        except Conflict:
            return "conflict"

    with ThreadPoolExecutor(max_workers=len(clients)) as pool:
        outcomes = list(pool.map(start, clients))
    assert outcomes.count("investigating") == 1, outcomes
    assert outcomes.count("conflict") == 7
    assert sum(r["event"] == "investigation_started" for r in service.store.list_audit(case.id)) == 1
