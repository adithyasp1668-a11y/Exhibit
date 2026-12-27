"""Read-only integration and benchmark projections."""
import asyncio
from datetime import datetime, UTC
import json
import os
from uuid import NAMESPACE_URL, uuid5

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select

from . import records as r, shipping
from .api.deps import get_store
from .case_api import Input, page, stamp
from .services.evaluation import RESULTS_DIR
from .db import PurchaseEvent
from typing import Literal

router = APIRouter(prefix="/api/v1")
PROBES = {"prometheus": ("PROMETHEUS_URL", "/-/ready"), "jaeger": ("JAEGER_URL", "/api/services"),
          "loki": ("LOKI_URL", "/ready"), "alertmanager": ("ALERTMANAGER_URL", "/-/ready")}


def samples(store):
    latest = {}
    with store.engine.connect() as db:
        for row in db.scalars(select(r.evidence.c.data)):
            source = row["source"]
            if source not in latest or latest[source]["received_at"] < row["received_at"]:
                latest[source] = row
        journal = db.scalar(select(PurchaseEvent.data).order_by(
            func.json_extract(PurchaseEvent.data, "$.observed_at").desc()).limit(1))
        if journal:
            latest["journal"] = dict(observed_at=json.loads(journal)["observed_at"], status="ok")
        alert = db.scalar(select(r.alerts.c.observed).where(r.alerts.c.identity.like("[%"))
                          .order_by(r.alerts.c.observed.desc()).limit(1))
        if alert:
            latest["alertmanager"] = dict(observed_at=alert, status="ok")
    return latest


@router.get("/integrations")
def integrations(store=Depends(get_store)):
    latest = samples(store)
    items = []
    for source in (*PROBES, "kubernetes", "lab_adapter", "journal"):
        row = latest.get(source, {})
        when = row.get("observed_at")
        status = row.get("status", "unavailable")
        if when and (datetime.now(UTC)-datetime.fromisoformat(when)).total_seconds() > 60:
            status = "stale"
        items.append(dict(source=source, status=status, checked_at=r.now(), last_sample_at=when,
                          reason=None if row else "No retained sample"))
    return page(items)


class TestInput(Input):
    environment_id: Literal["exibit-lab"]


@router.post("/integrations/test")
async def probe(body: TestInput, store=Depends(get_store)):
    result = integrations(store)

    async def read(item):
        source = item["source"]
        if source not in PROBES and source != "lab_adapter":
            return
        try:
            if source == "lab_adapter":
                await asyncio.wait_for(asyncio.to_thread(shipping.health), timeout=5)
            else:
                name, path = PROBES[source]
                async with httpx.AsyncClient(timeout=3, trust_env=False) as client:
                    (await client.get(os.environ[name].rstrip("/") + path)).raise_for_status()
            item.update(status="ok", reason=None)
        except (KeyError, HTTPException, httpx.HTTPError, ValueError, TimeoutError):
            item.update(status="unavailable", reason="Readiness check unavailable")
        item["checked_at"] = r.now()

    await asyncio.gather(*(read(item) for item in result["items"]))
    return result


@router.get("/evaluation")
def evaluation(limit: int = Query(25, ge=1, le=100), cursor: int = Query(0, ge=0)):
    items = []
    for path in RESULTS_DIR.glob("*/rows.json"):
        try:
            rows = json.loads(path.read_text())
            created = stamp(datetime.fromtimestamp(path.stat().st_mtime, UTC))
        except (OSError, ValueError):
            continue
        for row in rows:
            if not isinstance(row, dict) or row.get("system") not in ("exhibit", "baseline", "holmesgpt"):
                continue
            if not all(isinstance(row.get(k), bool) for k in ("top1", "top3")):
                continue
            key = f"{path.parent.name}/{row.get('scenario')}/{row.get('run')}"
            failed = bool(row.get("error"))
            items.append(dict(attempt_id=str(uuid5(NAMESPACE_URL, key+"/"+row["system"])),
                incident_id=row.get("incident_id"), scenario_id=row.get("scenario"),
                system="exibit" if row["system"] == "exhibit" else row["system"],
                model_id=row.get("model"), model_status="unavailable" if failed else "ok",
                top1_correct=None if failed else row["top1"], top3_correct=None if failed else row["top3"],
                abstained=not failed and not row.get("ranked"), created_at=row.get("created_at", created),
                usage=dict(calls=row.get("api_requests"), input_tokens=None, output_tokens=None,
                           retries=row.get("retries"), elapsed_ms=round(1000*row["time_s"]) if row.get("time_s") is not None else None)))
    return page(sorted(items, key=lambda item: (item["created_at"], item["attempt_id"]), reverse=True), limit, cursor)
