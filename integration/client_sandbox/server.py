"""Serve the controlled lab on loopback only. No production targets or arbitrary commands."""
import argparse
from contextlib import ExitStack
from pathlib import Path
import os
import socket
import sqlite3
import threading
import time

from dotenv import dotenv_values
import httpx
import uvicorn

from integration.client_sandbox import checkout
from integration.client_sandbox.adapter import create, PORT
from integration.client_sandbox.storefront import shop
from integration.hybrid.cw_connect import check_backend, monitor
from integration.hybrid.cw_lab import project, require


class Lab:
    def __init__(self, client, sources, stack, send):
        self.client, self.sources = client, sources
        self.stack, self.send = stack, send
        self.lock = threading.Lock()
        self.used = False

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
            result = checkout.run(order.scenario_id, approved=True)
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
            return self.worker(verb)

        try:
            monitor(self.client, self.sources, guarded, max(0, until-time.monotonic())/60, pause=wait)
        except Finished:
            pass
        finally:
            self.stack.close()
        return "Disposable catalogue removed. No production changes."


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--folder", required=True, type=Path)
    parser.add_argument("--backend-port", type=int, choices=(8000,18200,18300), default=8000)
    args = parser.parse_args()
    cfg = dotenv_values(args.folder / "connector.env")
    sources = [cfg["CUSTOMWORKS_V2_TOKEN"], cfg["CUSTOMWORKS_V2_TARGET_TOKEN"]]
    token = os.environ.pop("EXHIBIT_V2_SANDBOX_TOKEN")
    require(len(set([token, *sources, cfg["EXHIBIT_V2_EXECUTOR_TOKEN"]])) == 4, "Separate tokens required")
    with httpx.Client(base_url=f"http://127.0.0.1:{args.backend_port}", timeout=5, trust_env=False) as client, ExitStack() as stack:
        check_backend(client, dict(zip(("probe","target"), sources)))
        send = stack.enter_context(project(args.repo))
        lab = Lab(client, sources, stack, send)
        stack.enter_context(shop(lab.worker, 8781))
        app = create(token, args.folder/"sandbox.sqlite", lab.baseline, lab.perform)
        uvicorn.run(app, host="127.0.0.1", port=8780, access_log=False, proxy_headers=False)


if __name__ == "__main__":
    main()
