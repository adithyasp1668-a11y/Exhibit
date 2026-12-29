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
    extra = recovery_settings(folder, workspace, env)
    return {
        **extra,
        "EXHIBIT_V2_SANDBOX": str(registered),
        "EXHIBIT_V2_SANDBOX_TOKEN": secrets.token_hex(32),
        "EXHIBIT_V2_SOURCES": ",".join(filter(None, sources)),
        "EXHIBIT_V2_WORKFLOWS": env.get("EXHIBIT_V2_WORKFLOWS", "").strip() or str(HERE / "workflows"),
        "EXHIBIT_V2_INVESTIGATOR": env.get("EXHIBIT_V2_INVESTIGATOR", "").strip() or (
            "integration.client_sandbox.shop_analysis:investigate" if extra else "v2_investigation.integration:investigate"),
        "EXHIBIT_SANDBOX_EVENT_TOKEN": event_token,
        "EXHIBIT_SANDBOX_WORKSPACE": workspace,
    }


def recovery_settings(folder, workspace, env):
    if any(env.get(k) for k in ("EXHIBIT_V2_POLICY", "EXHIBIT_V2_MEMORY", "EXHIBIT_V2_INVESTIGATOR",
                                "APPROVAL_SIGNING_KEY_FILE")):
        return {}
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, PrivateFormat, NoEncryption, PublicFormat
    private = Ed25519PrivateKey.generate()
    key = folder / "approval.pem"
    key.write_bytes(private.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()))
    key.chmod(0o600)
    (folder / "verify.pem").write_bytes(private.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo))
    policy = folder / "policy.yaml"
    policy.write_text(yaml.safe_dump([dict(workspace=workspace, environment=ENVIRONMENT, mode="controlled",
        services=["confirmation", "payment-gateway"], changes=["set_config"], config_keys=["CONFIRMATION", "DELAY_MS"],
        separate_approver=True, plan_valid_s=600,
        executor=dict(url="http://127.0.0.1:8780/shop", token_env="EXHIBIT_SHOP_EXECUTOR"))]))
    return dict(EXHIBIT_SHOP_EXECUTOR=secrets.token_hex(32), EXHIBIT_V2_POLICY=str(policy),
                APPROVAL_SIGNING_KEY_FILE=str(key), EXHIBIT_V2_MEMORY="integration.client_sandbox.shop_analysis",
                EXHIBIT_SHOP_RECOVERY="1")


def baseline(_name):
    """The checkout needs a private port and temporary storage."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
    sqlite3.connect(":memory:").close()
    return True, "Private gateway port and temporary storage available"


def app(folder: Path, workspace: str, token: str, event_token: str, client: httpx.Client):
    shop = None
    if os.getenv("EXHIBIT_SHOP_RECOVERY") == "1" and (folder / "verify.pem").exists():
        from integration.client_sandbox.shop_executor import Shop
        shop = Shop(folder, workspace, event_token, client)

    def perform(order, _until, _stop):
        if shop and order.scenario_id != checkout.DOUBLE:
            return shop.stage(order, _until, _stop)
        result = checkout.run(order.scenario_id, approved=True)
        checkout.send(client, event_token, result)
        return (f"Test {result['experiment_id']}: {result['attempts']} attempt(s), {result['payments']} payment(s), "
                f"{result['orders']} order(s). Last step {result['events'][-1]['status'].replace('_', ' ')}. Temporary data removed.")

    def available(name):
        if shop and shop.pending(name):
            return False, "A checkout is waiting for recovery. Finish its incident before repeating this test."
        return baseline(name)

    adapter = create(token, folder / "sandbox.sqlite", available, perform, place=(workspace, ENVIRONMENT), catalog=OFFERED)
    if shop:
        adapter.mount("/shop", shop.router)
    return adapter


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
