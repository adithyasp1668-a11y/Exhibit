"""Run beside a separate local V2 backend. Reviewer actions stay in that backend."""
import argparse
from collections import deque
from datetime import datetime, timezone
import os
from pathlib import Path
import socket
import threading
import time

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key
import httpx
import yaml

from integration.hybrid.cw_executor import executor, SERVICE
from integration.hybrid.cw_lab import check_ci, confirm, log, project, publish, require, serve
from integration.hybrid.watch import aggregate


def monitor(client, source, worker, minutes, *, pause=time.sleep):
    def call(path, body, token):
        response = client.post("/api/v2" + path, json=body, headers={"Authorization": "Bearer " + token})
        require(response.status_code == 202, f"{path} HTTP {response.status_code}. Check V2 source and workflow.")
        return response.json()

    history = deque()
    until = time.monotonic() + 60 * minutes
    first = True
    while time.monotonic() < until:
        reading = worker("base" if first else "read")
        # Only the first refusal opens an incident. Further polls are observations, not transactions.
        publish(call, source, reading, event=first)
        first = False
        point = aggregate(history, time.monotonic(), (None, reading["healthy"], reading["duration"]))
        point["service"] = SERVICE
        call("/service-snapshots", dict(sampled_at=datetime.now(timezone.utc).isoformat(), services=[point]), source)
        pause(min(10, max(0, until - time.monotonic())))


def main():
    from app.v2.policy import Policy

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--public-key", type=Path, required=True)
    parser.add_argument("--journal", type=Path, required=True)
    parser.add_argument("--backend-port", type=int, default=8000)
    parser.add_argument("--minutes", type=int, default=10, choices=range(1, 31))
    args = parser.parse_args()
    require(1 <= args.backend_port <= 65535, "Invalid backend port")
    token = os.environ.pop("EXHIBIT_V2_EXECUTOR_TOKEN")
    source = os.environ.pop("CUSTOMWORKS_V2_TOKEN")
    require(len(source) >= 32 and source != token and source.isascii() and source.isprintable(),
            "Dedicated source and executor tokens required")
    key = load_pem_public_key(args.public_key.read_bytes())
    require(isinstance(key, Ed25519PublicKey), "Need the backend Ed25519 public key")
    policy = Policy.model_validate(yaml.safe_load(Path(__file__).with_name("customworks-policy.yaml").read_text())[0])
    with socket.socket() as sock, httpx.Client(base_url=f"http://127.0.0.1:{args.backend_port}",
                                               timeout=6, trust_env=False, follow_redirects=False) as client:
        sock.bind(("127.0.0.1", 8770))
        confirm("START DISPOSABLE CUSTOMWORKS")
        with project(args.repo) as send:
            lock = threading.Lock()

            def worker(verb):
                with lock:
                    return send(verb)

            app = executor(token, key, policy.revision, args.journal, worker, check_ci)
            require(check_ci(), "PR or CI drift")
            confirm("STAGE 4001")
            with serve(app, sock):
                monitor(client, source, worker, args.minutes)
    log(removed=True, orders=0)


if __name__ == "__main__":
    main()
