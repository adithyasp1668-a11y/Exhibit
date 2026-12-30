"""Replay the example events through Exhibit V2.

    backend/.venv/bin/python examples/v2/replay.py                       # self-contained, nothing is kept
    EXHIBIT_V2_TOKEN=... backend/.venv/bin/python examples/v2/replay.py --url http://127.0.0.1:8000

Without --url it starts the API in this process on a temporary database that is
deleted at the end. With --url it sends the same events to a running backend.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
import tempfile
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def fixtures(directory: Path) -> list:
    events = [event for path in sorted(directory.glob("*.json")) for event in json.loads(path.read_text())]
    if not events:
        raise SystemExit(f"No events in {directory}")
    return events


def send(client, token: str, events: list) -> bool:
    accepted = True
    for event in events:
        answer = client.post("/api/v2/events", json=event, headers={"Authorization": f"Bearer {token}"})
        name = f"{event['workflow']}/{event['transaction_id']} #{event['sequence']} {event['operation']} {event['status']}"
        if answer.status_code == 202:
            print(f"  {'duplicate' if answer.json()['duplicate'] else 'stored   '}  {name}")
        else:
            accepted = False
            try:
                detail = answer.json().get("detail")
            except ValueError:
                detail = "no readable answer"
            print(f"  refused {answer.status_code}  {name}: {detail}")
    return accepted


def show(client, reviewer: str) -> None:
    headers = {"Authorization": f"Bearer {reviewer}"}
    listed = client.get("/api/v2/transactions", headers=headers).raise_for_status().json()
    for item in sorted(listed["items"], key=lambda row: (row["workflow"], row["transaction_id"])):
        path = f"/api/v2/transactions/{item['workflow']}/{item['transaction_id']}"
        detail = client.get(path, headers=headers).raise_for_status().json()
        print(f"\n{item['workflow']} v{item['workflow_version']} / {item['transaction_id']}: {item['state'].upper()}")
        print(f"  {item['reason']}")
        for event in detail["timeline"]:
            print(f"  {event['sequence']}. {event['occurred_at']}  {event['operation']:<12}{event['status']:<11}{event['evidence_ref']}")


def local(workflows: Path, events: list) -> bool:
    token, reviewer = secrets.token_hex(32), secrets.token_hex(32)
    # Set before the app is imported, so that a developer's own .env or lab cannot be reached.
    os.environ.update({
        "EXHIBIT_V2": "1", "EXHIBIT_V2_WORKFLOWS": str(workflows.resolve()),
        "EXHIBIT_V2_SOURCES": f"demo/fixtures:{token}", "EXHIBIT_V2_MEMBERS": "demo:demo",
        "EXHIBIT_REVIEWERS": f"demo:{reviewer}", "EXHIBIT_ROLES": "demo:viewer", "EXHIBIT_SIMULATOR_URL": "",
    })
    sys.path[:0] = [str(ROOT / "backend"), str(ROOT)]
    from fastapi.testclient import TestClient

    from app.factory import create_app
    from app.store import CaseStore

    with tempfile.TemporaryDirectory() as folder:
        # Not used as a context manager, so the V1 background threads never start.
        client = TestClient(create_app(store=CaseStore(str(Path(folder) / "replay.db"))))
        print("First delivery")
        accepted = send(client, token, events)
        print("Second delivery")
        accepted = send(client, token, events) and accepted
        show(client, reviewer)
    return accepted


def main() -> int:
    parser = argparse.ArgumentParser(description="Replay the example events through Exhibit V2.")
    parser.add_argument("--url", help="a running backend. Its token is read from EXHIBIT_V2_TOKEN")
    parser.add_argument("--events", type=Path, default=HERE / "events")
    parser.add_argument("--workflows", type=Path, default=HERE / "workflows", help="only used without --url")
    args = parser.parse_args()
    events = fixtures(args.events)
    if not args.url:
        return 0 if local(args.workflows, events) else 1
    token = os.getenv("EXHIBIT_V2_TOKEN", "")
    if not token:
        parser.error("set EXHIBIT_V2_TOKEN to the token of an entry in EXHIBIT_V2_SOURCES")
    with httpx.Client(base_url=args.url, timeout=10) as client:
        try:
            return 0 if send(client, token, events) else 1
        except httpx.HTTPError as error:
            print(f"The backend did not answer: {type(error).__name__}", file=sys.stderr)
            return 1


if __name__ == "__main__":
    raise SystemExit(main())
