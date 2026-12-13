"""Check the simulator and API over loopback with a fresh disposable database."""
import os
import secrets
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager

import httpx

ROOT = Path(__file__).resolve().parents[1]


def address():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return f"http://127.0.0.1:{sock.getsockname()[1]}"


@contextmanager
def server(module, folder, url, env):
    cmd = [sys.executable, "-B", "-m", "uvicorn", module, "--host", "127.0.0.1",
           "--port", url.rsplit(":", 1)[1], "--log-level", "warning"]
    proc = subprocess.Popen(cmd, cwd=folder, env=env)
    try:
        with httpx.Client(base_url=url, trust_env=False, timeout=20) as client:
            for _ in range(200):
                if proc.poll() is not None:
                    raise RuntimeError(f"{module} exited during startup")
                try:
                    client.get("/health").raise_for_status()
                    break
                except httpx.ConnectError:
                    time.sleep(.1)
            else:
                raise TimeoutError(module)
            yield client
    finally:
        if proc.poll() is None:
            proc.terminate()
        proc.wait(timeout=10)


def check(tmp):
    sim, api = address(), address()
    assert sim != api
    env = dict(os.environ, EXHIBIT_DB_PATH=str(tmp / "cases.db"),
               EXHIBIT_REVIEWERS="smoke:" + secrets.token_hex(32),
               EXHIBIT_SIMULATOR_URL=sim, PROMETHEUS_URL=sim, JAEGER_URL=sim,
               LOKI_URL=sim, ALERT_WEBHOOK_URL=api + "/api/alerts/alertmanager",
               NO_PROXY="127.0.0.1,localhost", GEMINI_API_KEY="", GOOGLE_API_KEY="")
    with server("simulator.app:app", ROOT, sim, env):
        with server("app.main:app", ROOT / "backend", api, env) as c:
            assert c.get("/api/config").json()["data_source"] == "simulated"
            assert c.get("/api/incidents").json() == []
            scenarios = c.get("/api/sim/state").raise_for_status().json()["scenarios"]
            print(len(scenarios), "scenarios")
            try:
                result = c.post("/api/sim/inject", json={"scenario_id": "S01"}).raise_for_status().json()
                assert result["state"]["injected"]["active"]
                case_id, = result["incidents"]
                path = "/api/incidents/" + case_id
                case = c.get(path).raise_for_status().json()
                assert case["status"] == "new" and case["service"] == "frontend"
                assert c.get("/api/incidents").json() == [case]
                audit = c.get(path + "/audit").raise_for_status().json()
                assert isinstance(audit, list)
                assert '"complete"' in c.get(path + "/stream").raise_for_status().text
                assert c.post(path + "/review", json={"decision":"accept","reason":"test"}).status_code in (401,403)
                print(case_id, case["alert_name"], "audit entries", len(audit))
            finally:
                state = c.post("/api/sim/clear").raise_for_status().json()
                assert not state["injected"] or not state["injected"]["active"]
        with server("app.main:app", ROOT / "backend", api, env) as c:
            assert c.get(path).json() == case
            assert c.get(path + "/audit").json() == audit
            print("Fault cleared. Case and audit response unchanged after API restart.")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O so the checks are enabled.")
    with tempfile.TemporaryDirectory() as folder:
        check(Path(folder))
