"""Exhibit's client and routes against Member 4's CustomWorks executor and monitor (integration/hybrid).

Its executor answers over HTTP on this machine. Only the Docker project and the GitHub check are replaced.
"""

from __future__ import annotations

import secrets
import socket
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest
import yaml
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat
from fastapi import HTTPException

from app.v2 import base, executor, incidents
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


def test_a_refused_catalogue_is_repaired_without_any_order(monkeypatch):
    """Member 4's readings alone, without the synthetic order that its lab sends as well."""
    monkeypatch.setattr(incidents, "SETTLE", timedelta(0))
    project = Project()
    with cw_lab.isolated(project, lambda: True) as (call, source, reviewer, work, _):
        for _ in range(2):
            evidence = cw_lab.publish(call, source, project("read"), event=False)
        found, = call("/incidents")["items"]
        assert (found["service"], found["workflow"], call("/transactions")["total"]) == (SERVICE, None, 0)
        path = f"/incidents/{found['incident_id']}"
        assert work["v2-investigations"]() == 1
        seen = call(path)
        assert (seen["investigation"]["status"], seen["report"]["findings"]) == ("done", []) and seen["report"]["gaps"]
        reason = "4000 is refused and 4001 serves the product"
        call(f"{path}/review", {"decision": "correct", "reason": reason,
                                "cause": {"service": SERVICE, "summary": reason, "evidence_ids": [evidence]}})
        plan = call(f"{path}/plans", {"service": SERVICE, "base_revision": BASE, "change": FIX, "evidence_ids": [evidence],
                                      "reason": reason})
        route, digest = f"/plans/{plan['plan_id']}", {"plan_digest": plan["plan_digest"]}
        assert call(f"{route}/review", {**digest, "decision": "approve", "reason": reason}, reviewer)["state"] == "approved"
        assert (call(f"{route}/execute", digest)["state"], project.repairs) == ("applied", 1)
        for _ in range(2):
            cw_lab.publish(call, source, project("read"), event=False)
        work["v2-changes"]()
        assert call(route)["state"] == "verified"
        closed = call(f"{path}/close", {"reason": "The catalogue answers on 4000"})
        assert (closed["status"], closed["service_state"], closed["transactions"]) == ("closed", "healthy", [])
