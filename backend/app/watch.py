"""Watches a service for a few minutes after a fix ran: did it recover, and did it stay that way?

One good reading proves little, because a problem can return a minute later. This module decides what the
readings add up to and runs the loop. cases.py takes the readings and saves them on the case, so a watch
carries on after a restart of the backend.
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta
from typing import Callable, List, NamedTuple, Optional

from .recovery import AlertLimit
from .schemas import RecoveryCheck, RecoveryWatch, WatchReading, WatchStatus

log = logging.getLogger("exhibit")

ACTOR = "Exhibit"  # who took these steps, where a reviewer's name would stand
LASTS = timedelta(minutes=5)  # as far ahead as a trial run looks
EVERY_S = 15
STEADY = 2  # readings in a row that must agree, so that one odd reading changes nothing
GAP = timedelta(seconds=60)  # after a longer silence nobody knows what happened in between

_NAMES = {"error_rate": "error rate", "p95_latency": "p95 latency"}


class Finding(NamedTuple):
    status: WatchStatus
    healthy_since: Optional[str] = None
    failing_since: Optional[str] = None  # set when the problem came back


def _time(at: str) -> datetime:
    return datetime.fromisoformat(at)


def _clock(at: str) -> str:
    return _time(at).strftime("%H:%M:%S UTC")


def begin(service: str, limit: AlertLimit, now: datetime) -> RecoveryWatch:
    ends_at = (now + LASTS).isoformat()
    watch = RecoveryWatch(
        status="watching", summary="", service=service, metric=limit.metric, unit=limit.unit, limit=limit.value,
        started_at=now.isoformat(), ends_at=ends_at,
    )
    return watch.model_copy(update={"summary": _summary(watch, Finding("watching"))})


def judge(readings: List[WatchReading], ends_at: str, now: datetime) -> Finding:
    """What the readings show so far. It is final once the status is no longer watching."""
    steady: Optional[bool] = None  # the last answer that enough readings in a row agreed on
    healthy_since: Optional[str] = None
    was_healthy = False
    row: List[WatchReading] = []  # the newest readings that agree
    for reading in readings:
        if row and _time(reading.checked_at) - _time(row[-1].checked_at) > GAP:
            steady, healthy_since, row = None, None, []
        if row and row[-1].below_limit != reading.below_limit:
            row = []
        row.append(reading)
        if len(row) < STEADY or steady == reading.below_limit:
            continue
        steady = reading.below_limit
        if steady:
            healthy_since, was_healthy = row[0].checked_at, True
        elif was_healthy:
            return Finding("came_back", healthy_since, row[0].checked_at)

    if now < _time(ends_at):
        return Finding("watching", healthy_since)
    if steady is None or now - _time(readings[-1].checked_at) > GAP:
        return Finding("unknown", healthy_since)
    if readings[-1].below_limit != steady:
        return Finding("watching", healthy_since)  # the next reading decides whether this one was odd
    return Finding("recovered" if steady else "not_recovered", healthy_since)


def _summary(watch: RecoveryWatch, found: Finding) -> str:
    what = f"{watch.service} {_NAMES[watch.metric]}"
    limit, until = f"{watch.limit:g}{watch.unit}", _clock(watch.ends_at)
    newest = f"{watch.readings[-1].value:g}{watch.unit}" if watch.readings else ""
    if found.status == "watching":
        if found.healthy_since and not watch.readings[-1].below_limit:
            return f"{what} was below {limit} from {_clock(found.healthy_since)}, but the newest reading is {newest}. Exhibit is checking again."
        if found.healthy_since:
            return f"{what} has been below {limit} since {_clock(found.healthy_since)}. Exhibit keeps checking until {until}."
        return f"Exhibit checks {what} every {EVERY_S} seconds until {until}. Healthy is below {limit}."
    if found.status == "recovered":
        return f"The service recovered: {what} has stayed below {limit} since {_clock(found.healthy_since or watch.started_at)}."
    if found.status == "came_back":
        times = f"was below {limit} from {_clock(found.healthy_since or watch.started_at)}, but not since {_clock(found.failing_since or watch.ends_at)}"
        return f"The problem came back: {what} {times}. The newest reading is {newest}."
    if found.status == "not_recovered":
        minutes = round(LASTS.total_seconds() / 60)
        return f"The service did not recover: after {minutes} minutes of checks, {what} is {newest}. Healthy is below {limit}."
    return f"Exhibit cannot say whether the service recovered: it did not get enough steady readings of {what}."


def add(watch: RecoveryWatch, check: Optional[RecoveryCheck], now: datetime) -> RecoveryWatch:
    """The watch after one more look at the service. Without a check, the metrics could not be read."""
    if check:
        reading = WatchReading(checked_at=check.checked_at, value=round(max(check.values), 2), below_limit=check.below_limit)
        watch = watch.model_copy(update={"readings": [*watch.readings, reading]})
    found = judge(watch.readings, watch.ends_at, now)
    return watch.model_copy(
        update={
            "status": found.status,
            "summary": _summary(watch, found),
            "healthy_since": found.healthy_since,
            "finished_at": None if found.status == "watching" else now.isoformat(),
        }
    )


def stop(watch: RecoveryWatch, now: datetime) -> RecoveryWatch:
    """The simulator was cleared or runs another incident, so its metrics say nothing about this one."""
    healthy = f" Until then the readings had been healthy since {_clock(watch.healthy_since)}." if watch.healthy_since else ""
    summary = f"Exhibit stopped checking early, because the simulator no longer runs this incident's exercise.{healthy}"
    return watch.model_copy(update={"status": "unknown", "summary": summary, "finished_at": now.isoformat()})


def is_running(watch: Optional[RecoveryWatch], now: datetime) -> bool:
    """False for a watch that should have ended by now, because then nothing is taking its readings."""
    return watch is not None and watch.status == "watching" and now < _time(watch.ends_at) + GAP


def run(step: Callable[[], None], stopped: threading.Event) -> None:
    """Take the readings that are due until the backend stops. Nothing that goes wrong in one round may end the loop."""
    while not stopped.wait(EVERY_S):
        try:
            step()
        except Exception:
            log.exception("The background checks were skipped once")
