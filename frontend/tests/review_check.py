"""Exercise the UI and API with an isolated S10 simulator and disposable database."""
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import uvicorn

root = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(root), str(root / "backend")]


@contextmanager
def serve(app):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets":[sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(.05)
            assert server.started
            yield "http://127.0.0.1:" + str(sock.getsockname()[1])
        finally:
            server.should_exit = True
            thread.join(5)


def check(tmp, sim):
    token = secrets.token_hex(24)
    os.environ.update(EXHIBIT_DB_PATH=str(Path(tmp)/"test.db"), EXHIBIT_SIMULATOR_URL=sim,
                      EXHIBIT_REVIEWERS="tester:"+token, PYTHON_DOTENV_DISABLED="1",
                      GEMINI_API_KEY="", GOOGLE_API_KEY="", NO_PROXY="localhost,127.0.0.1")
    from simulator.app import cluster, load_scenarios
    from app.main import cases, app
    from app.action_gate import simulator_executor
    from app.schemas import AlertIn, Cause, ProposedAction
    from app.store import CaseStore
    assert cases.runner.executor is simulator_executor
    cluster.inject(load_scenarios()["S10"]["simulate"],240)
    before = cluster.error_share("checkoutservice",time.time())
    assert before > 0
    ids = []
    for _ in range(3):
        inc = cases.create_incident(AlertIn(alert_name="Checkout error", service="checkoutservice",metric="error_rate_pct",threshold="> 5% for 1m"))
        inc.status = "diagnosed"
        inc.causes = [Cause(rank=1,service="checkoutservice",cause_type="bad_config",confidence=.82,summary="Test proposal")]
        inc.proposed_action = ProposedAction(id="review-action",description="Test rollback",
                                            command="kubectl rollout undo deployment/checkoutservice",status="pending")
        cases.store.update_incident(inc)
        ids.append(inc.id)
    with serve(app) as url:
        subprocess.run(["node",str(Path(__file__).with_name("review-browser.cjs")),url,*ids],
                       env=dict(os.environ,QA_TOKEN=token),check=True,timeout=80)
    after = cluster.error_share("checkoutservice",time.time())
    assert cluster.faults[0].end is not None
    recovered = 0
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        current = cluster.error_share("checkoutservice",time.time())
        recovered = recovered + 1 if current < .05 else 0
        if recovered == 3:
            break
        time.sleep(2)
    assert recovered == 3, "Still above threshold or insufficient samples"
    print("Three readings below 5%, elapsed seconds",round(time.time()-cluster.faults[0].end,1))
    reopened = CaseStore(cases.store.db_path)
    for key,decision in zip(ids,["reject","correct","accept"]):
        saved = reopened.get_incident(key)
        if decision == "accept":
            assert saved.proposed_action.recovery.below_limit
            assert any(row["event"] == "recovery_checked" for row in reopened.list_audit(key))
        assert saved.reviews[0].decision == decision
        assert saved.proposed_action.status == ("approved" if decision=="accept" else "blocked")
        assert saved.reviews[0].reviewer == "tester"
        assert any(row["event"]=="human_review" for row in reopened.list_audit(key))
    print("Persistent review and audit checks passed. Synthetic error share:",before,"to",after)


if __name__ == "__main__":
    from simulator.app import app as simulator
    with tempfile.TemporaryDirectory() as folder, serve(simulator) as address:
        check(folder,address)
