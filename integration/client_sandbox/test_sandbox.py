from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from integration.client_sandbox import checkout, storefront
from integration.hybrid.check_api import isolated_api
from integration.hybrid import staging


@pytest.mark.parametrize("scenario", checkout.SCENARIOS)
def test_reconcile_after_evidence_with_no_second_capture(scenario):
    observed = []

    def allow(before):
        observed.append((before["payments"], before["orders"], before["events"][-1]["status"]))
        return True

    result = checkout.run(scenario, approved=True, reconcile=allow)
    expected = {checkout.FAIL: (1, 0, "rejected"), checkout.SLOW: (1, 0, "timed_out"),
                checkout.DOUBLE: (1, 1, "succeeded")}
    assert observed == [expected[scenario]]
    assert "Verified 1 payment, 1 order, no new charge" in result["recovery"]
    assert result["attempts"] == (2 if scenario == checkout.DOUBLE else 1)


def test_cancelled_checkout_keeps_failure():
    result = checkout.run(checkout.FAIL, approved=True, reconcile=lambda _: False)
    assert result["recovery"].startswith("Cancelled") and result["orders"] == 0


@pytest.mark.parametrize("scenario,attempts,orders,status,incidents", [
    (checkout.FAIL, 1, 0, "rejected", 1),
    (checkout.DOUBLE, 2, 1, "succeeded", 0),
    (checkout.SLOW, 1, 0, "timed_out", 1),
])
def test_checkout_to_actual_v2(scenario, attempts, orders, status, incidents):
    result = checkout.run(scenario, approved=True)
    assert result["attempts"] == attempts
    assert result["payments"] == 1
    assert result["orders"] == orders
    assert result["events"][-1]["status"] == status
    assert scenario not in str(result["events"])
    with isolated_api() as (client, source, reader, _):
        from app.v2.contract import load_workflows
        client.app.state.v2.import_workflows(load_workflows(Path(__file__).parent / "workflows"))
        client.base_url = "http://127.0.0.1:18200"
        for _ in range(2):
            checkout.publish(client, source, result)
        headers = {"Authorization": "Bearer " + reader}
        assert len(client.get("/api/v2/incidents", headers=headers).json()["items"]) == incidents
        assert len(client.get("/api/v2/transactions", headers=headers).json()["items"]) == 1


def test_fail_closed():
    with pytest.raises(RuntimeError):
        checkout.run(checkout.DOUBLE)
    with pytest.raises(RuntimeError):
        checkout.run("unsupported", approved=True)
    with httpx.Client(base_url="https://example.invalid") as client, pytest.raises(RuntimeError):
        checkout.publish(client, "", {})


def test_guard_before_docker(monkeypatch):
    monkeypatch.setattr(staging, "invoke", lambda *args: pytest.fail("Docker reached"))
    staging.validate_candidate(staging.manifest(4000))
    with pytest.raises(RuntimeError, match="Blocked"):
        staging.deploy([], "0"*40, staging.manifest(4001))


def test_shop_is_read_only():
    with TestClient(storefront.create(lambda verb: {"ok": False})) as client:
        assert client.get("/").status_code == 200
        assert client.get("/catalogue").status_code == 503
        assert client.post("/catalogue").status_code == 405
        assert client.post("/repair").status_code == 404
