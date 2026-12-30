"""A V2 workspace for tests: sources, people, a policy file and a stand-in for Member 4's executor. Never used at runtime."""

from __future__ import annotations

import base64
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import yaml
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat
from fastapi.testclient import TestClient

from app.factory import create_app
from app.store import CaseStore
from app.v2 import base, executor

EXAMPLES = Path(__file__).resolve().parents[2] / "examples" / "v2"
SOURCES = {"billing": "a" * 32, "monitor": "m" * 32, "production": "p" * 32, "foreign": "g" * 32}
PEOPLE = {name: f"{name}-token-0123456789" for name in ("alice", "carol", "bob", "eve")}
EXECUTOR = "x" * 40
OLD, NEW = "a" * 40, "b" * 40
FIX = {"type": "set_config", "key": "DB_PORT", "from_value": "5433", "to_value": "5432"}


class Lab:
    def __init__(self, monkeypatch, folder: Path) -> None:
        self.monkeypatch, self.folder = monkeypatch, folder
        self.ahead = timedelta(0)
        self.numbers = iter(range(1, 10_000))
        monkeypatch.setattr(base, "now", lambda: datetime.now(timezone.utc) + self.ahead)
        self.key = Ed25519PrivateKey.generate()
        (folder / "key.pem").write_bytes(self.key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()))
        for name, value in {
            "EXHIBIT_V2": "1", "EXHIBIT_V2_WORKFLOWS": str(EXAMPLES / "workflows"), "EXHIBIT_SIMULATOR_URL": "", "EXHIBIT_ROLES": "",
            "EXHIBIT_AUTOPILOT": "", "EXHIBIT_V2_INVESTIGATOR": "", "EXHIBIT_V2_POLICY": str(folder / "policy.yaml"),
            "EXHIBIT_V2_SOURCES": f"acme/billing@staging:{SOURCES['billing']},acme/monitor@staging:{SOURCES['monitor']},"
                                  f"acme/live@production:{SOURCES['production']},globex/billing@staging:{SOURCES['foreign']}",
            "EXHIBIT_V2_MEMBERS": "alice:acme,carol:acme,bob:globex",
            "EXHIBIT_REVIEWERS": ",".join(f"{name}:{token}" for name, token in PEOPLE.items()),
            "EXHIBIT_V2_EXECUTOR_TOKEN": EXECUTOR, "APPROVAL_SIGNING_KEY_FILE": str(folder / "key.pem"),
        }.items():
            monkeypatch.setenv(name, value)
        self.policy()
        self.sent, self.previews, self.record = [], [], {}
        self.answers = "applied"  # what the executor says: applied, in_progress, refused, lost
        self.passes = True
        monkeypatch.setattr(executor, "transport", httpx.MockTransport(self._executor))
        self.start()

    def start(self) -> None:
        self.api = TestClient(create_app(store=CaseStore(str(self.folder / "v2.db"))))

    def policy(self, **changes) -> None:
        entry = {"workspace": "acme", "environment": "staging", "mode": "controlled", "services": ["catalog"],
                 "changes": ["set_config", "deploy_revision"], "config_keys": ["DB_PORT"],
                 "executor": {"url": "http://127.0.0.1:8770", "token_env": "EXHIBIT_V2_EXECUTOR_TOKEN"}, **changes}
        (self.folder / "policy.yaml").write_text(yaml.safe_dump([entry]))

    def _executor(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == f"Bearer {EXECUTOR}"
        if request.method == "GET":
            plan_id = request.url.path.rsplit("/", 1)[1]
            known = self.record.get(plan_id)
            return httpx.Response(200, json={"plan_id": plan_id, "state": known}) if known else httpx.Response(404)
        body = json.loads(request.content)
        if request.url.path == "/v2/preview":
            self.previews.append(body)
            return httpx.Response(200, json={
                "plan_id": body["plan_id"], "preview_ref": "run-1", "base_revision": body["base_revision"],
                "tests": [{"name": "catalogue", "ok": self.passes, "detail": "password=hunter2"}], "rollback": "Set it back."})
        signed = dict(body)
        self.key.public_key().verify(base64.b64decode(signed.pop("approval_assertion")), base.canonical(signed).encode())
        self.sent.append(body)
        if self.answers == "lost":
            raise httpx.ReadTimeout("no answer")
        if self.answers == "refused":
            return httpx.Response(409)
        self.record[body["plan_id"]] = self.answers
        return httpx.Response(202, json={"plan_id": body["plan_id"], "state": self.answers})

    # -- people and sources -------------------------------------------------------------------

    def post(self, path, body=None, who="alice"):
        return self.api.post(f"/api/v2{path}", json=body, headers={"Authorization": f"Bearer {PEOPLE.get(who) or SOURCES[who]}"})

    def get(self, path, who="alice"):
        return self.api.get(f"/api/v2{path}", headers={"Authorization": f"Bearer {PEOPLE.get(who) or SOURCES[who]}"})

    def event(self, sequence, status="succeeded", tx="tx-1", source="billing", **changes):
        step = ("payment", "shipping")[min(sequence, 2) - 1]
        return self.post("/events", {
            "event_id": f"{tx}-{sequence}", "transaction_id": tx, "workflow": "checkout", "workflow_version": 1, "sequence": sequence,
            "operation": step, "status": status, "occurred_at": base.now().isoformat(), "evidence_ref": f"receipt://{tx}/{sequence}",
            **changes}, source)

    def reading(self, source="monitor", **changes):
        """A failing request to the catalogue, which runs OLD with the wrong port."""
        body = {"evidence_id": f"r-{next(self.numbers)}", "service": "catalog", "kind": "request", "fresh_for_s": 300,
                "observed_at": base.now().isoformat(), "healthy": False, "deployed_sha": OLD, "config": {"DB_PORT": "5433"},
                "summary": "GET /products answered 503", **changes}
        answer = self.post("/observations", body, source)
        assert answer.status_code == 202, answer.text
        return answer.json()["evidence_id"]

    # -- the usual story ----------------------------------------------------------------------

    def incident(self):
        """One paid order whose shipment was refused, with what the monitor saw."""
        assert self.event(1).status_code == self.event(2, "rejected").status_code == 202
        self.evidence = self.reading()
        return self.get("/incidents").json()["items"][0]["incident_id"]

    def review(self, incident, service="catalog", who="alice", **changes):
        return self.post(f"/incidents/{incident}/review", {
            "decision": "correct", "reason": "The port in the log is closed",
            "cause": {"service": service, "summary": "DB_PORT points to a closed port", "evidence_ids": [self.evidence]}, **changes}, who)

    def propose(self, incident, who="alice", **changes):
        return self.post(f"/incidents/{incident}/plans", {
            "service": "catalog", "base_revision": OLD, "change": FIX, "evidence_ids": [self.evidence],
            "reason": "Use the port that is open", **changes}, who)

    def decide(self, plan, decision="approve", who="carol", **changes):
        return self.post(f"/plans/{plan['plan_id']}/review", {
            "decision": decision, "reason": "The test passed", "plan_digest": plan["plan_digest"], **changes}, who)

    def execute(self, plan, who="carol", **changes):
        return self.post(f"/plans/{plan['plan_id']}/execute", {"plan_digest": plan["plan_digest"], **changes}, who)

    def proposed(self):
        incident = self.incident()
        assert self.review(incident).status_code == 200
        answer = self.propose(incident)
        assert answer.status_code == 201, answer.text
        return answer.json()

    def approved(self):
        answer = self.decide(self.proposed())
        assert answer.status_code == 200, answer.text
        return answer.json()

    def plan(self, plan):
        return self.get(f"/plans/{plan['plan_id']}").json()

    def audit(self, query=""):
        return [(row["actor"], row["kind"], row["result"]) for row in reversed(self.get(f"/audit{query}").json()["items"])]
