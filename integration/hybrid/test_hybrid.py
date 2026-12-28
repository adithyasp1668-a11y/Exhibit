from datetime import datetime, timezone
import json

import httpx
import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from integration.hybrid import doctor, rollout
from integration.hybrid.__main__ import cycle, manifest, origin


@pytest.mark.parametrize("url", ["http://example.com", "https://me:password@example.com",
                                "https://example.com/?secret=1", "https://example.com/path"])
def test_strict_destination(url):
    with pytest.raises(ValueError):
        origin(url, remote=True)


def test_manifest_never_includes_token(monkeypatch):
    monkeypatch.setenv("EXHIBIT_ENVIRONMENT", "shop")
    monkeypatch.setenv("EXHIBIT_SERVICES", "catalogue")
    monkeypatch.setenv("EXHIBIT_V2_TOKEN", "secretvalue"*4)
    monkeypatch.setenv("EXHIBIT_URL", "https://control.test")
    monkeypatch.setenv("PROMETHEUS_URL", "http://localhost:9090")
    assert "secretvalue" not in json.dumps(manifest())


def test_unavailable_exports_only_explicit_nulls():
    def receive(request):
        data = json.loads(request.content)
        assert request.url.path == "/api/v2/service-snapshots"
        assert set(data) == {"sampled_at", "services"}
        assert data["services"] == [dict(service="catalogue", unavailable=True,
                                          requests_per_second=None, error_percent=None, p95_ms=None)]
        return httpx.Response(202, json={"stored": True})

    with httpx.Client(base_url="http://prom", transport=httpx.MockTransport(
            lambda _: httpx.Response(403, text="private response"))) as prom, \
            httpx.Client(base_url="https://app", transport=httpx.MockTransport(receive)) as dest:
        report = cycle({"services": ["catalogue"], "environment": "lab"}, prom, dest)
        assert report["stored"] and not report["ok"]
        assert "private response" not in json.dumps(report)


def test_minimal_evidence():
    at = datetime.now(timezone.utc)

    def source(request):
        q = request.url.params["query"]
        value = at.timestamp() if "timestamp" in q else 1
        return httpx.Response(200, json={"status": "success", "data": {
            "result": [{"metric": {"email": "private@example.org"}, "value": [0, str(value)]}]}})

    with httpx.Client(base_url="https://source", transport=httpx.MockTransport(source)) as client:
        report = doctor.observation(client, "frontend", at)
        assert report["freshness"] == "fresh"
        assert "private" not in json.dumps(report)
        assert report["deployed_sha"] is None
        with pytest.raises(ValueError):
            doctor.observation(client, 'frontend"}', at)


@pytest.mark.parametrize("code,values,expected", [
    (403, [], "denied"), (500, [], "unavailable"), (200, [], "missing"),
    (200, [80], "stale"), (200, [-10], "stale"), (200, [1, 2], "unavailable"),
])
def test_no_measurement_when_untrusted(code, values, expected):
    at = datetime.now(timezone.utc)
    rows = [{"value": [0, at.timestamp() - age]} for age in values]
    with httpx.Client(base_url="https://source", transport=httpx.MockTransport(
            lambda _: httpx.Response(code, json={"status": "success", "data": {"result": rows}}))) as client:
        report = doctor.observation(client, "frontend", at)
        assert report["freshness"] == expected
        assert "observation" not in report


def test_only_original_plan_can_run_once():
    key = Ed25519PrivateKey.generate()
    base = {"generation": 2, "current": "incorrect"}
    plan = rollout.plan_for(base, "correct", 0)
    signature = key.sign(rollout.canonical(plan))
    used = set()

    def validate(candidate=plan, target=base, now=5, endpoints=("correct", "incorrect")):
        rollout.validate(candidate, signature, key.public_key(), target, endpoints, used, now)

    with pytest.raises(InvalidSignature):
        validate(candidate=dict(plan, desired="other"))
    with pytest.raises(RuntimeError):
        validate(target=dict(base, generation=3))
    with pytest.raises(RuntimeError):
        validate(now=120)
    with pytest.raises(RuntimeError):
        validate(endpoints=("drift", "incorrect"))
    assert not used
    validate()
    with pytest.raises(RuntimeError):
        validate()


def test_refuse_outside_temporary_target():
    with pytest.raises(RuntimeError):
        rollout.state("boutique", {"metadata": {}})


def test_unhealthy_baseline_stops_and_cleans_up(monkeypatch):
    calls = []

    def fake_api(ns, action, *args, **kwargs):
        calls.append(action)
        return {"metadata": {"uid": "test", "labels": {rollout.LABEL: ns}}}

    monkeypatch.setattr(rollout, "api", fake_api)
    monkeypatch.setattr(rollout, "manifest", lambda *_: {})
    monkeypatch.setattr(rollout, "endpoint", lambda: ("correct", "incorrect"))
    monkeypatch.setattr(rollout, "state", lambda *_: {})
    monkeypatch.setattr(rollout, "verify", lambda *_: (500, 0))
    monkeypatch.setattr("builtins.input", lambda: "APPROVE ISOLATED PORT TEST")

    def command(cmd, **kwargs):
        calls.append(cmd[len(rollout.K)])
        return rollout.subprocess.CompletedProcess(cmd, 0, stdout=b"")

    monkeypatch.setattr(rollout.subprocess, "run", command)
    with pytest.raises(RuntimeError, match="Baseline"):
        rollout.run()
    assert calls == ["create", "create", "get", "delete", "get"]
