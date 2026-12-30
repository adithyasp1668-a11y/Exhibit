"""Round-trip a real observation through an isolated V2 API and disposable SQLite."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from integration.hybrid.doctor import collect


@contextmanager
def isolated_api():
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
    from app.store import CaseStore
    from app.v2.api import mount

    source, reader, other = (secrets.token_hex(24) for _ in range(3))
    env = dict(EXHIBIT_V2="1", EXHIBIT_V2_WORKFLOWS="", EXHIBIT_AUTOPILOT="0",
               EXHIBIT_V2_SOURCES="lab/collector:" + source, EXHIBIT_ROLES="",
               EXHIBIT_REVIEWERS=f"operator:{reader},outsider:{other}",
               EXHIBIT_V2_MEMBERS="operator:lab,outsider:separate")
    with TemporaryDirectory() as folder, patch.dict(os.environ, env):
        store = CaseStore(str(Path(folder) / "probe.db"))
        try:
            api = FastAPI()
            mount(api, store)
            with TestClient(api) as client:
                yield client, source, reader, other
        finally:
            store.engine.dispose()


def verify_snapshot(session, payload):
    client, source, reader, other = session
    url = "/api/v2/service-snapshots"

    def auth(token):
        return {"Authorization": "Bearer " + token}

    stored = client.post(url, headers=auth(source), json=payload)
    replay = client.post(url, headers=auth(source), json=payload)
    result = client.get(url, headers=auth(reader))
    denied = client.get(url, headers=auth(source))
    isolated = client.get(url, headers=auth(other))
    rows = result.json().get("sources", [])
    return {
        "accepted": stored.status_code == 202 and stored.json().get("stored") is True,
        "replay_ignored": replay.status_code == 202 and replay.json().get("stored") is False,
        "readback": result.status_code == 200 and len(rows) == 1 and not rows[0]["stale"]
                    and rows[0]["services"] == [{"unavailable": False, **s} for s in payload["services"]],
        "source_read_denied": denied.status_code == 401,
        "workspace_isolated": isolated.status_code == 200 and isolated.json() == {"sources": []},
    }


def roundtrip(report):
    if not report["ok"] or report["freshness"] != "fresh":
        raise ValueError("Fresh telemetry and a stable artifact are required")
    with isolated_api() as session:
        return verify_snapshot(session, {"sampled_at": report["observed_at"], "services": [report["observation"]]})


if __name__ == "__main__":
    report = collect("frontend")
    if report["ok"]:
        report["isolated_v2"] = roundtrip(report)
        report["ok"] = all(report["isolated_v2"].values())
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
