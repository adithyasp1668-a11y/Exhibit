from app.orchestrator import Evidence
from app.cases import CaseService
from app.schemas import AlertIn
from app.store import CaseStore


def test_no_oversize_summary_reaches_model(tmp_path, monkeypatch):
    store = CaseStore(str(tmp_path / "budget.db"))
    case = CaseService(store).create_incident(AlertIn(alert_name="Slow", service="frontend"))
    evidence = Evidence(store, case, "default", 12, 32)
    raw = {"status":"ok", "summary":"oversized" * 300, "exhibit_id":"MET-1", "exhibit":{"id":"MET-1"}}
    monkeypatch.setattr(evidence, "_plan", lambda name,args: (args, lambda: raw))
    result = evidence.call("get_metrics", {})
    assert evidence.context_used <= 32
    assert result["status"] == "budget_exhausted"
    assert evidence.exhausted
    assert not evidence.known and not evidence.collected
    assert store.get_exhibit("MET-1") and store.get_incident(case.id).tool_log[0].summary == raw["summary"]
    assert "oversized" not in str(evidence.call("get_metrics", {}))


def test_late_result_preserves_earlier_evidence(tmp_path, monkeypatch):
    store = CaseStore(str(tmp_path / "partial.db"))
    case = CaseService(store).create_incident(AlertIn(alert_name="Slow", service="frontend"))
    evidence = Evidence(store, case, "default", 12, 100)

    def plan(name, args):
        ref = args["ref"]
        return args, lambda: {"summary": "short" if ref == "MET-1" else "x" * 500,
                              "exhibit_id": ref, "exhibit": {"id": ref}}

    monkeypatch.setattr(evidence, "_plan", plan)
    assert evidence.call("get_metrics", {"ref":"MET-1"})["status"] == "ok"
    used = evidence.context_used
    assert evidence.call("get_metrics", {"ref":"MET-1"})["status"] == "duplicate"
    assert evidence.call("get_metrics", {"ref":"MET-2"})["status"] == "budget_exhausted"
    assert evidence.calls == 2 and 0 < used == evidence.context_used <= 100
    assert evidence.known == {"MET-1"}
    assert [row["result"] for row in evidence.collected] == ["short"]
    assert store.get_exhibit("MET-2")
