"""Run beside a separate local V2 backend. Reviewer actions stay in that backend. It creates no orders."""
import argparse
from contextlib import nullcontext
from collections import deque
from datetime import datetime, timezone
import os
from pathlib import Path
import socket
import threading
import time

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key
from dotenv import load_dotenv
import httpx
import yaml

from integration.hybrid.cw_executor import executor, SERVICE
from integration.hybrid.cw_lab import check_ci, confirm, log, project, publish, require, serve
from integration.hybrid.watch import aggregate


def check_backend(client, tokens):
    """Before Docker starts: the backend runs and knows these sources. An empty reading is refused, so nothing is stored."""
    for name, token in tokens.items():
        try:
            status = client.post("/api/v2/observations", json={}, headers={"Authorization": "Bearer " + token}).status_code
        except httpx.HTTPError as error:
            raise RuntimeError(f"No backend at {client.base_url} ({type(error).__name__}). Start it first.") from None
        require(status == 422, f"The backend answered {status} to the source {name}. " + {
            401: "Its token is not in EXHIBIT_V2_SOURCES.", 404: "Start it with EXHIBIT_V2=1.",
        }.get(status, "Check EXHIBIT_V2_SOURCES."))


def monitor(client, sources, worker, minutes, *, pause=time.sleep):
    def call(path, body, token):
        response = client.post("/api/v2" + path, json=body, headers={"Authorization": "Bearer " + token})
        require(response.status_code == 202, f"{path} HTTP {response.status_code}. Check V2 source and workflow.")
        return response.json()

    history = deque()
    until = time.monotonic() + 60 * minutes
    first = True
    while time.monotonic() < until:
        reading = worker("base" if first else "read")
        publish(call, sources, reading)  # the second refusal in a row opens the one incident
        first = False
        point = aggregate(history, time.monotonic(), (None, reading["healthy"], reading["duration"]))
        point["service"] = SERVICE
        call("/service-snapshots", dict(sampled_at=datetime.now(timezone.utc).isoformat(), services=[point]), sources[0])
        pause(min(10, max(0, until - time.monotonic())))


def main():
    from app.v2.policy import Policy

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env", type=Path, help="File with the three tokens, such as the connector.env from run.py init")
    parser.add_argument("--repo", required=True)
    parser.add_argument("--public-key", type=Path, required=True)
    parser.add_argument("--journal", type=Path, required=True)
    parser.add_argument("--backend-port", type=int, default=8000)
    parser.add_argument("--storefront", action="store_true", help="Show the disposable catalogue on loopback port 8781")
    parser.add_argument("--minutes", type=int, default=10, choices=range(1, 31))
    args = parser.parse_args()
    require(1 <= args.backend_port <= 65535, "Invalid backend port")
    require(not args.env or load_dotenv(args.env, override=True), "Cannot read --env, or it is empty")
    names = ("EXHIBIT_V2_EXECUTOR_TOKEN", "CUSTOMWORKS_V2_TOKEN", "CUSTOMWORKS_V2_TARGET_TOKEN")
    tokens = [os.environ.pop(name, "") for name in names]
    for name, value in zip(names, tokens):
        require(len(value) >= 32 and value.isascii() and value.isprintable(), f"{name} needs 32 characters or more")
    require(len(set(tokens)) == len(tokens), "The three tokens must differ from each other")
    token, *sources = tokens
    key = load_pem_public_key(args.public_key.read_bytes())
    require(isinstance(key, Ed25519PublicKey), "Need the backend Ed25519 public key")
    policy = Policy.model_validate(yaml.safe_load(Path(__file__).with_name("customworks-policy.yaml").read_text())[0])
    with socket.socket() as sock, httpx.Client(base_url=f"http://127.0.0.1:{args.backend_port}",
                                               timeout=6, trust_env=False, follow_redirects=False) as client:
        sock.bind(("127.0.0.1", 8770))
        check_backend(client, dict(zip(("probe", "target"), sources)))
        confirm("START DISPOSABLE CUSTOMWORKS")
        with project(args.repo) as send:
            lock = threading.Lock()

            def worker(verb):
                with lock:
                    return send(verb)

            app = executor(token, key, policy.revision, args.journal, worker, check_ci)
            require(check_ci(), "PR or CI drift")
            from integration.client_sandbox.storefront import shop
            with (shop(worker, 8781) if args.storefront else nullcontext()) as url:
                if url:
                    log(storefront=url)
                confirm("STAGE 4001")
                with serve(app, sock):
                    monitor(client, sources, worker, args.minutes)
    log(removed=True, orders=0)


if __name__ == "__main__":
    main()
