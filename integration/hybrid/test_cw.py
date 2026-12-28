import base64
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

from integration.hybrid import cw_lab
from integration.hybrid.cw_executor import executor, canonical, ORDER, BASE, HEAD


class FakeProject:
    def __init__(self):
        self.repairs = 0

    def __call__(self, verb):
        self.repairs += verb.startswith("repair ")
        ok = bool(self.repairs)
        return dict(trace=uuid4().hex, port="4000" if ok else "4001", healthy=ok, sha=HEAD if ok else BASE, duration=10)


def test_monitor_one_incident_across_polls_without_any_order(monkeypatch):
    from app.v2 import incidents
    from integration.hybrid.cw_connect import monitor
    monkeypatch.setattr(incidents, "SETTLE", timedelta(0))
    worker = FakeProject()
    samples = []

    def pause(_):
        samples.append(1)
        if len(samples) == 5:
            raise StopIteration

    with cw_lab.isolated(worker, lambda: True) as (call, sources, _, work, client):
        with pytest.raises(StopIteration):
            monitor(client, sources, worker, 1, pause=pause)
        assert work["v2-investigations"]() == 1
        cases = call("/incidents")["items"]
        assert len(cases) == 1
        seen = call("/incidents/" + cases[0]["incident_id"])
        assert (seen["service"], seen["workflow"], seen["transactions"]) == (cw_lab.SERVICE, None, [])
        assert call("/transactions")["total"] == 0
        finding, = seen["report"]["findings"]
        assert "4001 differs from intended port 4000" in finding["summary"] and seen["report"]["model"] is None
        assert {i.split(":")[1].split("-")[0] for i in finding["supporting_ids"]} == {"probe/read", "probe/running", "target/target"}
        assert len(call("/service-snapshots")["sources"]) == 1
        assert worker.repairs == 0


def test_backend_loopback(monkeypatch):
    from app.v2 import incidents
    monkeypatch.setattr(incidents, "SETTLE", timedelta(0))
    worker = FakeProject()
    cw_lab.exercise(worker, lambda: True, lambda _: None)
    assert worker.repairs == 1


def test_backend_is_checked_before_docker_starts(monkeypatch):
    from integration.hybrid.cw_connect import check_backend

    with cw_lab.isolated(FakeProject(), lambda: True) as (call, (probe, target), _, _, client):
        check_backend(client, dict(probe=probe, target=target))
        assert client.get("/api/v2/incidents").status_code == 401
        with pytest.raises(RuntimeError, match="source target. Its token is not in EXHIBIT_V2_SOURCES"):
            check_backend(client, dict(probe=probe, target="x"*40))
        assert call("/incidents")["items"] == []


@pytest.mark.parametrize("lost", [False, True])
def test_binding_and_replay(tmp_path, lost):
    key = Ed25519PrivateKey.generate()
    token = "t"*40
    project = FakeProject()
    ready = True

    def worker(verb):
        result = project(verb)
        if lost and verb.startswith("repair "):
            raise TimeoutError
        return result

    def client():
        return TestClient(executor(token, key.public_key(), "policy", tmp_path/"db", worker, lambda: ready))

    api = client()
    plan = dict(**ORDER, plan_id=str(uuid4()))
    assert api.post("/v2/preview", json=plan).status_code == 401
    headers = {"Authorization": "Bearer "+token}
    preview = api.post("/v2/preview", json=plan, headers=headers).json()
    now = datetime.now(timezone.utc)
    body = dict(**plan, preview_ref=preview["preview_ref"], kind="v2_change", approved_by=str(uuid4()),
                plan_digest="a"*64, policy_revision="policy", approved_at=now.isoformat(),
                expires_at=(now+timedelta(minutes=5)).isoformat())

    def sign(**changes):
        data = dict(body, **changes)
        return dict(data, approval_assertion=base64.b64encode(key.sign(canonical(data))).decode())

    def send(data):
        return api.post("/v2/execute", json=data, headers=headers)

    for invalid in (sign(service="other"), sign(environment="production"), sign(preview_ref="wrong"),
                    sign(policy_revision="old"), sign(expires_at=now.isoformat()),
                    dict(sign(), plan_digest="b"*64), sign(change=dict(plan["change"], to_value="80"))):
        assert send(invalid).status_code == 403
    ready = False
    assert send(sign()).status_code == 409
    assert project.repairs == 0
    ready = True
    expected = "unknown" if lost else "applied"
    assert send(sign()).json()["state"] == expected
    api = client()
    assert send(sign()).json()["state"] == expected
    assert api.get("/v2/operations/"+plan["plan_id"], headers=headers).json()["state"] == expected
    assert project.repairs == 1
