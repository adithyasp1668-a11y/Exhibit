"""Local persistence and isolation check. No network or project DB."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from app.cases import CaseService, Conflict
from app.schemas import AlertIn
from app.store import CaseStore


def verify(folder):
    path = str(Path(folder) / "isolated.db")
    db = CaseStore(path)
    cases = CaseService(db)

    def submit(index):
        service = f"test-{index}"
        case = cases.create_incident(AlertIn(alert_name="Latency", service=service))
        cases.start_investigation(case.id)
        exhibit = db.next_exhibit_id("MET")
        db.save_exhibit(exhibit, case.id, {"id": exhibit, "service": service})
        return case.id, exhibit, service

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(submit, range(12)))
    reopened = CaseStore(path)
    assert len(reopened.list_incidents()) == len(set(r[1] for r in results)) == 12
    for case_id, exhibit, service in results:
        case = reopened.get_incident(case_id)
        assert case.status == "investigating" and case.service == service
        assert reopened.get_exhibit(exhibit)["service"] == service
        assert reopened.list_audit(case_id)
        try:
            cases.start_investigation(case_id)
        except Conflict:
            continue
        raise AssertionError("Duplicate start accepted")
    print("12 concurrent distinct cases isolated after reopen. Sequential duplicate starts rejected.")


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        verify(tmp)
