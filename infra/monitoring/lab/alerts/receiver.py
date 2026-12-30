"""Loopback-only adapter for the current Member 2 webhook in an isolated lab database."""
from contextlib import closing
from datetime import datetime, timezone
import hmac
import json
from pathlib import Path
import sqlite3
from threading import Lock
from typing import Literal

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from app.main import cases
from app.schemas import AlertmanagerAlert, is_valid_service_name

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
lock = Lock()
DB = "/data/deliveries.db"
LABELS = {"alertname", "environment_id", "namespace", "service", "metric", "severity", "source"}
ANNOTATIONS = {"summary", "observed_value", "threshold"}
with closing(sqlite3.connect(DB)) as db:
    db.execute("""CREATE TABLE IF NOT EXISTS deliveries (
        environment TEXT, fingerprint TEXT, started TEXT, status TEXT,
        ended TEXT, received TEXT, labels TEXT, annotations TEXT,
        PRIMARY KEY(environment, fingerprint, started, status))""")


class Notification(AlertmanagerAlert):
    status: Literal["firing", "resolved"]
    fingerprint: str = Field(pattern=r"^[a-f0-9]{16}$")
    startsAt: str
    endsAt: str


class Delivery(BaseModel):
    alerts: list[Notification] = Field(min_length=1, max_length=100)


def utc(value):
    try:
        stamp = datetime.fromisoformat(value)
        if stamp.tzinfo is None:
            raise ValueError
        return stamp.astimezone(timezone.utc).isoformat()
    except (ValueError, OverflowError):
        raise HTTPException(422, "Invalid alert timestamp")


@app.post("/api/v1/alerts/webhook", status_code=202)
def receive(payload: Delivery, authorization: str = Header(default="")):
    token = Path("/etc/alert-secret/token").read_text().strip()
    if not token or not hmac.compare_digest(authorization.encode(), ("Bearer " + token).encode()):
        raise HTTPException(401, "Expected an authenticated lab delivery")
    rows = []
    for alert in payload.alerts:
        labels = alert.labels
        if (labels.get("environment_id") != "exibit-lab" or labels.get("source") != "exhibit"
                or labels.get("namespace") not in {"boutique", "observability"}
                or not labels.get("alertname") or not is_valid_service_name(labels.get("service", ""))):
            raise HTTPException(422, "Missing or unexpected lab labels")
        alert.labels = {k: v for k, v in labels.items() if k in LABELS}
        alert.annotations = {k: v for k, v in alert.annotations.items() if k in ANNOTATIONS}
        rows.append((labels["environment_id"], alert.fingerprint, utc(alert.startsAt), alert.status,
                     utc(alert.endsAt), datetime.now(timezone.utc).isoformat(),
                     json.dumps(alert.labels), json.dumps(alert.annotations)))
    # Serialize calls to the legacy handler's check-then-insert deduplication.
    # On retry always invoke it, even if receipt storage succeeded before a crash.
    with lock, closing(sqlite3.connect(DB)) as db:
        with db:
            db.executemany("INSERT OR IGNORE INTO deliveries VALUES (?,?,?,?,?,?,?,?)", rows)
        return {"created": [inc.id for inc in cases.receive_alertmanager(payload.alerts)]}


@app.get("/deliveries")
def deliveries():
    with closing(sqlite3.connect(DB)) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute("SELECT * FROM deliveries ORDER BY rowid DESC LIMIT 100").fetchall()
    return [dict(row) | {"labels": json.loads(row["labels"]),
                         "annotations": json.loads(row["annotations"])} for row in rows]


@app.get("/api/incidents")
def list_incidents():
    return cases.list()
