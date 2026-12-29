"""Real loopback sandbox and V2 API, disposable identities, no model calls."""
import secrets
import socket
import time
from datetime import timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.store import CaseStore
from app.v2 import api, incidents, sandbox
from integration.hybrid.cw_lab import serve
from integration.client_sandbox import hosted, checkout


@pytest.mark.parametrize("scenario", [checkout.FAIL, checkout.SLOW])
def test_recovery(tmp_path, monkeypatch, scenario):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        monkeypatch.setattr(hosted, "PORT", sock.getsockname()[1])
        monkeypatch.setattr(incidents, "SETTLE", timedelta(0))
        monkeypatch.setattr(sandbox, "STARTING", timedelta(0))
        settings = hosted.prepare(tmp_path, {})
        policy = tmp_path / "policy.yaml"
        policy.write_text(policy.read_text().replace(":8780/", f":{hosted.PORT}/"))
        a, b = secrets.token_hex(32), secrets.token_hex(32)
        settings.update(EXHIBIT_V2="1", EXHIBIT_V2_GEMINI_SCOPE="", EXHIBIT_V2_GEMINI_MODEL="",
                        EXHIBIT_REVIEWERS=f"proposer:{a},reviewer:{b}", EXHIBIT_WORKSPACE="default",
                        EXHIBIT_V2_MEMBERS="", EXHIBIT_ROLES="proposer:viewer,proposer:reviewer,proposer:operator,"
                        "proposer:lab_operator,reviewer:viewer,reviewer:reviewer,reviewer:operator")
        for k, v in settings.items():
            monkeypatch.setenv(k, v)
        store = CaseStore(str(tmp_path / "cases.sqlite"))
        app = FastAPI()
        api.mount(app, store)
        try:
            with TestClient(app) as client:
                adapter = hosted.app(tmp_path, "default", settings["EXHIBIT_V2_SANDBOX_TOKEN"],
                                     settings["EXHIBIT_SANDBOX_EVENT_TOKEN"], client)
                with serve(adapter, sock):
                    def call(path, body=None, who=a, deny=False):
                        r = client.request("GET" if body is None else "POST", "/api/v2"+path, json=body,
                                           headers={"Authorization": "Bearer "+who})
                        if deny:
                            assert r.status_code in (403, 409)
                            return
                        assert r.is_success, (path, r.text[:400])
                        return r.json()
                    work = app.state.v2_work
                    reason = "Reconcile the single original payment only."
                    for repeat in (False, True):
                        run = call("/sandbox/experiments", dict(environment="test-shop", scenario_id=scenario,
                                   authorize=True, duration_s=60, reason=reason))
                        for _ in range(60):
                            time.sleep(.15)
                            work["v2-experiments"]()
                            if work["v2-investigations"]():
                                break
                        else:
                            pytest.fail(str(call("/sandbox/experiments/"+run["experiment_id"])))
                        case = call("/incidents?status=open")["items"][0]
                        path = "/incidents/"+case["incident_id"]
                        detail = call(path)
                        report = detail["report"]
                        assert {"event", "log", "trace", "metric", "request"} <= {e["kind"] for e in detail["evidence"]}
                        assert report and report["findings"], (detail["investigation"], report)
                        if repeat:
                            assert detail["analysis"]["model_requests"] == 0
                            assert detail["analysis"]["resolution_id"], detail["analysis"]
                            break
                        call(path+"/review", dict(decision="accept", reason=reason))
                        finding = report["findings"][0]
                        read = next(e for e in detail["evidence"] if e["kind"] == "request")
                        body = dict(service=finding["service"], base_revision=read["deployed_sha"],
                                    change=report["proposed_change"], evidence_ids=finding["supporting_ids"], reason=reason)
                        call(path+"/plans", dict(body, evidence_ids=[read["evidence_id"]]), deny=True)
                        plan = call(path+"/plans", body)
                        route = "/plans/"+plan["plan_id"]
                        digest = dict(plan_digest=plan["plan_digest"])
                        decision = dict(**digest, decision="approve", reason=reason)
                        call(route+"/review", decision, deny=True)
                        assert call(route+"/review", decision, b)["state"] == "approved"
                        assert call(route+"/execute", digest, b)["state"] == "applied"
                        time.sleep(6.5)
                        verified = call(route+"/verify", {}, b)
                        assert verified["state"] == "verified", verified["verification"]
                        assert len(verified["verification"]["evidence_ids"]) >= 2
                        assert len([e for e in call(path)["evidence"] if e["evidence_id"] in
                                    verified["verification"]["evidence_ids"] and e["healthy"]]) >= 2
                        tx = detail["transactions"][0]
                        call("/transactions/sandbox-checkout/"+tx["transaction_id"]+"/review",
                             dict(outcome="completed", seen_updated_at=tx["updated_at"],
                                  evidence_ref="trace://"+read["probe"]["trace_id"], reason=reason))
                        call(path+"/close", dict(reason=reason))
                        work["v2-experiments"]()
        finally:
            store.engine.dispose()
