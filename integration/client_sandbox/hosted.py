"""The sandbox for a hosted backend, without Docker: three checkout experiments inside the same container.

Each one runs a real, disposable checkout (see checkout.py) and reports its steps to Exhibit like any shop.
Started by docker-start.sh when EXHIBIT_HOSTED_SANDBOX=1:

    prepare FOLDER   write the settings for this start, with new tokens, and print them for the shell
    serve FOLDER     answer Exhibit's sandbox requests on 127.0.0.1:8780
"""
import os
import re
import secrets
import shlex
import socket
import sqlite3
import sys
from pathlib import Path

import httpx
import uvicorn
import yaml

from integration.client_sandbox import checkout
from integration.client_sandbox.adapter import CATALOG, create

HERE = Path(__file__).resolve().parent
ENVIRONMENT, SOURCE = "test-shop", "checkout-lab"
OFFERED = {name: CATALOG[name] for name in checkout.SCENARIOS}
PORT = 8780


def prepare(folder: Path, env) -> dict:
    """What the backend needs to know about this sandbox. Settings that are already there are kept."""
    workspace = env.get("EXHIBIT_WORKSPACE", "").strip() or "default"
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", workspace):
        raise SystemExit("EXHIBIT_WORKSPACE must be a lowercase workspace slug")
    folder.mkdir(parents=True, exist_ok=True)
    registered = folder / "sandbox.yaml"
    registered.write_text(yaml.safe_dump([{
        "workspace": workspace, "environment": ENVIRONMENT, "scenarios": list(OFFERED), "max_duration_s": 120,
        "adapter": {"url": f"http://127.0.0.1:{PORT}", "token_env": "EXHIBIT_V2_SANDBOX_TOKEN"}}]), encoding="utf-8")
    event_token = secrets.token_hex(32)
    sources = [env.get("EXHIBIT_V2_SOURCES", "").strip(), f"{workspace}/{SOURCE}@{ENVIRONMENT}:{event_token}"]
    return {
        "EXHIBIT_V2_SANDBOX": str(registered),
        "EXHIBIT_V2_SANDBOX_TOKEN": secrets.token_hex(32),
        "EXHIBIT_V2_SOURCES": ",".join(filter(None, sources)),
        "EXHIBIT_V2_WORKFLOWS": env.get("EXHIBIT_V2_WORKFLOWS", "").strip() or str(HERE / "workflows"),
        "EXHIBIT_V2_INVESTIGATOR": env.get("EXHIBIT_V2_INVESTIGATOR", "").strip() or "v2_investigation.integration:investigate",
        "EXHIBIT_SANDBOX_EVENT_TOKEN": event_token,
        "EXHIBIT_SANDBOX_WORKSPACE": workspace,
    }


def baseline(_name):
    """The checkout needs a private port and temporary storage."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
    sqlite3.connect(":memory:").close()
    return True, "Private gateway port and temporary storage available"


def app(folder: Path, workspace: str, token: str, event_token: str, client: httpx.Client):
    def perform(order, _until, _stop):
        result = checkout.run(order.scenario_id, approved=True)
        checkout.send(client, event_token, result)
        return (f"Test {result['experiment_id']}: {result['attempts']} attempt(s), {result['payments']} payment(s), "
                f"{result['orders']} order(s). Last step {result['events'][-1]['status'].replace('_', ' ')}. Temporary data removed.")

    return create(token, folder / "sandbox.sqlite", baseline, perform, place=(workspace, ENVIRONMENT), catalog=OFFERED)


def main():
    if len(sys.argv) != 3 or sys.argv[1] not in ("prepare", "serve"):
        raise SystemExit(__doc__)
    folder = Path(sys.argv[2]).resolve()
    if sys.argv[1] == "prepare":
        for name, value in prepare(folder, os.environ).items():
            print(f"export {name}={shlex.quote(value)}")
        return
    with httpx.Client(base_url=f"http://127.0.0.1:{os.environ.get('PORT', '10000')}", trust_env=False, timeout=10) as client:
        served = app(folder, os.environ["EXHIBIT_SANDBOX_WORKSPACE"], os.environ["EXHIBIT_V2_SANDBOX_TOKEN"],
                     os.environ["EXHIBIT_SANDBOX_EVENT_TOKEN"], client)
        uvicorn.run(served, host="127.0.0.1", port=PORT, access_log=False, proxy_headers=False, log_level="warning")


if __name__ == "__main__":
    main()
