"""Authenticated Member 4 transport. One local adapter process per dedicated journal."""
from contextlib import closing, asynccontextmanager
from datetime import datetime, timezone
import secrets
import sqlite3
import threading
import time

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictBool, AwareDatetime

from integration.client_sandbox import checkout

PORT = "CONFIG_PORT_MISMATCH"
CATALOG = {
    PORT: ("Catalogue port mismatch", "Change the disposable API listener and observe failed reads."),
    checkout.FAIL: ("Order confirmation failure", "Reject the synthetic order insert after one capture."),
    checkout.DOUBLE: ("Duplicate checkout", "Submit the same idempotency key twice and count effects."),
    checkout.SLOW: ("Dependency timeout", "Delay the gateway response, then check its ledger without retrying."),
}


class Order(BaseModel):
    reconcile_checkout: StrictBool = False
    model_config = ConfigDict(extra="forbid")
    experiment_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")
    workspace: str
    environment: str
    scenario_id: str
    duration_s: StrictInt = Field(ge=30, le=300)
    ends_at: AwareDatetime


def create(token, path, baseline, perform, place=("customworks", "staging"), catalog=CATALOG):
    if len(token) < 32 or not token.isascii() or not token.isprintable():
        raise ValueError("Dedicated sandbox token required")
    lock = threading.RLock()
    cancel = threading.Event()
    threads = []
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, request TEXT, state TEXT, detail TEXT)")
        db.execute("""UPDATE runs SET state='cleanup_failed',detail='Interrupted. Inspect lab before continuing.'
                      WHERE state IN ('running','stopping')""")

    def auth(authorization: str = Header("")):
        if not secrets.compare_digest(authorization.encode(), ("Bearer "+token).encode()):
            raise HTTPException(401)

    @asynccontextmanager
    async def lifespan(app):
        yield
        cancel.set()
        for thread in threads:
            thread.join(120)

    app = FastAPI(dependencies=[Depends(auth)], lifespan=lifespan, openapi_url=None, docs_url=None, redoc_url=None)
    root = "/v2/sandbox"
    runs = root + "/experiments"

    def state(key):
        with closing(sqlite3.connect(path)) as db:
            row = db.execute("SELECT state,detail FROM runs WHERE id=?", (key,)).fetchone()
        if not row:
            raise HTTPException(404)
        return dict(experiment_id=key, state=row[0], detail=row[1])

    def update(key, status, detail):
        with lock, closing(sqlite3.connect(path)) as db, db:
            db.execute("UPDATE runs SET state=?, detail=? WHERE id=?", (status, detail[:300], key))

    def work(order, until):
        try:
            if cancel.is_set() or time.monotonic() >= until:
                detail = "Cancelled before dispatch."
            else:
                detail = perform(order, until, cancel)
            update(order.experiment_id, "cleaned_up", detail)
        except Exception as exc:
            update(order.experiment_id, "cleanup_failed", f"Check lab and evidence delivery ({type(exc).__name__}). Do not retry.")

    @app.get(root+"/scenarios")
    def scenarios():
        items = []
        for name, (title, desc) in catalog.items():
            ok, msg = baseline(name)
            items.append(dict(scenario_id=name, title=title, description=desc,
                              baseline_healthy=ok, baseline_detail=msg))
        return {"scenarios": items}

    @app.post(runs)
    def start(order: Order):
        if (order.workspace, order.environment) != place:
            raise HTTPException(403)
        key = order.experiment_id
        with lock, closing(sqlite3.connect(path)) as db:
            if order.reconcile_checkout and order.scenario_id not in checkout.SCENARIOS:
                raise HTTPException(409)
            raw = order.model_dump_json(exclude_defaults=True)
            previous = db.execute("SELECT request FROM runs WHERE id=?", (key,)).fetchone()
            if previous:
                if previous[0] != raw:
                    raise HTTPException(409)
                return state(key)
            if db.execute("SELECT 1 FROM runs WHERE state!='cleaned_up'").fetchone():
                raise HTTPException(409)
            if order.scenario_id not in catalog or not baseline(order.scenario_id)[0]:
                raise HTTPException(409)
            left = (order.ends_at - datetime.now(timezone.utc)).total_seconds()
            if not 0 < left <= order.duration_s:
                raise HTTPException(409)
            until = time.monotonic() + left
            with db:
                db.execute("INSERT INTO runs VALUES (?,?,?,?)", (key, raw, "running", "Reserved in disposable lab"))
            cancel.clear()
            thread = threading.Thread(target=work, args=(order, until))
            threads[:] = [thread]
            thread.start()
            return state(key)

    @app.get(runs+"/{experiment_id}")
    def get(experiment_id: str):
        return state(experiment_id)

    @app.post(runs+"/{experiment_id}/stop")
    def stop(experiment_id: str):
        with lock:
            if state(experiment_id)["state"] == "running":
                cancel.set()
                update(experiment_id, "stopping", "Cleaning up the disposable lab")
            return state(experiment_id)

    return app
