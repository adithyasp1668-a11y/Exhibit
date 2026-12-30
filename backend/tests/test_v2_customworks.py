"""Exhibit's client and routes against Member 4's CustomWorks executor and monitor (integration/hybrid).

Its executor answers over HTTP on this machine. Only the Docker project and the GitHub check are replaced.
"""

from __future__ import annotations

import importlib.util
import os
import secrets
import socket
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
import yaml
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat
from dotenv import dotenv_values
from fastapi import HTTPException

from app.v2 import base, executor, incidents
from intelligence import quota
from v2_investigation import explain
from app.v2.plans import Plans
from app.v2.policy import Policy

ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(ROOT))
cw_lab = pytest.importorskip("integration.hybrid.cw_lab")
cw_executor = pytest.importorskip("integration.hybrid.cw_executor")
BASE, HEAD, FIX, SERVICE, ORDER = (getattr(cw_executor, name) for name in ("BASE", "HEAD", "FIX", "SERVICE", "ORDER"))


class Project:
    """Answers like Member 4's Docker worker, and counts the repairs."""

    def __init__(self) -> None:
        self.repairs, self.ci, self.lost = 0, True, False

    def __call__(self, verb):
        self.repairs += verb.startswith("repair ")
        if self.lost and verb.startswith("repair "):
            raise TimeoutError
        fixed = bool(self.repairs)
        return dict(trace=uuid4().hex, port="4000" if fixed else "4001", healthy=fixed, sha=HEAD if fixed else BASE, duration=10)


def pem(key):
    return key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())


class Target:
    """One change that the executor has tested, and a way to sign variants of it."""

    def __init__(self, policy, project) -> None:
        self.policy, self.project = policy, project
        self.plan = {**ORDER, "plan_id": str(uuid4())}
        self.tested = executor.preview(policy, self.plan)

    def signed(self, **changes):
        at = base.now()
        doc = {**self.plan, "preview_ref": self.tested.preview_ref, "policy_revision": self.policy.revision,
               "expires_at": (at + timedelta(minutes=10)).isoformat(), **changes}
        return Plans._sign({**doc, "digest": base.digest(doc)}, "reviewer", at.isoformat())

    def send(self, signed):
        return executor.execute(self.policy, signed).state

    def recorded(self):
        found = executor.lookup(self.policy, self.plan["plan_id"])
        return found and found.state


@pytest.fixture
def target(monkeypatch, tmp_path):
    key, token, project = Ed25519PrivateKey.generate(), secrets.token_hex(32), Project()
    (tmp_path / "key.pem").write_bytes(pem(key))
    monkeypatch.setenv("APPROVAL_SIGNING_KEY_FILE", str(tmp_path / "key.pem"))
    monkeypatch.setenv("EXHIBIT_V2_EXECUTOR_TOKEN", token)
    entry, = yaml.safe_load((ROOT / "integration" / "hybrid" / "customworks-policy.yaml").read_text(encoding="utf-8"))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        entry["executor"]["url"] = f"http://127.0.0.1:{sock.getsockname()[1]}"
        policy = Policy.model_validate(entry)
        app = cw_executor.executor(token, key.public_key(), policy.revision, tmp_path / "journal.sqlite", project, lambda: project.ci)
        with cw_lab.serve(app, sock):
            yield Target(policy, project)


def test_a_test_run_changes_nothing(target):
    assert target.tested.tests and all(test.ok for test in target.tested.tests)
    assert (target.recorded(), target.project.repairs) == (None, 0)


def test_a_wrong_credential_is_refused(target, monkeypatch):
    signed = target.signed()
    monkeypatch.setenv("EXHIBIT_V2_EXECUTOR_TOKEN", secrets.token_hex(32))
    with pytest.raises(HTTPException) as refused:
        executor.preview(target.policy, target.plan)
    assert (refused.value.status_code, target.send(signed), target.project.repairs) == (409, "refused", 0)


@pytest.mark.parametrize("wrong", ["altered", "unsigned", "other key", "expired", "environment", "workspace", "service",
                                   "base_revision", "change", "preview_ref", "policy_revision"])
def test_what_was_not_approved_and_tested_is_refused(target, monkeypatch, tmp_path, wrong):
    if wrong == "altered":
        sent = {**target.signed(), "plan_digest": "f" * 64}
    elif wrong == "unsigned":
        sent = {**target.signed(), "approval_assertion": ""}
    elif wrong == "other key":
        (tmp_path / "other.pem").write_bytes(pem(Ed25519PrivateKey.generate()))
        monkeypatch.setenv("APPROVAL_SIGNING_KEY_FILE", str(tmp_path / "other.pem"))
        sent = target.signed()
    elif wrong == "expired":
        sent = target.signed(expires_at=(base.now() - timedelta(minutes=1)).isoformat())
    else:  # properly signed, but not what the executor tested or may touch
        sent = target.signed(**{wrong: {**FIX, "to_value": "80"} if wrong == "change" else "a" * 40})
    assert (target.send(sent), target.recorded(), target.project.repairs) == ("refused", None, 0)


def test_a_check_that_fails_after_the_approval_stops_it(target):
    signed = target.signed()
    target.project.ci = False
    assert (target.send(signed), target.recorded(), target.project.repairs) == ("refused", None, 0)


def test_simultaneous_deliveries_are_applied_once(target):
    signed = target.signed()
    with ThreadPoolExecutor(6) as pool:  # Exhibit sends once. A network may still deliver it twice
        assert set(pool.map(lambda _: target.send(signed), range(6))) == {"applied"}
    assert (target.recorded(), target.project.repairs) == ("applied", 1)
    assert target.send(target.signed(expires_at=(base.now() + timedelta(minutes=5)).isoformat())) == "refused"


def test_a_lost_repair_stays_unknown_and_is_not_repeated(target):
    target.project.lost = True
    signed = target.signed()
    assert [target.send(signed), target.send(signed), target.recorded()] == ["unknown"] * 3
    assert target.project.repairs == 1


@pytest.fixture
def lab(monkeypatch):
    """The V2 routes with the settings of the rehearsal: Member 3's plugin and the two bound sources."""
    monkeypatch.setattr(incidents, "SETTLE", timedelta(0))
    project = Project()
    with cw_lab.isolated(project, lambda: True) as (call, sources, reviewer, work, _):
        def investigated():
            found, = call("/incidents")["items"]
            assert work["v2-investigations"]() == 1
            return call(f"/incidents/{found['incident_id']}")
        yield SimpleNamespace(call=call, sources=sources, reviewer=reviewer, work=work, project=project,
                              read=lambda: cw_lab.publish(call, sources, project("read")), investigated=investigated)


@pytest.fixture(params=["gemini off", "gemini fails"])
def gemini(request, lab, monkeypatch, tmp_path):
    """No provider is ever contacted. A failing one is asked once and must not stand in anybody's way."""
    asked = []

    async def fails(*_):
        asked.append(1)
        raise RuntimeError("the provider is down")

    monkeypatch.setattr(explain, "generate", fails)
    monkeypatch.setattr(quota, "DB", tmp_path / "quota.sqlite3")
    settings = {} if request.param == "gemini off" else {
        "EXHIBIT_V2_GEMINI_SCOPE": "customworks/staging", "EXHIBIT_V2_GEMINI_MODEL": "gemini-test", "GOOGLE_API_KEY": "fixture"}
    if settings:
        quota.configure(10, 100)
    with patch.dict(os.environ, settings):
        yield
    assert len(asked) == bool(settings)


def test_a_refused_catalogue_is_repaired_without_any_order(lab, gemini):
    call, project = lab.call, lab.project
    lab.read()
    assert call("/incidents")["items"] == []  # one lost answer is no outage
    evidence = lab.read()
    seen = lab.investigated()
    assert (seen["service"], seen["workflow"], call("/transactions")["total"]) == (SERVICE, None, 0)
    finding, = seen["report"]["findings"]
    assert (finding["service"], finding["conflicting_ids"], seen["report"]["model"]) == (SERVICE, [], None)
    assert evidence in finding["supporting_ids"] and len(finding["supporting_ids"]) == 3
    assert "Business impact unknown." in seen["report"]["gaps"] and any("Local rules" in gap for gap in seen["report"]["gaps"])
    path, reason = f"/incidents/{seen['incident_id']}", "4000 is refused and 4001 serves the product"
    call(f"{path}/review", {"decision": "accept", "reason": reason})
    plan = call(f"{path}/plans", {"service": SERVICE, "base_revision": BASE, "change": FIX,
                                  "evidence_ids": finding["supporting_ids"], "reason": reason})
    route, digest = f"/plans/{plan['plan_id']}", {"plan_digest": plan["plan_digest"]}
    with pytest.raises(RuntimeError, match="HTTP 403"):
        call(f"{route}/review", {**digest, "decision": "approve", "reason": reason})  # by the person who proposed it
    assert call(f"{route}/review", {**digest, "decision": "approve", "reason": reason}, lab.reviewer)["state"] == "approved"
    assert project.repairs == 0  # approving sends nothing
    assert [call(f"{route}/execute", digest)["state"] for _ in range(2)] == ["applied"] * 2 and project.repairs == 1
    lab.read()
    assert call(f"{route}/verify", {})["state"] == "applied"  # one good answer proves nothing
    lab.read()
    lab.work["v2-changes"]()
    assert call(route)["state"] == "verified"
    closed = call(f"{path}/close", {"reason": "The catalogue answers on 4000"})
    assert (closed["status"], closed["service_state"], closed["transactions"]) == ("closed", "healthy", [])


def test_a_real_order_that_failed_joins_the_same_finding(lab):
    cw_lab.publish(lab.call, lab.sources, lab.project("read"), event=True)
    lab.read()
    seen = lab.investigated()
    assert (seen["workflow"], len(seen["transactions"]), len(seen["report"]["findings"])) == ("synthetic-catalogue", 1, 1)


@pytest.mark.parametrize("wrong", ["one credential", "no health target", "targets disagree", "unbound"])
def test_no_port_is_compared_without_both_sources(lab, monkeypatch, wrong):
    unbound = {"EXHIBIT_V2_PORT_BINDING": ""} if wrong == "unbound" else {}
    probe, target = lab.sources
    if wrong == "one credential":
        lab.sources = (probe, probe)
    for number in range(2):
        if wrong == "targets disagree":
            monkeypatch.setattr(cw_lab, "HEALTH_TARGET", "4000" if number else "4002")
        call = lab.call if wrong != "no health target" else (
            lambda path, body, who: None if who == target else lab.call(path, body, who))
        cw_lab.publish(call, lab.sources, lab.project("read"))
    with patch.dict(os.environ, unbound):
        report = lab.investigated()["report"]
    assert report["findings"] == [] and report["gaps"]


def test_the_example_settings_are_those_of_the_rehearsal():
    example = dotenv_values(ROOT / "integration" / "hybrid" / "staging.env.example")
    assert example["EXHIBIT_V2_PORT_BINDING"] == cw_lab.PORT_BINDING and example["EXHIBIT_V2_INVESTIGATOR"] == cw_lab.INVESTIGATOR


def test_member_3s_memory_repeats_a_verified_repair_without_a_model(monkeypatch, tmp_path):
    """The real investigator and the whole path. Runs once Member 3's memory is merged."""
    if not importlib.util.find_spec("v2_investigation.memory"):
        pytest.skip("v2_investigation.memory is not merged yet")
    asked = []

    async def fails(*_):
        asked.append(1)
        raise RuntimeError("the provider is down")

    monkeypatch.setattr(explain, "generate", fails)
    monkeypatch.setattr(quota, "DB", tmp_path / "quota.sqlite3")
    quota.configure(10, 100)
    monkeypatch.setattr(incidents, "SETTLE", timedelta(0))
    now, ahead = base.now, [timedelta()]
    monkeypatch.setattr(base, "now", lambda: now() + ahead[0])
    monkeypatch.setattr(cw_lab, "datetime", SimpleNamespace(now=lambda zone: base.now()))
    monkeypatch.setenv("EXHIBIT_V2_MEMORY", "v2_investigation.memory")
    project = Project()
    with cw_lab.isolated(project, lambda: True) as (call, sources, reviewer, work, _):
        os.environ.update(EXHIBIT_V2_GEMINI_SCOPE="customworks/staging", EXHIBIT_V2_GEMINI_MODEL="gemini-test", GOOGLE_API_KEY="fixture")

        def failure():
            for _ in range(2):
                cw_lab.publish(call, sources, project("read"))
            incident = next(item for item in call("/incidents")["items"] if item["status"] == "open")
            assert work["v2-investigations"]() == 1
            return call(f"/incidents/{incident['incident_id']}")

        first = failure()
        assert first["analysis"]["memory"] == "miss" and len(asked) == 1
        path, reason = f"/incidents/{first['incident_id']}", "4000 is refused and 4001 serves the product"
        call(f"{path}/review", {"decision": "accept", "reason": reason})
        plan = call(f"{path}/plans", {"service": SERVICE, "base_revision": BASE, "change": FIX,
                                      "evidence_ids": first["report"]["findings"][0]["supporting_ids"], "reason": reason})
        route, digest = f"/plans/{plan['plan_id']}", {"plan_digest": plan["plan_digest"]}
        call(f"{route}/review", {**digest, "decision": "approve", "reason": reason}, reviewer)
        call(f"{route}/execute", digest)
        for _ in range(2):
            cw_lab.publish(call, sources, project("read"))
        assert call(f"{route}/verify", {})["state"] == "verified"
        call(f"{path}/close", {"reason": "The catalogue answers on 4000"})
        known, = call("/resolutions")["items"]
        assert known["prevention"][0]["expected"] == "4000"

        project.repairs, ahead[0] = 0, timedelta(minutes=31)  # it breaks again, later than any evidence of the first time
        second = failure()
        assert len(asked) == 1  # not asked again
        assert second["analysis"]["memory"] == "hit" and second["analysis"]["model_requests"] == 0
        assert second["analysis"]["previous_incident_id"] == first["incident_id"]
        assert second["report"]["proposed_change"]["to_value"] == "4000" and second["plans"] == [] and project.repairs == 0
