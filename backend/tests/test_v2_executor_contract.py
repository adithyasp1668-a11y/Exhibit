"""What an executor has to do, checked with Exhibit's own client and signature.

Without a setting the checks run against the strict stand-in below. For Member 4's real executor, in a disposable
environment that nobody else uses, run them from backend/ like this:

    EXHIBIT_V2_EXECUTOR_CHECK=check.yaml python -m pytest tests/test_v2_executor_contract.py -q

check.yaml names one change that is really possible there. The last check applies it once.

    url: http://127.0.0.1:8770
    token_env: EXHIBIT_V2_EXECUTOR_TOKEN     # the variable with the executor's token
    workspace: lab
    environment: customworks
    service: customworks-api
    base_revision: 72d248b434734420a1c0be85112a625a8c1aab4a
    change: {type: set_config, key: PORT, from_value: "4001", to_value: "4000"}

APPROVAL_SIGNING_KEY_FILE has to name the private key whose public key the executor has.
"""

from __future__ import annotations

import base64
import json
import os
import time
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
import yaml
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat
from fastapi import HTTPException

from app.v2 import base, executor
from app.v2.contract import SetConfig
from app.v2.plans import Plans
from app.v2.policy import Policy
from v2_lab import EXECUTOR, FIX, NEW, OLD

REAL = os.getenv("EXHIBIT_V2_EXECUTOR_CHECK", "")
STAND_IN = {"url": "http://127.0.0.1:8770", "token_env": "EXHIBIT_V2_EXECUTOR_TOKEN", "workspace": "acme",
            "environment": "staging", "service": "catalog", "base_revision": OLD, "change": FIX}
ORDER = ("plan_id", "workspace", "environment", "service", "base_revision", "change")


def pem(key):
    return key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())


class StandIn:
    """Keeps every rule of docs/contracts/v2.md. Tests only: it changes nothing but its own counter."""

    def __init__(self, public) -> None:
        self.public, self.tested, self.done, self.changes = public, {}, {}, 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.headers.get("Authorization") != f"Bearer {EXECUTOR}":
            return httpx.Response(401)
        if request.method == "GET":
            known = self.done.get(request.url.path.rsplit("/", 1)[1])
            return httpx.Response(200, json=known["answer"]) if known else httpx.Response(404)
        body = json.loads(request.content)
        asked = {key: body[key] for key in ORDER}
        if any(body[key] != STAND_IN[key] for key in ORDER[1:]):
            return httpx.Response(409)
        if request.url.path == "/v2/preview":
            ref = str(uuid4())
            self.tested[ref] = asked
            return httpx.Response(200, json={"plan_id": body["plan_id"], "base_revision": body["base_revision"], "preview_ref": ref,
                                             "tests": [{"name": "request", "ok": True, "detail": ""}], "rollback": "Set it back."})
        signed = dict(body)
        try:
            self.public.verify(base64.b64decode(signed.pop("approval_assertion")), base.canonical(signed).encode())
        except (InvalidSignature, ValueError):
            return httpx.Response(403)
        known = self.done.get(body["plan_id"])
        if known:
            return httpx.Response(200, json=known["answer"]) if known["signed"] == signed else httpx.Response(409)
        if self.tested.get(body["preview_ref"]) != asked or body["expires_at"] <= base.now().isoformat():
            return httpx.Response(409)
        self.changes += 1
        self.done[body["plan_id"]] = {"signed": signed, "answer": {"plan_id": body["plan_id"], "state": "applied"}}
        return httpx.Response(202, json=self.done[body["plan_id"]]["answer"])


class Target:
    """One change, tested once by the executor, and a way to sign variants of it."""

    def __init__(self, monkeypatch, folder: Path) -> None:
        self.stand_in = None
        given = yaml.safe_load(Path(REAL).read_text(encoding="utf-8")) if REAL else STAND_IN
        if not REAL:
            key = Ed25519PrivateKey.generate()
            (folder / "key.pem").write_bytes(pem(key))
            monkeypatch.setenv("APPROVAL_SIGNING_KEY_FILE", str(folder / "key.pem"))
            monkeypatch.setenv("EXHIBIT_V2_EXECUTOR_TOKEN", EXECUTOR)
            self.stand_in = StandIn(key.public_key())
            monkeypatch.setattr(executor, "transport", httpx.MockTransport(self.stand_in))
        self.policy = Policy.model_validate({
            "workspace": given["workspace"], "environment": given["environment"], "mode": "controlled",
            "services": [given["service"]], "changes": [given["change"]["type"]],
            "executor": {"url": given["url"], "token_env": given["token_env"]}})
        self.plan = {"plan_id": str(uuid4()), **{key: given[key] for key in ORDER[1:]}}
        self.tested = executor.preview(self.policy, self.plan)

    def signed(self, **changes):
        at = base.now()
        doc = {**self.plan, "preview_ref": self.tested.preview_ref, "policy_revision": self.policy.revision,
               "expires_at": (at + timedelta(minutes=10)).isoformat(), **changes}
        return Plans._sign({**doc, "digest": base.digest(doc)}, "contract-check", at.isoformat())

    def lookup(self):
        return executor.lookup(self.policy, self.plan["plan_id"])


@pytest.fixture(scope="module")
def target(tmp_path_factory):
    with pytest.MonkeyPatch.context() as monkeypatch:
        yield Target(monkeypatch, tmp_path_factory.mktemp("executor"))


def other_change(change):
    return {**change, "to_value": "1"} if change["type"] == "set_config" else {**change, "revision": "f" * 40}


def test_a_test_run_changes_nothing(target):
    assert target.tested.tests and all(test.ok for test in target.tested.tests)
    assert target.lookup() is None


def test_a_wrong_credential_is_refused(target, monkeypatch):
    signed = target.signed()
    monkeypatch.setenv(target.policy.executor.token_env, "not-the-token-of-this-executor-000")
    with pytest.raises(HTTPException, match="refused to test"):
        executor.preview(target.policy, target.plan)
    assert executor.execute(target.policy, signed).state == "refused"


@pytest.mark.parametrize("wrong", ["altered", "unsigned", "other key", "expired", "environment", "workspace", "service",
                                   "base_revision", "change", "preview_ref"])
def test_what_was_not_approved_and_tested_is_refused(target, monkeypatch, tmp_path, wrong):
    if wrong == "altered":
        sent = {**target.signed(), "change": other_change(target.plan["change"])}
    elif wrong == "unsigned":
        sent = {**target.signed(), "approval_assertion": ""}
    elif wrong == "other key":
        (tmp_path / "other.pem").write_bytes(pem(Ed25519PrivateKey.generate()))
        with monkeypatch.context() as other:
            other.setenv("APPROVAL_SIGNING_KEY_FILE", str(tmp_path / "other.pem"))
            sent = target.signed()
    else:  # properly signed, but not what the executor tested or may touch
        sent = target.signed(**{
            "expired": {"expires_at": (base.now() - timedelta(minutes=1)).isoformat()},
            "environment": {"environment": "elsewhere"}, "workspace": {"workspace": "elsewhere"}, "service": {"service": "elsewhere"},
            "base_revision": {"base_revision": NEW}, "change": {"change": other_change(target.plan["change"])},
            "preview_ref": {"preview_ref": str(uuid4())}}[wrong])
    answer = executor.execute(target.policy, sent)
    assert answer.state == "refused", answer.detail
    assert target.lookup() is None


def test_an_approved_change_is_applied_once(target):
    signed = target.signed()
    assert executor.execute(target.policy, signed).state in ("applied", "in_progress")
    until = time.monotonic() + 60
    while target.lookup().state == "in_progress" and time.monotonic() < until:
        time.sleep(2)
    assert target.lookup().state == "applied"
    # A repeat must answer what happened. A refusal would tell Exhibit that nothing was changed.
    assert executor.execute(target.policy, signed).state == "applied"
    assert executor.execute(target.policy, target.signed(change=other_change(target.plan["change"]))).state == "refused"
    assert target.lookup().state == "applied"
    if target.stand_in:
        assert target.stand_in.changes == 1


def test_the_changes_of_member_4s_exercises_fit_the_contract(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]))
    rollout = pytest.importorskip("integration.hybrid.rollout")
    for key, wrong, right in ((rollout.KEY, f"{rollout.HOST}:3551", f"{rollout.HOST}:3550"), ("PORT", "4001", "4000")):
        assert SetConfig(type="set_config", key=key, from_value=wrong, to_value=right).to_value == right
