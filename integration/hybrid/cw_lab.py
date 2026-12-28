"""Local V2 integration. One synthetic catalogue incident and one explicitly approved correction."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
from unittest.mock import patch

import uvicorn
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat
from fastapi import FastAPI
from fastapi.testclient import TestClient

from integration.hybrid.cw_executor import executor, SERVICE, FIX
from integration.hybrid.cw_worker import BASE, HEAD
from integration.hybrid.github_fix import Github, inspect_pr
from integration.hybrid.staging import require

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = Path(__file__).parent.resolve() / "workflows"
sys.path.insert(0, str(ROOT / "backend"))


def log(**fields):
    print(json.dumps(fields), flush=True)


def check_ci():
    api = Github(public_read=True)
    status = inspect_pr(api, 46)
    ok = status["eligible_for_review"] and (status["base"], status["head"]) == (BASE, HEAD)
    log(pr=46, ci_run=status["run_id"], eligible=ok)
    return ok


@contextmanager
def project(repo):
    require(repo.startswith("/") and repo != "/", "Use the absolute Linux path to CustomWorks")
    args = ["python3", "-B", "-m", "integration.hybrid.cw_worker", repo]
    if os.name == "nt":
        args = ["wsl.exe", "-d", "Ubuntu-24.04", "--exec", *args]
    with subprocess.Popen(args, cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as proc:
        def read():
            line = proc.stdout.readline()
            require(line, "Worker stopped. Check cleanup before proceeding.")
            return json.loads(line)

        def send(verb):
            proc.stdin.write(verb + "\n")
            proc.stdin.flush()
            return read()

        try:
            control = read()
            require(control["control"], "No healthy control")
            log(**control)
            yield send
        finally:
            proc.stdin.close()
            require(proc.wait(timeout=120) == 0, "Worker cleanup requires inspection")


@contextmanager
def serve(app, sock):
    server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False, proxy_headers=False))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    try:
        until = time.monotonic() + 10
        while not server.started:
            require(thread.is_alive() and time.monotonic() < until, "Executor unavailable")
            time.sleep(.05)
        yield
    finally:
        server.should_exit = True
        thread.join(60)


@contextmanager
def isolated(worker, ci):
    from app.store import CaseStore
    from app.v2 import api, policy
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock:
        root = Path(tmp)
        sock.bind(("127.0.0.1", 0))
        url = "http://127.0.0.1:" + str(sock.getsockname()[1])
        key = Ed25519PrivateKey.generate()
        pem = root / "key.pem"
        pem.write_bytes(key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()))
        setting = dict(workspace="customworks", environment="staging", mode="controlled",
                       services=[SERVICE], changes=["set_config"], config_keys=["PORT"],
                       executor=dict(url=url, token_env="EXHIBIT_V2_EXECUTOR_TOKEN"))
        path = root / "policy.yaml"
        path.write_text(json.dumps([setting]))
        source, proposer, reviewer, token = [secrets.token_hex(32) for _ in range(4)]
        env = dict(EXHIBIT_V2="1", EXHIBIT_AUTOPILOT="0", EXHIBIT_ROLES="",
                   EXHIBIT_V2_WORKFLOWS=str(WORKFLOWS), EXHIBIT_V2_POLICY=str(path),
                   EXHIBIT_V2_SOURCES=f"customworks/probe@staging:{source}",
                   EXHIBIT_REVIEWERS=f"proposer:{proposer},reviewer:{reviewer}",
                   EXHIBIT_V2_MEMBERS="proposer:customworks,reviewer:customworks",
                   EXHIBIT_V2_EXECUTOR_TOKEN=token, APPROVAL_SIGNING_KEY_FILE=str(pem),
                   EXHIBIT_V2_INVESTIGATOR="integration.hybrid.cw_evidence:investigate")
        with patch.dict(os.environ, env):
            revision = policy.Policy.model_validate(setting).revision
            sidecar = executor(token, key.public_key(), revision, root/"journal.sqlite", worker, ci)
            store = CaseStore(str(root/"cases.sqlite"))
            try:
                app = FastAPI()
                api.mount(app, store)
                with serve(sidecar, sock), TestClient(app) as client:
                    def call(path, body=None, who=proposer):
                        result = client.request("GET" if body is None else "POST", "/api/v2"+path, json=body,
                                                headers={"Authorization": "Bearer " + who})
                        if not result.is_success:
                            raise RuntimeError(f"{path}: HTTP {result.status_code} {result.text[:300]}")
                        return result.json()
                    yield call, source, reviewer, app.state.v2_work, client
            finally:
                store.engine.dispose()


def publish(call, source, reading, *, event=True):
    ok, trace = reading["healthy"], reading["trace"]
    require((reading["sha"], reading["port"], ok) in ((BASE, "4001", False), (HEAD, "4000", True)),
            "Unexpected observation")
    stamp = datetime.now(timezone.utc).isoformat()
    for prefix, config, summary in [
        ("running", {"PORT": reading["port"]}, "API container listener checked by reading the test product."),
        ("target", {"EXPECTED_PORT": "4000"}, "The active Docker health check targets port 4000.")]:
        call("/observations", dict(service=SERVICE, kind="deployment", evidence_id=prefix+"-"+trace,
             observed_at=stamp, fresh_for_s=120, deployed_sha=reading["sha"], config=config, summary=summary), source)
    result = call("/observations", dict(
        service=SERVICE, kind="request", evidence_id="read-"+trace, observed_at=stamp, fresh_for_s=120,
        deployed_sha=reading["sha"], healthy=ok,
        probe=dict(dependency="catalogue-listener", trace_id=trace, check="call_ok" if ok else "connection_refused"),
        summary="Synthetic GET passed on 4000" if ok else "GET refused on 4000. The test product was served on 4001."
    ), source)
    if event:
        call("/events", dict(workflow="synthetic-catalogue", workflow_version=1, sequence=1,
             transaction_id="synthetic-"+trace, event_id="get-"+trace, operation="read-catalogue",
             occurred_at=stamp, status="succeeded" if ok else "rejected", evidence_ref="trace://"+trace), source)
    log(observed=reading["port"], healthy=ok, evidence=result["evidence_id"])
    return result["evidence_id"]


def exercise(worker, ci, approve):
    with isolated(worker, ci) as (call, source, reviewer, work, _):
        require(ci(), "CI or PR mismatch")
        approve("STAGE 4001")
        evidence = publish(call, source, worker("base"))
        incidents = call("/incidents")["items"]
        require(len(incidents) == 1, "Expected one incident")
        path = "/incidents/" + incidents[0]["incident_id"]
        log(incident=path)
        until = time.monotonic() + 35
        while not work["v2-investigations"]():
            require(time.monotonic() < until, "Investigation did not start")
            time.sleep(.5)
        report = call(path)["report"]
        require(report is not None, "No investigation report")
        log(findings=report["findings"], gaps=report["gaps"])
        reason = "The control passed on 4000. The current listener serves the same product on 4001 only."
        require(len(report["findings"]) == 1 and evidence in report["findings"][0]["supporting_ids"]
                and not report["findings"][0]["conflicting_ids"], "Need a supported finding")
        approve("CONFIRM PORT")
        call(path+"/review", dict(decision="accept", reason=reason))
        plan = call(path+"/plans", dict(service=SERVICE, base_revision=BASE, change=FIX,
                    evidence_ids=report["findings"][0]["supporting_ids"], reason=reason))
        route = "/plans/" + plan["plan_id"]
        log(plan=route, tests=plan["tests"], digest=plan["plan_digest"])
        require(all(t["ok"] for t in plan["tests"]), "Test failed")
        approve("APPLY PR 46 TO DISPOSABLE STAGING")
        digest = dict(plan_digest=plan["plan_digest"])
        approved = call(route+"/review", dict(**digest, decision="approve", reason=reason), reviewer)
        require(approved["state"] == "approved" and not worker("read")["healthy"], "Approval drift")
        sent = call(route+"/execute", digest, reviewer)
        until = time.monotonic() + 75
        while sent["state"] in ("unknown", "executing") and time.monotonic() < until:
            time.sleep(2)
            work["v2-changes"]()
            sent = call(route)
        require(sent["state"] == "applied", "Outcome: " + sent["state"] + ". Do not retry.")
        for expected in ("applied", "verified"):
            publish(call, source, worker("read"))
            result = call(route+"/verify", {}, reviewer)
            log(state=result["state"], verification=result["verification"])
            require(result["state"] == expected, "Unexpected verification result")


def confirm(text):
    require(input("Type " + text + " to continue: ").strip() == text, "Cancelled")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, help="Absolute WSL path to local CustomWorks Git repository")
    args = parser.parse_args()
    with project(args.repo) as send:
        exercise(send, check_ci, confirm)
    log(removed=True, orders=0)
