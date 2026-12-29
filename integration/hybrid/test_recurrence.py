"""Offline cases for the physical proof reader. No credentials or Docker."""
from uuid import uuid4

import httpx
import pytest

from integration.hybrid import check_recurrence as proof


def incident():
    key = str(uuid4())
    rows = [
        dict(kind="request", source="probe", healthy=False,
             probe=dict(check="connection_refused", dependency="catalogue-listener")),
        dict(kind="deployment", source="probe", config={"LISTENER_PORT": "4001"}),
        dict(kind="deployment", source="target", config={"EXPECTED_PORT": "4000"}),
    ]
    for row in rows:
        row.update(service=proof.SERVICE, deployed_sha=proof.BASE, evidence_id=str(uuid4()))
    finding = dict(service=proof.SERVICE, supporting_ids=[e["evidence_id"] for e in rows], conflicting_ids=[])
    return dict(incident_id=key, service=proof.SERVICE, environment="staging", problem="request_failed",
                evidence=rows, report=dict(incident_id=key, findings=[finding]), review=None, plans=[])


@pytest.fixture
def records():
    first, repeat = incident(), incident()
    solution_id = str(uuid4())
    reads = [
        dict(evidence_id=str(uuid4()), service=proof.SERVICE, deployed_sha=proof.HEAD, kind="request",
             source="probe", healthy=True, probe=dict(check="call_ok"), observed_at=f"2026-01-01T09:00:{s}Z")
        for s in (10, 20)
    ]
    first["evidence"].extend(reads)
    ids = [e["evidence_id"] for e in reads]
    change = dict(incident_id=first["incident_id"], plan_id=str(uuid4()), base_revision=proof.BASE,
                  change=proof.FIX, service=proof.SERVICE, environment="staging")
    plan = dict(**change, state="verified", applied_at="2026-01-01T09:00:00Z", proposed_by="one",
                approved_by="two", verification=dict(result="verified", evidence_ids=ids))
    first.update(status="closed", review=dict(decision="accept"), plans=[plan],
                 analysis=dict(memory="miss", decision_source="model", model_requests=1))
    first["report"].update(model="gemini-test", usage=dict(requests=1, status="explained",
                                                          model="gemini-test", provider="google"))
    solution = dict(**change, verification_ids=ids, evidence_ids=first["report"]["findings"][0]["supporting_ids"],
                    resolution_id=solution_id, withdrawn_at=None, times_matched=1, verified_at="2026-01-01T09:00:21Z")
    repeat.update(opened_at="2026-01-01T09:33:00Z", analysis=dict(
        memory="hit", decision_source="memory", resolution_id=solution_id,
        previous_incident_id=first["incident_id"], model_requests=0))
    repeat["report"].update(model=None, proposed_change=proof.FIX,
                            usage=dict(requests=0, status="skipped_verified_recurrence"))
    return first, solution, repeat


def test_timeout_is_not_an_accepted_answer(records):
    first, _, _ = records
    first["analysis"]["decision_source"] = "rules"
    first["report"]["model"] = None
    first["report"]["usage"]["status"] = "timeout"
    failures = [label for label, ok in proof.checks(*records).items() if not ok]
    assert len(failures) == 1 and "Gemini" in failures[0]


@pytest.mark.parametrize("field,value", [
    ("model_requests", None), ("model_requests", 1), ("model_requests", False),
    ("previous_incident_id", "other"), ("resolution_id", "other"), ("memory", "miss"),
])
def test_rejects_unproven_reuse(records, field, value):
    records[2]["analysis"][field] = value
    assert not all(proof.checks(*records).values())


@pytest.mark.parametrize("problem", ["same reviewer", "one read", "withdrawn", "old evidence",
                                     "conflicting usage", "missing usage", "old approval", "plan"])
def test_rejects_inconsistent_records(records, problem):
    first, solution, repeat = records
    if problem == "same reviewer":
        first["plans"][0]["approved_by"] = "one"
    elif problem == "one read":
        first["evidence"].pop()
    elif problem == "withdrawn":
        solution["withdrawn_at"] = "2026-01-01T09:22:00Z"
    elif problem == "old evidence":
        repeat["evidence"] = first["evidence"]
        repeat["report"]["findings"] = first["report"]["findings"]
    elif problem == "conflicting usage":
        repeat["report"]["usage"]["requests"] = 1
    elif problem == "missing usage":
        repeat["report"]["usage"] = None
    elif problem == "old approval":
        repeat["review"] = first["review"]
    else:
        repeat["plans"] = first["plans"]
    assert not all(proof.checks(*records).values())


def test_only_three_local_gets(records, monkeypatch, capsys):
    first, solution, repeat = records
    paths = {"/api/v2/incidents/" + first["incident_id"]: first,
             "/api/v2/resolutions/" + solution["resolution_id"]: solution,
             "/api/v2/incidents/" + repeat["incident_id"]: repeat}

    def send(_, request):
        assert request.method == "GET" and request.url.host == "127.0.0.1"
        return httpx.Response(200, json=paths.pop(request.url.path))

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", send)
    monkeypatch.setenv("EXHIBIT_REVIEWER_CODE", "private-example")
    monkeypatch.setattr("sys.argv", ["proof", "--first", first["incident_id"], "--repeat",
                                    repeat["incident_id"], "--resolution", solution["resolution_id"]])
    assert proof.main() == 0 and not paths
    assert "private-example" not in capsys.readouterr().out
