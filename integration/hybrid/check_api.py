"""Round-trip a real observation through an isolated V2 API and disposable SQLite."""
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


def roundtrip(report):
    if not report["ok"] or report["freshness"] != "fresh":
        raise ValueError("Fresh telemetry and a stable artifact are required")
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
    from app.store import CaseStore
    from app.v2.api import mount

    source, reader, other = (secrets.token_hex(24) for _ in range(3))
    env = dict(EXHIBIT_V2="1", EXHIBIT_V2_WORKFLOWS="", EXHIBIT_AUTOPILOT="0",
               EXHIBIT_V2_SOURCES="lab/collector:" + source, EXHIBIT_ROLES="",
               EXHIBIT_REVIEWERS=f"operator:{reader},outsider:{other}",
               EXHIBIT_V2_MEMBERS="operator:lab,outsider:separate")
    url = "/api/v2/service-snapshots"
    payload = {"sampled_at": report["observed_at"], "services": [report["observation"]]}

    def auth(token):
        return {"Authorization": "Bearer " + token}

    with TemporaryDirectory() as folder, patch.dict(os.environ, env):
        store = CaseStore(str(Path(folder) / "probe.db"))
        try:
            api = FastAPI()
            mount(api, store)
            with TestClient(api) as client:
                stored = client.post(url, headers=auth(source), json=payload)
                replay = client.post(url, headers=auth(source), json=payload)
                result = client.get(url, headers=auth(reader))
                denied = client.get(url, headers=auth(source))
                isolated = client.get(url, headers=auth(other))
                rows = result.json().get("sources", [])
                checks = {
                    "accepted": stored.status_code == 202 and stored.json().get("stored") is True,
                    "replay_ignored": replay.status_code == 202 and replay.json().get("stored") is False,
                    "readback": result.status_code == 200 and len(rows) == 1 and not rows[0]["stale"]
                                and rows[0]["services"] == [dict(report["observation"], unavailable=False)],
                    "source_read_denied": denied.status_code == 401,
                    "workspace_isolated": isolated.status_code == 200 and isolated.json() == {"sources": []},
                }
                return checks
        finally:
            store.engine.dispose()


if __name__ == "__main__":
    report = collect("frontend")
    if report["ok"]:
        report["isolated_v2"] = roundtrip(report)
        report["ok"] = all(report["isolated_v2"].values())
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
