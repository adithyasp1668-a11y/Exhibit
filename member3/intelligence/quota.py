"""Local, atomic admission control for one SOLO installation."""

import math
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

DB = Path(__file__).resolve().parents[1] / "runs" / "quota.sqlite3"


class BudgetError(Exception):
    pass


class Blocked(BudgetError):
    pass


@contextmanager
def transaction():
    try:
        DB.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(DB, timeout=1)
        try:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "CREATE TABLE IF NOT EXISTS config(id INTEGER PRIMARY KEY, rpm INTEGER, daily INTEGER, demo_until REAL DEFAULT 0, pause_until REAL DEFAULT 0)"
            )
            db.execute("INSERT OR IGNORE INTO config(id) VALUES(1)")
            db.execute("CREATE TABLE IF NOT EXISTS attempts(t REAL NOT NULL)")
            db.execute("CREATE INDEX IF NOT EXISTS by_time ON attempts(t)")
            yield db
            db.commit()
        finally:
            db.close()
    except (sqlite3.Error, OSError) as exc:
        raise BudgetError(
            "Local request ledger unavailable. No new requests permitted."
        ) from exc


def configure(rpm, daily):
    if not all(type(n) == int and 1 <= n <= 100000000 for n in (rpm, daily)):
        raise ValueError("Use positive integer request budgets")
    with transaction() as db:
        db.execute(
            "UPDATE config SET rpm=?,daily=?,demo_until=0 WHERE id=1", (rpm, daily)
        )


def demo(minutes):
    if type(minutes) != int or not 0 <= minutes <= 60:
        raise ValueError("Choose 0 to 60 minutes")
    with transaction() as db:
        if not db.execute("SELECT daily FROM config").fetchone()[0]:
            raise BudgetError("Configure a budget first.")
        db.execute("UPDATE config SET demo_until=?", (time.time() + 60 * minutes,))


def pause(seconds):
    with transaction() as db:
        db.execute(
            "UPDATE config SET pause_until=max(pause_until,?)", (time.time() + seconds,)
        )


def state(db, now):
    rpm, daily, until, paused = db.execute(
        "SELECT rpm,daily,demo_until,pause_until FROM config WHERE id=1"
    ).fetchone()

    def used(seconds):
        return db.execute(
            "SELECT count(*) FROM attempts WHERE t>?", (now - seconds,)
        ).fetchone()[0]

    minute, day = used(60), used(86400)
    reserve = math.ceil(daily / 4) if daily else None
    limit = (daily if until > now else daily - reserve) if daily else None
    return dict(
        rpm=rpm,
        daily=daily,
        minute_used=minute,
        day_used=day,
        reserve=reserve,
        demo_seconds=max(0, math.ceil(until - now)),
        cooldown_seconds=max(0, math.ceil(paused - now)),
        minute_left=max(0, rpm - minute) if rpm else None,
        day_left=max(0, limit - day) if daily else None,
    )


def status():
    with transaction() as db:
        return state(db, time.time())


def reserve():
    with transaction() as db:
        now = time.time()
        s = state(db, now)
        if s["cooldown_seconds"]:
            raise Blocked(
                f"Provider cooldown active. Wait {s['cooldown_seconds']} seconds."
            )
        if s["day_left"] == 0:
            raise Blocked("Rolling 24-hour budget reached for the current mode.")
        if s["minute_left"] == 0:
            raise Blocked("Local request limit reached. Check the 60-second window.")
        db.execute("DELETE FROM attempts WHERE t<=?", (now - 86400,))
        db.execute("INSERT INTO attempts VALUES(?)", (now,))
