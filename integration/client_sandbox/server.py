"""Serve the controlled lab on loopback only. No production targets or arbitrary commands."""
import argparse
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
import os
import socket
import sqlite3
import threading
import time

from dotenv import dotenv_values
import httpx
import uvicorn
import yaml
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key

from integration.client_sandbox import checkout
from integration.client_sandbox.adapter import create, PORT
from integration.client_sandbox.storefront import shop
from integration.hybrid.cw_connect import check_backend, monitor
from integration.hybrid.cw_lab import project, require, serve, check_ci
from integration.hybrid.cw_executor import executor

# Leave time for the rollout and two independent monitor polls. Never extend approval.
PROOF_WINDOW = 60


class Lab:
    def __init__(self, client, sources, stack, send):
        self.client, self.sources = client, sources
        self.stack, self.send = stack, send
        self.lock = threading.Lock()
        self.used = False
        self.window = None

    def ready(self):
        window = self.window
        if window is None:
            return False
        until, stop, ends_at = window
        return (not stop.is_set() and until - time.monotonic() > PROOF_WINDOW
                and (ends_at - datetime.now(timezone.utc)).total_seconds() > PROOF_WINDOW)

    def recovery(self, verb):
        with self.lock:
            require(self.ready(), "No active experiment with enough verification time")
            if verb.startswith("repair "):
                expiry = datetime.fromisoformat(verb.split(" ", 1)[1])
                require(expiry.tzinfo and expiry > datetime.now(timezone.utc), "Approval expired")
                verb = "repair " + min(expiry, self.window[2]).isoformat()
            else:
                require(verb == "read", "Unsupported executor operation")
            return self.send(verb)

    def worker(self, verb):
        with self.lock:
            return self.send(verb)

    def baseline(self, name):
        if name == PORT:
            if self.used:
                return False, "One catalogue per session. Restart the adapter for a new copy."
            healthy = self.worker("product").get("ok") is True
            return healthy, "Catalogue GET passed" if healthy else "Catalogue GET failed"
        # Test the in-memory storage and ability to bind a private gateway.
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
        db = sqlite3.connect(":memory:")
        try:
            db.execute("CREATE TABLE probe(id INTEGER PRIMARY KEY)")
        finally:
            db.close()
        return True, "Local gateway port and disposable SQLite storage available"

    def perform(self, order, until, stop):
        if order.scenario_id != PORT:
            def reconcile(result):
                checkout.publish(self.client, self.sources[0], result)
                return not stop.is_set() and time.monotonic() < until and datetime.now(timezone.utc) < order.ends_at

            result = checkout.run(order.scenario_id, approved=True,
                                  reconcile=reconcile if order.reconcile_checkout else None)
            if order.reconcile_checkout:
                return (f"Test {result['experiment_id']}. Initially {result['events'][-1]['status']}, "
                        f"{result['orders']} order(s). {result['recovery']} Temporary ledger removed.")
            checkout.publish(self.client, self.sources[0], result)
            return (f"Test {result['experiment_id']}: {result['attempts']} attempt(s), "
                    f"{result['payments']} payment(s), {result['orders']} order(s). "
                    f"Last event {result['events'][-1]['status']}. Temporary ledger removed.")
        self.used = True
        # Independent of the control plane. Signal cancellation on the adapter's own clock.
        def wait(seconds):
            stop.wait(min(seconds, max(0, until-time.monotonic())))

        class Finished(Exception):
            pass

        def guarded(verb):
            if stop.is_set() or time.monotonic() >= until:
                raise Finished
            result = self.worker(verb)
            if verb == "base":
                with self.lock:
                    self.window = (until, stop, order.ends_at)
            return result

        try:
            monitor(self.client, self.sources, guarded, max(0, until-time.monotonic())/60, pause=wait)
        except Finished:
            pass
        finally:
            with self.lock:
                self.window = None
            self.stack.close()
        return "Disposable catalogue removed. No production changes."


def recovery_app(lab, folder, token):
    from app.v2.policy import Policy
    key = load_pem_public_key((folder / "approval-public.pem").read_bytes())
    require(isinstance(key, Ed25519PublicKey), "Expected Ed25519 verification key")
    path = Path(__file__).resolve().parents[1] / "hybrid/customworks-policy.yaml"
    policy = Policy.model_validate(yaml.safe_load(path.read_text())[0])

    def eligible():
        return lab.ready() and check_ci() and lab.ready()

    return executor(token, key, policy.revision, folder/"sandbox-operations.sqlite", lab.recovery, eligible)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--folder", required=True, type=Path)
    parser.add_argument("--enable-recovery", action="store_true", help="Enable signed PR 46 correction for the active disposable catalogue")
    parser.add_argument("--backend-port", type=int, choices=(8000,18200,18300), default=8000)
    args = parser.parse_args()
    cfg = dotenv_values(args.folder / "connector.env")
    sources = [cfg["CUSTOMWORKS_V2_TOKEN"], cfg["CUSTOMWORKS_V2_TARGET_TOKEN"]]
    token = os.environ.pop("EXHIBIT_V2_SANDBOX_TOKEN")
    require(len(set([token, *sources, cfg["EXHIBIT_V2_EXECUTOR_TOKEN"]])) == 4, "Separate tokens required")
    with httpx.Client(base_url=f"http://127.0.0.1:{args.backend_port}", timeout=5, trust_env=False) as client, ExitStack() as stack, ExitStack() as services:
        check_backend(client, dict(zip(("probe","target"), sources)))
        send = stack.enter_context(project(args.repo))
        lab = Lab(client, sources, stack, send)
        if args.enable_recovery:
            sidecar = recovery_app(lab, args.folder, cfg["EXHIBIT_V2_EXECUTOR_TOKEN"])
            sock = services.enter_context(socket.socket())
            sock.bind(("127.0.0.1", 8770))
            services.enter_context(serve(sidecar, sock))
        stack.enter_context(shop(lab.worker, 8781))
        app = create(token, args.folder/"sandbox.sqlite", lab.baseline, lab.perform)
        uvicorn.run(app, host="127.0.0.1", port=8780, access_log=False, proxy_headers=False)


if __name__ == "__main__":
    main()
